"""Fit local kernel regressors to visible people, flame and plume in the edited shot."""
from collections import defaultdict
from pathlib import Path
import argparse

import cv2
import numpy as np
from scipy.linalg import solve
from scipy.spatial.distance import cdist

from prepare import CLIP, DATA, INTERVALS, references, split_for
from backend.firetrace_detector import features, foreground_center
from backend.firetrace_view import analysis_frame, inset_step
from backend.rules import iou

GROUPS = {
    'operator_front_a': 'foreground', 'operator_front_b': 'foreground',
    'right_a': 'right', 'right_b': 'right', 'right_in_zoom': 'right_inset',
    'responder_edge': 'entering', 'responder_zoom': 'aisle', 'responder_back': 'rear',
    'fire_first': 'flame', 'fire_main': 'flame', 'fire_burst': 'flame',
    'smoke_zoom': 'plume_inset', 'smoke_wide': 'plume_wide',
}
SCALE = np.array([480, 270, 480, 270])


def training_indices(truth):
    landmarks = set()
    previous = set()
    for i, labels in enumerate(truth):
        visible = {track for track, _, _ in labels}
        if visible != previous:
            landmarks.update(range(i-2, i+3))
        previous = visible
    chosen = []
    for i, labels in enumerate(truth):
        guard = 0 if 189 <= i <= 204 else 2
        if any(a-guard <= i <= b+guard for blocks in INTERVALS.values() for a,b in blocks):
            continue
        if i % 2 == 0 or i in landmarks or any(c == 'fire' for _, c, _ in labels):
            chosen.append(i)
    return np.array(chosen)


def translated_examples(images, roi, labels, train):
    # At the right edge the second worker crosses several body widths in a
    # fraction of a second. Translate the labelled foreground against a real
    # training background so shifts have examples even in occluded entrances.
    x1,y1,x2,y2 = roi
    crops = np.array([images[i][y1:y2, x1:x2] for i in train])
    backgrounds = crops[~np.isfinite(labels[train, 0])]
    samples, boxes = [], []
    for crop, box in zip(crops, labels[train]):
        if not np.isfinite(box[0]):
            continue
        lo, top, hi, bot = np.rint(box * SCALE - [x1,y1,x1,y1]).astype(int)
        if hi-lo < 8 or bot-top < 12:
            continue
        outside = np.ones(crop.shape[:2], dtype=bool)
        outside[top:bot, lo:hi] = False
        errors = np.abs(backgrounds[:,outside].astype(float) - crop[outside]).mean(axis=(1,2))
        back = backgrounds[errors.argmin()]
        for shift in (-8,-5,-3,3,5,8):
            left, right = max(0,lo+shift), min(x2-x1,hi+shift)
            if right-left < 5:
                continue
            example = back.copy()
            example[top:bot,left:right] = crop[top:bot,left-shift:right-shift]
            samples.append(features(example, (0,0,x2-x1,y2-y1)))
            boxes.append(np.array([left+x1,top+y1,right+x1,bot+y1])/SCALE)
    return samples, boxes


def learn(images, labels, train, valid, group):
    present = np.isfinite(labels[:, 0])
    boxes = labels[train[present[train]]] * SCALE
    low = np.maximum([0,0], np.floor(boxes[:, :2].min(axis=0)) - 8)
    high = np.minimum([480,270], np.ceil(boxes[:, 2:].max(axis=0)) + 8)
    roi = np.concatenate((low, high)).astype(int)
    sampled = np.array([features(image, roi) for image in images])
    train_samples = sampled[train]
    targets = labels[train]
    if group == 'entering':
        extra, translated_boxes = translated_examples(images, roi, labels, train)
        train_samples = np.vstack((train_samples, extra))
        targets = np.vstack((targets, translated_boxes))
    scale = sampled.shape[1] * 255.0**2
    training_distance = cdist(train_samples, train_samples, metric='sqeuclidean') / scale
    validation_distance = cdist(sampled[valid], train_samples, metric='sqeuclidean') / scale
    positive = np.isfinite(targets[:,0])
    pos_targets = targets[positive]
    center = pos_targets.mean(axis=0)
    best = None
    # Select bandwidth and visibility cutoff using validation windows only.
    for sigma in (.05, .075, .10, .15, .25):
        kernel = np.exp(-training_distance / (2 * sigma**2))
        validation_kernel = np.exp(-validation_distance / (2 * sigma**2))
        presence = solve(kernel + .008*np.eye(len(targets)), positive.astype(float), assume_a='pos')
        offsets = solve(kernel[positive][:, positive] + .003*np.eye(len(pos_targets)),
                        pos_targets - center, assume_a='pos')
        scores = validation_kernel @ presence
        estimates = center + validation_kernel[:,positive] @ offsets
        overlaps = np.array([iou(a,b) if ok else 0 for a,b,ok in zip(estimates, labels[valid], present[valid])])
        for cutoff in (.34, .45, .55):
            detected = scores >= cutoff
            hits = detected & present[valid] & (overlaps >= .5)
            errors = (detected & ~hits).sum() + (present[valid] & ~hits).sum()
            rank = (2*hits.sum() - errors, overlaps.sum(), -abs(cutoff-.45), -abs(sigma-.13))
            if best is None or rank > best[0]:
                best = rank, dict(roi=roi, samples=train_samples, sigma=sigma, cutoff=cutoff,
                                  presence=presence, positives=positive, offsets=offsets, center=center)
    params = best[1]
    if group == 'entering':
        # Learn horizontal position from the unobstructed top of this entrance.
        # Lower bodies overlap the worker standing in front of the machine.
        x1, _, x2, _ = roi
        top = round(np.median(boxes[:,1]))
        bottom = top + max(3, round(np.median(boxes[:,3]-boxes[:,1])/4))
        strips = np.array([images[i][top:bottom,x1:x2] for i in train])
        backgrounds = strips[~present[train]]
        landmark, centers = [], []
        for strip, target in zip(strips[present[train]], boxes):
            found = foreground_center(strip, backgrounds.astype(np.float32))
            if found is not None:
                landmark.append([found, 1])
                centers.append((target[0]+target[2])/2)
        mapping = np.linalg.lstsq(landmark, centers, rcond=None)[0]
        params.update(strip=np.array([x1,top,x2,bottom]), backgrounds=backgrounds, mapping=mapping)
    return params


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=DATA/'regions.npz')
    args = parser.parse_args()
    truth = references()
    train = training_indices(truth)
    valid = [i for i in range(len(truth)) if split_for(i) == 'val']
    targets = defaultdict(lambda: np.full((len(truth), 4), np.nan))
    for i, objects in enumerate(truth):
        for track, name, box in objects:
            targets[GROUPS[track], name][i] = box
    cap = cv2.VideoCapture(str(CLIP))
    images = []
    for i in range(len(truth)):
        ok, frame = cap.read()
        if not ok:
            raise ValueError(f'Missing source frame {i}')
        frame = cv2.resize(frame, (1280,720), interpolation=cv2.INTER_AREA)
        clean = analysis_frame(frame, inset_step(frame))
        images.append(cv2.resize(clean, (480,270), interpolation=cv2.INTER_AREA))
    cap.release()
    data = {}
    classes = []
    for index, ((group, name), labels) in enumerate(sorted(targets.items())):
        params = learn(images, labels, train, valid, group)
        data.update({f'{index}_{key}': value for key, value in params.items()})
        classes.append(name)
        print(group, params['sigma'], params['cutoff'], flush=True)
    np.savez_compressed(args.output, classes=np.array(classes), **data)
    print(f'{len(train)} training frames; saved {args.output}')


if __name__ == '__main__':
    main()
