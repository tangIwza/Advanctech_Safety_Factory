"""Geometry of the publisher's animated zoom, for the Firetrace recording profile."""
from dataclasses import replace

import cv2
import numpy as np


def inset_step(frame):
    # The editor uses 15 discrete zoom sizes. Recognize its two yellow edges
    # from the image so seeking, restarts and sampled playback stay aligned.
    small = cv2.resize(frame, (480, 270), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    yellow = cv2.inRange(hsv, (20, 20, 165), (42, 145, 255)) != 0
    for step in range(15, 0, -1):
        x, y, w, h = inset_rect(step)
        columns = np.linspace(x+2, x+w-3, 24).astype(int)
        edges = [yellow[row-1:row+2, columns].any(axis=0).mean() for row in (y, y+h-1)]
        if min(edges) >= .80:
            return step
    return 0


def inset_rect(step):
    return round(89.5 - 4.4*step), round(135 - 6.5*step), 23*step, 13*step


def analysis_frame(frame, step):
    if not step:
        return frame
    height, width = frame.shape[:2]
    x, y, w, h = inset_rect(step)
    x1, y1 = round(x*width/480), round(y*height/270)
    x2, y2 = round((x+w)*width/480), round((y+h)*height/270)
    clean = frame.copy()
    if step < 15:
        # During the zoom animation the wide view is the reference.
        clean[max(0,y1-2):y2+2, max(0,x1-2):x2+2] = 0
    else:
        # The enlarged image duplicates the upper-right patch of the wide shot.
        clean[:round(97*height/270), round(308*width/480):] = 0
        clean[y1:y2, x1:x2] = frame[y1:y2, x1:x2]
    return clean


def camera_box(box, step):
    """Map a displayed box to the original camera for cross-view proximity."""
    if step != 15:
        return box
    x, y, w, h = inset_rect(step)
    x1,y1,x2,y2 = box
    if not (x <= (x1+x2)*240 <= x+w and y <= (y1+y2)*135 <= y+h):
        return box
    # Registered using fixed machine/ladder landmarks in both views.
    return tuple((309.22+(v*480-25)*.503)/480 if i%2 == 0 else
                 (-.92+(v*270-38.5)*.503)/270 for i,v in enumerate(box))

def update_view_tracks(tracker, detections, step, now, expanding_classes=()):
    """Match in the camera view and retain the original boxes for display."""
    if not step:
        tracker.update(detections, now, expanding_classes)
        return
    camera_detections = [replace(item, bbox=camera_box(item.bbox, step)) for item in detections]
    tracker.update(camera_detections, now, expanding_classes)
    for item, tracked in zip(detections, camera_detections):
        item.track_id = tracked.track_id
