"""Replay each source frame using the same detector, zone, tracker and alert store as AiCS."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from prepare import CLIP, DATA, partition, references
from backend.config import Settings
from backend.detector import Detector
from backend.monitor import Monitor, display_detections, draw_overlay
from backend.rules import iou
from backend.schemas import StartRequest, ZoneInput
from backend.store import Store
from backend.vest_detector import NAMES, STATES
import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment
import torch


def match(truth, actual):
    overlap=np.array([[iou(box,item.bbox) for item in actual] for _,_,box in truth]).reshape(len(truth),len(actual))
    rows,cols=linear_sum_assignment((overlap>=.5).astype(int)*100+overlap,maximize=True)
    return {truth[r][0]:(actual[c],float(overlap[r,c])) for r,c in zip(rows,cols) if overlap[r,c]>=.5}


def render_frame(frame, shown, zone, evaluation):
    image = draw_overlay(frame, shown, [zone], evaluation)
    offenders = {item['track_id'] for item in evaluation['violations']}
    for item in shown:
        if not item.vest_status and item.class_name != 'safety-vest':
            continue
        title = {'wearing': 'Wearing vest', 'not_wearing': 'No vest',
                 'unobservable': 'Vest not visible'}.get(item.vest_status, 'Safety vest')
        color = (48, 44, 184) if item.track_id in offenders else (73, 91, 33)
        x = int(item.bbox[0] * image.shape[1])
        y = max(0, int(item.bbox[1] * image.shape[0]) - 23)
        width = cv2.getTextSize(title, cv2.FONT_HERSHEY_SIMPLEX, .52, 1)[0][0]
        cv2.rectangle(image, (x, y), (x+width+12, y+21), color, -1)
        cv2.putText(image, title, (x+6,y+15), cv2.FONT_HERSHEY_SIMPLEX, .52,
                    (255,255,255), 1, cv2.LINE_AA)
    return image


def audit(weights, out, render):
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        cfg=Settings(data_dir=Path(tmp),device='cpu')
        detector=Detector(cfg)
        store=Store(cfg,detector.names)
        monitor=Monitor(cfg,detector,store)
        video=store.uploads/'vest.mp4'
        shutil.copyfile(CLIP,video)
        store.add_video('vest',CLIP.name,video.name,video.stat().st_size)
        if weights:
            folder=cfg.data_dir/'clip_models'/str(video.stat().st_size)
            folder.mkdir(parents=True)
            shutil.copyfile(weights,folder/(hashlib.sha256(video.read_bytes()).hexdigest()+'.vest.pt'))
        source,path=monitor.resolve_source(StartRequest(kind='video',video_id='vest',loop=False))
        assert bool(weights)==(source.get('clip_model_kind')=='vest')
        monitor.source=source
        zone=store.create_zone(ZoneInput(source_id='vest',name='PPE test - reflective vest',kind='ppe',
            shape='rectangle',rect=dict(x1=0,y1=0,x2=1,y2=1),required_class_ids=[monitor.vest_class_id],anchor='centroid'))
        cap=cv2.VideoCapture(path)
        fps=cap.get(cv2.CAP_PROP_FPS)
        writer=None
        if render:
            writer=cv2.VideoWriter(str(out/'preview.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),fps,(1280,720))
            if not writer.isOpened():raise OSError('Cannot encode preview')
        totals=defaultdict(Counter)
        by_track=defaultdict(Counter)
        issues=[]
        with (out/'frames.csv').open('w') as stream:
            log=csv.writer(stream)
            log.writerow(['frame','seconds','split','reference','expected_state','predicted_state','track_id','iou','missing_vest_alert'])
            for i,labels in enumerate(references()):
                ok,frame=cap.read()
                if not ok:raise ValueError(i)
                frame=cv2.resize(frame,(1280,720),interpolation=cv2.INTER_AREA)
                items,_,_,_=monitor._predict_frame(source,frame,.25,.35,set(),False)
                people=[item for item in items if item.class_id in detector.person_ids]
                monitor.tracker.update(people,i/fps)
                monitor._evaluate(frame,items,emit=True,advance_fire=True)
                offenders={v['track_id'] for v in monitor.evaluation['violations'] if
                           v['kind']=='missing_ppe' and monitor.vest_class_id in v['missing_class_ids']}
                truth=[(k,n,np.array(b)/[1280,720,1280,720]) for k,n,b in labels]
                found=match([r for r in truth if r[1]!=NAMES[3]],people)
                vests=[item for item in items if item.class_id==monitor.vest_class_id]
                found.update(match([r for r in truth if r[1]==NAMES[3]],vests))
                summary=Counter(frames=1,extra_people=len(people)-sum(k!='vest' for k in found),
                                extra_vests=len(vests)-int('vest' in found), missing_boxes=len(truth)-len(found))
                wanted=set()
                wrong=[]
                for track,name,box in truth:
                    pred,score=found.get(track,(None,0))
                    is_person=name!=NAMES[3]
                    expected=STATES[NAMES.index(name)] if is_person else 'vest_box'
                    state='missed'
                    flagged=bool(pred and is_person and pred.track_id in offenders)
                    if pred:
                        state=(pred.vest_status or ('not_wearing' if flagged else 'wearing')) if is_person else 'vest_box'
                        if expected=='not_wearing':wanted.add(pred.track_id)
                    correct=state==expected
                    if not correct:wrong.append(track)
                    by_track[track]['matched_boxes']+=int(pred is not None)
                    by_track[track]['correct_state']+=int(correct)
                    by_track[track]['alert_frames']+=int(flagged)
                    log.writerow([i,round(i/fps,4),partition(i),track,expected,state,
                                  pred.track_id if pred else None,round(score,4),flagged])
                summary['extra_alerts']=len(offenders-wanted)
                summary['missing_alerts']=2-len(wanted & offenders)
                summary['correct_alert_frames']=int(len(wanted)==2 and wanted==offenders)
                summary['correct_frames']=int(not wrong and not summary['extra_people'] and not summary['extra_vests']
                                              and summary['correct_alert_frames'])
                if not summary['correct_frames']:issues.append(i)
                for split in ('all',partition(i)):totals[split].update(summary)
                if writer:
                    shown=display_detections(items,detector.person_ids,.5)
                    writer.write(render_frame(frame, shown, zone, monitor.evaluation))
            assert not cap.read()[0]
        if writer:writer.release()
        cap.release()
        alerts=store.alerts()['items']
        report={'source_sha256': hashlib.sha256(CLIP.read_bytes()).hexdigest(),
                'weights_sha256': hashlib.sha256(weights.read_bytes()).hexdigest() if weights else None,
                'summary':dict(totals),'tracks':dict(by_track),'problem_frames':issues,
                'zone':zone.name,'alerts':[{'kind':a['kind'],'track_id':a['track_id'],'missing':a['missing_classes']} for a in alerts]}
        (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'all':totals['all'],'test':totals['test'],'tracks':by_track,'problem_frames':issues,'event_count':len(alerts)}))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--weights',type=Path)
    p.add_argument('--name',default='baseline')
    p.add_argument('--render',action='store_true')
    args=p.parse_args()
    torch.set_num_threads(4)
    audit(args.weights,DATA/args.name,args.render)
