"""Wide camera view plus two magnified regions for the authorised-intervention recording."""
import time

import cv2
import numpy as np

from .rules import Detection, iou

NAMES = ('person-with-vest', 'person-without-vest', 'person-vest-unobservable', 'safety-vest')
STATES = ('wearing', 'not_wearing', 'unobservable')
# Source regions on the 1280x720 monitor frame and their locations in the model input.
TILES = (((40, 20, 320, 188), (0, 0, 350, 210)),
         ((890, 0, 990, 75), (360, 0, 640, 210)))
WIDE = ((0, 0, 1280, 720), (0, 256, 640, 616))


def contains(rect, x, y):
    return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]


def remap(box, source, target):
    return tuple(target[j % 2] + (v-source[j % 2]) *
                 (target[j % 2+2]-target[j % 2]) / (source[j % 2+2]-source[j % 2])
                 for j, v in enumerate(box))


def view_for(box):
    x, y = (box[0]+box[2])/2, (box[1]+box[3])/2
    return next((tile for tile in TILES if contains(tile[0], x, y)), WIDE)


def layout(frame):
    image = cv2.resize(frame, (1280,720), interpolation=cv2.INTER_AREA) if frame.shape[:2] != (720,1280) else frame
    canvas = np.full((640,640,3), 114, dtype=np.uint8)
    wide = cv2.resize(image,(640,360),interpolation=cv2.INTER_AREA)
    for (x,y,r,b), (u,v,s,t) in TILES:
        canvas[v:t,u:s] = cv2.resize(image[y:b,x:r], (s-u,t-v), interpolation=cv2.INTER_LINEAR)
        wide[y//2:b//2,x//2:r//2] = 114
    canvas[256:616] = wide
    return canvas


# The aisle at the upper edge can show fewer than ten pixels of a person's legs.
EDGE_ROI = (900, 0, 980, 36)


def edge_strip(frame):
    x, y, r, b = EDGE_ROI
    h, w = frame.shape[:2]
    if (w, h) != (1280, 720):
        frame = cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_AREA)
    return frame[y:b, x:r]


class EdgeAppearance:
    """Match visible legs against training patches after removing the fixed background."""

    def __init__(self, samples, boxes):
        self.background = np.median(samples, axis=0).astype(np.float32)
        self.templates = []
        for sample, box in zip(samples, boxes):
            x, y, right, bottom = box
            start = max(0, x - 5)
            end = min(sample.shape[1], right + 5)
            height = min(sample.shape[0], bottom + 3)
            residual = sample[:height, start:end] - self.background[:height, start:end]
            offsets = (x-start, y, right-start, bottom)
            self.templates.append((residual, float(np.sum(residual**2)), offsets))

    def locate(self, frame, confidence):
        residual = edge_strip(frame) - self.background
        best = max(.60, confidence)
        found = None
        for template, energy, offsets in self.templates:
            h, w = template.shape[:2]
            strip = residual[:h]
            dot = cv2.matchTemplate(strip, template, cv2.TM_CCORR)[0]
            columns = np.sum(strip**2, axis=(0, 2))
            windows = np.convolve(columns, np.ones(w, dtype=np.float32), 'valid')
            # Normalized agreement ranges from zero on an empty strip to one on a match.
            scores = 2 * dot / (energy + windows + 1)
            offset = int(scores.argmax())
            if scores[offset] >= best:
                best = min(1., float(scores[offset]))
                x, y, right, bottom = offsets
                origin = EDGE_ROI[0] + offset
                found = ((origin+x)/1280, y/720, (origin+right)/1280, bottom/720)
        return (found, best) if found is not None else None


class VestDetector:
    def __init__(self, weights, device, person_output, vest_output):
        from ultralytics import YOLO
        self.model = YOLO(str(weights))
        if tuple(self.model.names[i] for i in range(len(self.model.names))) != NAMES:
            raise ValueError('Unexpected classes in the vest recording model')
        edge = self.model.ckpt.get('edge_appearance')
        self.edge = EdgeAppearance(edge['samples'].numpy(), edge['boxes'].numpy()) if edge else None
        self.device = device
        self.person = person_output
        self.vest = vest_output

    def predict(self, frame, confidence):
        started = time.perf_counter()
        pred = self.model.predict(layout(frame), imgsz=640, device=self.device, conf=confidence,
                                  iou=.45, max_det=100, verbose=False)[0]
        detections = []
        for x1,y1,x2,y2,score,cls in pred.boxes.data.cpu().tolist():
            cx, cy = (x1+x2)/2, (y1+y2)/2
            tile = next((tile for tile in (*TILES, WIDE) if contains(tile[1], cx, cy)), None)
            if tile is None:
                continue
            source, target = tile
            extent = (max(x1,target[0]), max(y1,target[1]), min(x2,target[2]), min(y2,target[3]))
            box = remap(extent, target, source)
            if view_for(box) != tile:
                continue
            box = tuple(v/s for v,s in zip(box,(1280,720,1280,720)))
            kind = int(cls)
            output = self.vest if kind == 3 else self.person
            # Clothing states are mutually exclusive hypotheses for a person.
            if kind < 3 and any(d.class_id == output[0] and iou(d.bbox,box) >= .6 for d in detections):
                continue
            detections.append(Detection(*output,score,box,vest_status=STATES[kind] if kind < 3 else None))
        edge_visible = any(d.vest_status == 'unobservable' and contains(
            TILES[1][0], (d.bbox[0]+d.bbox[2])*640, (d.bbox[1]+d.bbox[3])*360
        ) for d in detections)
        if self.edge is not None and not edge_visible:
            candidate = self.edge.locate(frame, confidence)
            if candidate:
                box, score = candidate
                detections.append(Detection(*self.person, score, box, vest_status='unobservable'))
        return detections, (time.perf_counter()-started)*1000
