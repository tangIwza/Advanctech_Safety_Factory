"""Build Firetrace training labels from visible-object keyframes on a 480x270 grid."""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.firetrace_view import analysis_frame, inset_step

CLIP = ROOT / 'test_videos/fire/firetrace-cnc-cctv-08-27.mp4'
DATA = ROOT / 'test_videos/firetrace_training'
NAMES = {0: 'person', 1: 'fire', 2: 'smoke'}
# Each held-out interval has neighboring frames excluded from training.
INTERVALS = {'val': [(38,44),(114,127),(175,182),(196,197),(280,289),(402,410),(547,554)],
             'test': [(48,52),(147,153),(193,194),(229,238),(322,331),(466,477),(556,568)]}


def references():
    tracks = defaultdict(list)
    with Path(__file__).with_name('keyframes.csv').open() as stream:
        for row in csv.DictReader(stream):
            tracks[row['track'], row['class']].append([int(row[key]) for key in ('frame','x1','y1','x2','y2')])
    result = [[] for _ in range(569)]
    for (track, name), points in tracks.items():
        p = np.array(points)
        for frame in range(p[0,0],p[-1,0]+1):
            box = np.array([np.interp(frame,p[:,0],column) for column in p[:,1:].T]) / [480,270,480,270]
            result[frame].append((track,name,box))
    return result


def split_for(i):
    for name, blocks in INTERVALS.items():
        if any(a <= i <= b for a,b in blocks):
            return name
    # The main flame flash is only 12 frames; report it as within-event testing.
    guard = 0 if 189 <= i <= 204 else 2
    if any(a-guard <= i <= b+guard for blocks in INTERVALS.values() for a,b in blocks):
        return 'audit'
    return 'train' if i%4==0 or i in (89,90,91,191,192,195,198,199,200,201,202) else 'audit'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=DATA)
    target = parser.parse_args().output
    for sub in ('images','labels'):
        (target/sub).mkdir(parents=True,exist_ok=True)
    capture = cv2.VideoCapture(str(CLIP))
    paths = defaultdict(list)
    with (target/'manifest.csv').open('w') as stream:
        manifest = csv.writer(stream)
        manifest.writerow(['frame','split','inset_step'])
        for i,labels in enumerate(references()):
            ok,frame = capture.read()
            if not ok:
                raise ValueError(f'Missing frame {i}')
            frame = cv2.resize(frame,(1280,720),interpolation=cv2.INTER_AREA)
            step = inset_step(frame)
            name = f'cnc_{i:04d}'
            if not cv2.imwrite(str(target/'images'/f'{name}.jpg'),analysis_frame(frame,step)):
                raise OSError(name)
            lines=[]
            for _,cls,(x1,y1,x2,y2) in labels:
                index = list(NAMES.values()).index(cls)
                lines.append(f'{index} {(x1+x2)/2:.6f} {(y1+y2)/2:.6f} {x2-x1:.6f} {y2-y1:.6f}')
            (target/'labels'/f'{name}.txt').write_text(''.join(line+'\n' for line in lines))
            split=split_for(i)
            manifest.writerow([i,split,step])
            if split != 'audit':
                paths[split].append(f'./images/{name}.jpg')
        if capture.read()[0]:
            raise ValueError('Unexpected additional frames')
    capture.release()
    for name,items in paths.items():
        (target/f'{name}.txt').write_text('\n'.join(items)+'\n')
    (target/'data.yaml').write_text(yaml.safe_dump(dict(train='train.txt',val='val.txt',test='test.txt',names=NAMES)))
    print({k:len(v) for k,v in paths.items()})


if __name__ == '__main__':
    main()
