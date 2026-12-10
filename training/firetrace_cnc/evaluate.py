"""Audit all source frames. Matching is one-to-one per class at IoU >= .50."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import os
from pathlib import Path
from prepare import CLIP, DATA, ROOT, references, split_for

os.environ.setdefault('YOLO_OFFLINE','true')
os.environ.setdefault('YOLO_CONFIG_DIR',str(ROOT/'backend/data/ultralytics'))
import cv2
import numpy as np
import torch
from scipy.optimize import linear_sum_assignment
from backend.firetrace_view import analysis_frame, inset_step
from backend.rules import iou
from backend.vehicle_detector import VehicleDetector
from backend.firetrace_detector import FiretraceDetector

OUTPUTS = {'person': (0,'person'), 'fire': (2000,'fire'), 'smoke': (2001,'smoke')}


def score_frame(truth, predictions):
    details = []
    for name in OUTPUTS:
        expected = [(track,box) for track,cls,box in truth if cls == name]
        present = [p for p in predictions if p.class_name == name]
        overlaps = np.array([[iou(box,p.bbox) for p in present] for _,box in expected]).reshape(len(expected),len(present))
        rows,cols=linear_sum_assignment((overlaps >= .5).astype(float) * 100 + overlaps,maximize=True)
        hits=[(r,c) for r,c in zip(rows,cols) if overlaps[r,c] >= .5]
        matched_truth={r for r,_ in hits}
        matched_predictions={c for _,c in hits}
        for r,c in hits:
            details.append((name,'tp',expected[r][0],round(overlaps[r,c],4)))
        for r,(track,_) in enumerate(expected):
            if r not in matched_truth:
                details.append((name,'fn',track,0))
        for c,p in enumerate(present):
            if c not in matched_predictions:
                details.append((name,'fp','',round(p.confidence,4)))
    return details


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--weights',type=Path)
    parser.add_argument('--name',required=True)
    parser.add_argument('--baseline',action='store_true')
    parser.add_argument('--profile',action='store_true', help='Use the deployed fusion with a sibling .npz')
    args=parser.parse_args()
    torch.set_num_threads(3)
    if args.baseline:
        from backend.config import Settings
        from backend.person_detector import PersonDetector
        from backend.fire_detector import FireSmokeDetector
        cfg=Settings()
        people=PersonDetector(cfg.person_model_path,'cpu',640,0,'person')
        fire=FireSmokeDetector(cfg.fire_model_path,'cpu')
    else:
        if args.weights is None:
            parser.error('Provide --weights or --baseline')
        local=(FiretraceDetector(args.weights, 'cpu', OUTPUTS) if args.profile else
               VehicleDetector([args.weights],'cpu',image_size=640,class_outputs=OUTPUTS,iou=.45))
    cap=cv2.VideoCapture(str(CLIP))
    counts=defaultdict(Counter)
    per_class=defaultdict(lambda:defaultdict(Counter))
    with (DATA/f'{args.name}-frames.csv').open('w') as stream, (DATA/f'{args.name}-predictions.jsonl').open('w') as raw:
        writer=csv.writer(stream)
        writer.writerow(['frame','seconds','split','class','result','reference_track','iou_or_fp_score'])
        for i,truth in enumerate(references()):
            ok,frame=cap.read()
            if not ok:
                raise ValueError(i)
            frame=cv2.resize(frame,(1280,720),interpolation=cv2.INTER_AREA)
            if args.baseline:
                predictions=people.predict(frame,.25)[0]+fire.predict(frame,.25,.35)[0]
            else:
                predictions=local.predict(analysis_frame(frame,inset_step(frame)),.25)[0]
                predictions=[p for p in predictions if p.class_name=='person' or p.confidence>=.35]
            raw.write(json.dumps([p.public() for p in predictions])+'\n')
            details=score_frame(truth,predictions)
            split=split_for(i)
            for group in ('all',split):
                counts[group]['frames']+=1
                counts[group]['all_boxes_correct']+=int(all(result=='tp' for _,result,_,_ in details))
                for name,result,_,_ in details:
                    per_class[group][name][result]+=1
            for row in details:
                writer.writerow([i,round(i/cap.get(5),3),split,*row])
        assert not cap.read()[0]
    cap.release()
    report={group:{**v,'classes':dict(per_class[group])} for group,v in counts.items()}
    (DATA/f'{args.name}.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('all','val','test')}))


if __name__=='__main__':
    main()
