"""Replay predictions, compare labelled roles and exercise the two saved lane rules."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import csv
import hashlib
import json
import os
from tempfile import TemporaryDirectory

from prepare import CLASSES, ROOT, LOADED, RECORDINGS, add_clip_argument, reference, split
os.environ.setdefault('YOLO_OFFLINE', 'true')
os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT/'backend/data/ultralytics'))
import cv2
import numpy as np
import torch
from scipy.optimize import linear_sum_assignment
from backend.config import Settings
from backend.detector import Detector
from backend.loaded_crossing import LoadedCrossingDetector
from backend.monitor import Monitor
from backend.rules import box_anchor, iou, point_inside
from backend.schemas import ZoneInput
from backend.store import Store


def render(image, detections, offenders, zones):
    h, w = image.shape[:2]
    for zone in zones:
        points = np.array([(p.x*w,p.y*h) for p in zone.points], np.int32)
        cv2.polylines(image, [points], True, (130, 94, 77), 1, cv2.LINE_AA)
    for item in detections:
        x, y, r, b = np.rint(np.array(item.bbox)*[w,h,w,h]).astype(int)
        if item.class_name == 'forklift':
            label, color = 'Forklift', (151,60,89)
        elif item.forklift_operator_of is not None:
            label, color = 'Driver', (131,88,30)
        elif item.track_id in offenders:
            label, color = 'Pedestrian in forklift lane', (50,43,183)
        else:
            label, color = 'Pedestrian', (77,104,32)
        cv2.rectangle(image,(x,y),(r,b),color,2)
        width = cv2.getTextSize(label,cv2.FONT_HERSHEY_SIMPLEX,.45,1)[0][0]
        cv2.rectangle(image,(x,y-20),(x+width+8,y),color,-1)
        cv2.putText(image,label,(x+4,y-6),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1,cv2.LINE_AA)
    return image


def evaluate(weights, group, name, preview, recording=LOADED):
    out = recording.data/name
    out.mkdir(exist_ok=True, parents=True)
    truth = reference(recording)
    stats = defaultdict(lambda: defaultdict(Counter))
    flags = defaultdict(Counter)
    unmatched_alerts = []
    with TemporaryDirectory() as tmp, (out/'frames.csv').open('w') as results:
        cfg = Settings(data_dir=Path(tmp), device='cpu')
        base = Detector(cfg)
        store = Store(cfg, base.names)
        monitor = Monitor(cfg, base, store)
        store.add_video('clip', recording.clip.name, recording.clip.name, recording.clip.stat().st_size)
        monitor.source = {'kind':'video','id':'clip','name':recording.clip.name}
        zones = [store.create_zone(ZoneInput(**data, source_id='clip')) for data in
                 json.loads((recording.annotations/'demo_zones.json').read_text())]
        detector = LoadedCrossingDetector([weights], 'cpu', image_size=960, iou=.45,
                                         class_outputs={'person':(min(base.person_ids),'person'), 'forklift':(1001,'forklift')})
        cap = cv2.VideoCapture(str(recording.clip))
        fps = cap.get(cv2.CAP_PROP_FPS)
        writer = cv2.VideoWriter(str(out/'preview.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),fps,(1280,720)) if preview else None
        log = csv.writer(results)
        log.writerow(['frame','split','reference','detected_role','box_iou','lane_alert','track'])
        for i, labels in enumerate(truth):
            if not cap.grab():
                raise ValueError(i)
            part = split(i, recording)
            if group != 'all' and part != group:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                raise ValueError(i)
            frame = cv2.resize(frame,(1280,720),interpolation=cv2.INTER_AREA)
            pred, _ = detector.predict(frame, .25)
            vehicles = [d for d in pred if d.class_name == 'forklift']
            people = [d for d in pred if d.class_name == 'person']
            monitor.vehicle_tracker.update(vehicles, i/fps, 1280,720)
            monitor.tracker.update(people, i/fps)
            monitor._evaluate(frame,pred,emit=group=='all',advance_fire=True)
            offenders = {v['track_id'] for v in monitor.evaluation['violations'] if v['kind']=='intrusion'}
            roles = ['forklift-operator' if d.forklift_operator_of is not None else d.class_name for d in pred]
            gt = list(labels)
            overlaps = np.array([[iou(box/[960,540,960,540], d.bbox) for d in pred] for box in labels.values()]).reshape(len(gt),len(pred))
            rows,cols = linear_sum_assignment(100*(overlaps>=.5)+overlaps,maximize=True)
            matches = {gt[r]:c for r,c in zip(rows,cols) if overlaps[r,c]>=.5}
            assigned = set()
            for j,key in enumerate(gt):
                role = CLASSES[recording.role[key]]
                idx = matches.get(key)
                actual = roles[idx] if idx is not None else ''
                alert = (idx is not None and pred[idx].class_name == 'person' and
                         pred[idx].track_id in offenders)
                if role == 'person':
                    box = labels[key] / [960, 540, 960, 540]
                    in_lane = any(z.enabled and z.kind == 'forklift_pathway' and
                                  point_inside(box_anchor(box, z.anchor), z) for z in zones)
                    if in_lane:
                        flags[key]['reference_in_lane_frames'] += 1
                    if alert and not in_lane:
                        flags[key]['outside_lane_alert_frames'] += 1
                metric = 'tp' if actual == role else 'fn'
                for section in (part,'all'):
                    stats[section][role][metric] += 1
                if actual == role:
                    assigned.add(idx)
                if alert:
                    flags[key]['alert_frames'] += 1
                log.writerow([i,part,key,actual,round(overlaps[j,idx],3) if idx is not None else 0,alert,
                              pred[idx].track_id if idx is not None else None])
            for j,role in enumerate(roles):
                if j not in assigned:
                    for section in (part,'all'):
                        stats[section][role]['fp'] += 1
                if j not in matches.values() and pred[j].class_name == 'person' and pred[j].track_id in offenders:
                    flags['unmatched']['alert_frames'] += 1
                    unmatched_alerts.append({'frame': i, 'track': pred[j].track_id,
                                             'bbox': [round(v, 4) for v in pred[j].bbox]})
            if writer:
                writer.write(render(frame,pred,offenders,zones))
        cap.release()
        if writer:
            writer.release()
        events = store.alerts(limit=100)['items']
    for section, roles in stats.items():
        for role, counts in roles.items():
            tp,fp,fn = (counts[k] for k in ('tp','fp','fn'))
            counts['precision'] = round(tp/max(1,tp+fp),4)
            counts['recall'] = round(tp/max(1,tp+fn),4)
            counts['f1'] = round(2*tp/max(1,2*tp+fp+fn),4)
    report = {'recording':recording.clip.name,'source_sha256':hashlib.sha256(recording.clip.read_bytes()).hexdigest(),
              'weights_sha256':hashlib.sha256(weights.read_bytes()).hexdigest(),'results':stats,'lane_alerts':flags,
              'unmatched_alerts':unmatched_alerts,
              'events':[{'kind':a['kind'],'track':a['track_id'],'zone':a['zone_name']} for a in events]}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k in ('results','lane_alerts')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('weights', type=Path)
    parser.add_argument('--group',choices=('all','val','test'),default='all')
    parser.add_argument('--name',default='verified')
    parser.add_argument('--preview',action='store_true')
    add_clip_argument(parser)
    args = parser.parse_args()
    torch.set_num_threads(3)
    evaluate(args.weights,args.group,args.name,args.preview,RECORDINGS[args.clip])
