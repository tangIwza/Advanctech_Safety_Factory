"""Prepare labels against the unmodified source frames."""
from collections import defaultdict
from pathlib import Path
from dataclasses import dataclass
import argparse
import csv
import sys
import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.loaded_crossing import REFERENCE_WIDTH, REFERENCE_HEIGHT, ROAD_TOP, ROAD_BOTTOM, road_view

CLIP = ROOT / 'test_videos/forklift/02_forklift_loaded_20s.mp4'
DATA = ROOT / 'test_videos/loaded_crossing_training'
CLASSES = ('forklift', 'person', 'forklift-operator')
ROLE = {'loaded_lift': 0, 'lift_driver': 2, 'white_walker': 1, 'red_walker': 1}
VAL = ((66,78), (343,353), (539,550))
TEST = ((31,41), (189,203), (413,426), (557,566))


@dataclass(frozen=True)
class Recording:
    clip: Path
    data: Path
    annotations: Path
    role: dict[str, int]
    prefix: str
    val: tuple[tuple[int, int], ...]
    test: tuple[tuple[int, int], ...]
    initial_weights: Path


LOADED = Recording(CLIP, DATA, Path(__file__).parent, ROLE, 'loaded', VAL, TEST,
                   ROOT/'models/forklift-yolov8s.pt')
CROSSING = Recording(
    ROOT/'test_videos/forklift/01_forklift_crossing_20s.mp4',
    ROOT/'test_videos/forklift_crossing_training', Path(__file__).parent.parent/'forklift_crossing',
    {'turning_lift': 0, 'cab_driver': 2, 'side_worker': 1, 'side_worker_reappears': 1},
    'crossing', ((60,73),(264,277),(475,492)), ((162,181),(290,308),(365,380),(551,570)),
    DATA/'weights/loaded.pt')
RECORDINGS = {'02': LOADED, '01': CROSSING}


def add_clip_argument(parser):
    parser.add_argument('--clip', choices=RECORDINGS, default='02',
                        help='Which source recording to prepare or evaluate')


def split(i, recording=LOADED):
    for name, ranges in [('val', recording.val), ('test', recording.test)]:
        if any(a <= i <= b for a,b in ranges):
            return name
    if any(a-3 <= i <= b+3 for a,b in recording.val + recording.test):
        return 'audit'
    return 'train' if i % 6 == 0 or i == 599 else 'audit'


def reference(recording=LOADED):
    tracks = defaultdict(list)
    with (recording.annotations / 'keyframes.csv').open() as stream:
        for row in csv.DictReader(stream):
            tracks[row['track']].append([int(row[k]) for k in ('frame','x1','y1','x2','y2')])
    truth = [{} for _ in range(600)]
    for name, entries in tracks.items():
        values = np.array(entries)
        indices = np.arange(values[0,0], values[-1,0]+1)
        coords = np.stack([np.interp(indices, values[:,0], col) for col in values[:,1:].T], axis=1)
        for i,box in zip(indices, coords):
            truth[i][name] = box
    return truth


def main(recording=LOADED):
    dest = recording.data / 'original_labels'
    dest.mkdir(parents=True, exist_ok=True)
    images, labels = recording.data/'images', recording.data/'labels'
    images.mkdir(exist_ok=True)
    labels.mkdir(exist_ok=True)
    capture = cv2.VideoCapture(str(recording.clip))
    splits = defaultdict(list)
    with (recording.data/'manifest.csv').open('w') as out:
        writer = csv.writer(out)
        writer.writerow(['frame', 'split'])
        for i, objects in enumerate(reference(recording)):
            ok, image = capture.read()
            if not ok:
                raise ValueError(f'Missing frame {i}')
            lines = []
            cropped = []
            for name, (x,y,r,b) in objects.items():
                crop_height = ROAD_BOTTOM - ROAD_TOP
                cropped.append(f'{recording.role[name]} {(x+r)/(2*REFERENCE_WIDTH):.7f} {(y+b-2*ROAD_TOP)/(2*crop_height):.7f} '
                               f'{(r-x)/REFERENCE_WIDTH:.7f} {(b-y)/crop_height:.7f}')
                lines.append(f'{recording.role[name]} {(x+r)/1920:.7f} {(y+b)/1080:.7f} {(r-x)/960:.7f} {(b-y)/540:.7f}')
            (dest/f'{recording.prefix}_{i:03}.txt').write_text('\n'.join(lines)+'\n')
            group = split(i, recording)
            writer.writerow([i,group])
            if group != 'audit':
                filename = f'{recording.prefix}_{i:03}'
                resized = cv2.resize(image,(960,540),interpolation=cv2.INTER_AREA)
                if not cv2.imwrite(str(images/(filename+'.jpg')),road_view(resized)[0]):
                    raise OSError(filename)
                (labels/(filename+'.txt')).write_text('\n'.join(cropped)+'\n')
                splits[group].append('./images/'+filename+'.jpg')
    if capture.read()[0]:
        raise ValueError('Unexpected additional frames')
    capture.release()
    for group, files in splits.items():
        (recording.data/(group+'.txt')).write_text('\n'.join(files)+'\n')
    (recording.data/'data.yaml').write_text(yaml.safe_dump(dict(train='train.txt',val='val.txt',test='test.txt',names=dict(enumerate(CLASSES)))))
    print({group:len(files) for group,files in splits.items()})
    (recording.data/'classes.txt').write_text('\n'.join(CLASSES)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    add_clip_argument(parser)
    main(RECORDINGS[parser.parse_args().clip])
