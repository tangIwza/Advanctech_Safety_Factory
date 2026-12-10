"""Fit the upper-edge appearance fallback using only labelled training frames."""
import cv2
import numpy as np
import torch

from prepare import CLIP, DATA, partition, references
from backend.vest_detector import EDGE_ROI, edge_strip


def fit(weights, destination):
    samples = []
    boxes = []
    capture = cv2.VideoCapture(str(CLIP))
    for i, labels in enumerate(references()):
        ok, frame = capture.read()
        if not ok:
            raise ValueError(f'Missing frame {i}')
        if partition(i) != 'train':
            continue
        box = next(box for name, _, box in labels if name == 'edge')
        x, y, right, bottom = np.rint(box).astype(int)
        boxes.append([x-EDGE_ROI[0], y-EDGE_ROI[1], right-EDGE_ROI[0], bottom-EDGE_ROI[1]])
        samples.append(edge_strip(frame).copy())
    capture.release()
    checkpoint = torch.load(weights, map_location='cpu', weights_only=False)
    checkpoint['edge_appearance'] = {
        'samples': torch.from_numpy(np.stack(samples)), 'boxes': torch.tensor(boxes)
    }
    destination.parent.mkdir(exist_ok=True, parents=True)
    torch.save(checkpoint, destination)


if __name__ == '__main__':
    fit(DATA/'runs/vest/weights/best.pt', DATA/'weights/vest.pt')
