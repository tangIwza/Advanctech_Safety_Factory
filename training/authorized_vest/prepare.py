"""Prepare the clip-specific training images and original-view reference boxes."""
import csv
from collections import defaultdict
from pathlib import Path
import sys

import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.vest_detector import NAMES, layout, remap, view_for

DATA = ROOT/'test_videos/authorized_vest_training'
CLIP = ROOT/'test_videos/ppe/factory_cctv_authorized_5_te10.mp4'
BLOCKS = {'val': [(21,28),(86,91)], 'test': [(49,58),(112,117)]}


def partition(i):
    for split, ranges in BLOCKS.items():
        if any(start <= i <= end for start,end in ranges):
            return split
    if any(start-2 <= i <= end+2 for ranges in BLOCKS.values() for start,end in ranges):
        return 'audit'
    return 'train' if i%2==0 or i==123 else 'audit'


def references():
    tracks = defaultdict(list)
    with Path(__file__).with_name('keyframes.csv').open() as f:
        for row in csv.DictReader(f):
            tracks[row['track'], row['class']].append([int(row[k]) for k in ('frame','x1','y1','x2','y2')])
    frames = [[] for _ in range(124)]
    for (track, name), rows in tracks.items():
        points = np.array(rows)
        for i in range(points[0,0],points[-1,0]+1):
            box = tuple(np.interp(i,points[:,0],col) for col in points[:,1:].T)
            frames[i].append((track,name,box))
    return frames


def yolo_line(name, box, w, h):
    x,y,r,b = box
    return f'{NAMES.index(name)} {(x+r)/(2*w):.7f} {(y+b)/(2*h):.7f} {(r-x)/w:.7f} {(b-y)/h:.7f}\n'


def main():
    for folder in ('images','labels','original_labels'):
        (DATA/folder).mkdir(parents=True,exist_ok=True)
    splits = defaultdict(list)
    cap=cv2.VideoCapture(str(CLIP))
    with (DATA/'manifest.csv').open('w') as file:
        manifest = csv.writer(file)
        manifest.writerow(['frame','seconds','split'])
        for i,truth in enumerate(references()):
            ok, frame=cap.read()
            if not ok: raise ValueError(f'Missing frame {i}')
            im=layout(frame)
            stem=f'authorized_{i:03d}'
            if not cv2.imwrite(str(DATA/'images'/f'{stem}.jpg'), im): raise OSError(stem)
            lines=[yolo_line(name,remap(box,*view_for(box)),640,640) for _,name,box in truth]
            (DATA/'labels'/f'{stem}.txt').write_text(''.join(lines))
            (DATA/'original_labels'/f'{stem}.txt').write_text(''.join(yolo_line(name,box,1280,720) for _,name,box in truth))
            split=partition(i)
            manifest.writerow([i,round(i/cap.get(5),4),split])
            if split!='audit': splits[split].append('./images/'+stem+'.jpg')
        if cap.read()[0]: raise ValueError('Unexpected extra frames')
    cap.release()
    for split, paths in splits.items(): (DATA/f'{split}.txt').write_text('\n'.join(paths)+'\n')
    (DATA/'data.yaml').write_text(yaml.safe_dump(dict(train='train.txt',val='val.txt',test='test.txt',names=dict(enumerate(NAMES)))))
    print({k:len(v) for k,v in splits.items()})


if __name__=='__main__':
    main()
