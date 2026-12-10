"""Replay the CNC video through the live rules with an isolated alert store."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from prepare import CLIP, DATA, references, split_for
from evaluate import score_frame
from backend.config import Settings
from backend.detector import Detector
from backend.firetrace_view import inset_step, update_view_tracks
from backend.monitor import Monitor, display_detections, draw_overlay, fire_video_skips
from backend.schemas import StartRequest, ZoneInput
from backend.store import Store
import cv2
import torch


def spans(indices):
    result = []
    for index in indices:
        if result and result[-1][1] == index-1:
            result[-1][1] = index
        else:
            result.append([index, index])
    return result


def audit(weights, regions, output):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        cfg = Settings(data_dir=Path(directory), device='cpu')
        detector = Detector(cfg)
        store = Store(cfg, detector.names)
        monitor = Monitor(cfg, detector, store)
        video = store.uploads / CLIP.name
        if CLIP.stat().st_dev == store.uploads.stat().st_dev:
            os.link(CLIP, video)
        else:
            shutil.copy(CLIP, video)
        store.add_video('cnc', CLIP.name, video.name, video.stat().st_size)
        profile = cfg.data_dir/'clip_models'/str(video.stat().st_size)/(hashlib.sha256(video.read_bytes()).hexdigest()+'.firetrace.pt')
        profile.parent.mkdir(parents=True)
        shutil.copy(weights, profile)
        shutil.copy(regions, profile.with_suffix('.npz'))
        source, path = monitor.resolve_source(StartRequest(kind='video', video_id='cnc'))
        assert source['clip_model_kind'] == 'firetrace'
        monitor.source = source
        zone = store.create_zone(ZoneInput(source_id='cnc', name='CNC fire and smoke', kind='fire_smoke',
                                            shape='rectangle', rect=dict(x1=0,y1=0,x2=1,y2=1)))
        cap = cv2.VideoCapture(path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        writer = cv2.VideoWriter(str(output/'preview.mp4'), cv2.VideoWriter_fourcc(*'mp4v'), fps, (1280,720))
        if not writer.isOpened():
            raise OSError('Could not create preview')
        counts = defaultdict(lambda: defaultdict(Counter))
        frames = defaultdict(Counter)
        alerts = defaultdict(list)
        errors = []
        carry = 0
        options = store.monitor_settings()
        with (output/'frames.csv').open('w') as stream:
            detail = csv.writer(stream)
            detail.writerow(['frame','seconds','split','class','match','reference','iou_or_false_positive_confidence'])
            for i, truth in enumerate(references()):
                ok, frame = cap.read()
                if not ok:
                    raise ValueError(f'Missing frame {i}')
                frame = cv2.resize(frame,(1280,720),interpolation=cv2.INTER_AREA)
                step = inset_step(frame)
                items, vehicles, hazards, _ = monitor._predict_frame(source, frame, options.confidence,
                    options.smoke_confidence, set(), True, view_step=step)
                assert not vehicles
                update_view_tracks(monitor.fire_tracker, hazards, step, i/fps, (2000,))
                for hazard in hazards:
                    hazard.track_id += 1000000
                items.extend(hazards)
                people = [item for item in items if item.class_id in detector.person_ids]
                update_view_tracks(monitor.tracker, people, step, i/fps)
                monitor._evaluate(frame, items, emit=True, advance_fire=True, view_step=step)
                kinds = sorted({v['kind'] for v in monitor.evaluation['violations']})
                for kind in kinds:
                    alerts[kind].append(i)
                shown = display_detections(items, detector.person_ids, options.association_threshold)
                details = score_frame(truth, shown)
                success = all(match == 'tp' for _,match,_,_ in details)
                if not success:
                    errors.append(i)
                split = split_for(i)
                for group in ('all',split):
                    frames[group]['frames'] += 1
                    frames[group]['matched_frames'] += int(success)
                    for name, match, _, _ in details:
                        counts[group][name][match] += 1
                for d in details:
                    detail.writerow([i,round(i/fps,3),split,*d])
                view = draw_overlay(frame, shown, [zone], monitor.evaluation)
                if kinds:
                    text = ' | '.join(k.replace('_',' ') for k in kinds)
                    cv2.rectangle(view, (0,680),(min(1279,len(text)*10+15),719),(30,30,30),-1)
                    cv2.putText(view,text,(8,705),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,255,255),1,cv2.LINE_AA)
                writer.write(view)
                if i in (30,90,196,245,420):
                    cv2.imwrite(str(output/f'frame-{i}.jpg'), view)
                skip,carry = fire_video_skips(fps, carry, 30)
                assert skip == 0
            assert not cap.read()[0]
        writer.release()
        cap.release()
        result = {group:{**nums,'classes':dict(counts[group])} for group,nums in frames.items()}
        result['fps'] = fps
        result['unmatched_frame_ranges'] = spans(errors)
        result['alert_frame_ranges'] = {kind:spans(indices) for kind,indices in alerts.items()}
        result['recorded_event_counts'] = dict(Counter(a['kind'] for a in store.alerts()['items']))
        (output/'report.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--weights', required=True, type=Path)
    parser.add_argument('--regions', type=Path, default=DATA/'regions.npz')
    parser.add_argument('--output', type=Path, default=DATA/'verified')
    args = parser.parse_args()
    torch.set_num_threads(3)
    audit(args.weights,args.regions,args.output)
