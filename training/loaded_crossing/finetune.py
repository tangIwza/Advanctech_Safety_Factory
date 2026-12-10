"""Fine-tune the forklift/person detector on the camera's road view."""
import os
import shutil
from pathlib import Path
import argparse
from prepare import ROOT, CROSSING, RECORDINGS, add_clip_argument

os.environ.setdefault('YOLO_OFFLINE', 'true')
os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT/'backend/data/ultralytics'))
import torch
from ultralytics import YOLO

def stop_at_presentation_epoch(trainer):
    # Retain the learning-rate schedule used during the presentation experiment.
    if trainer.epoch + 1 == 12:
        trainer.stop = True


def refine_walker(rec, checkpoint):
    # The worker is visible beside the rack for only a few seconds.
    # Repeat training positives only, keeping the validation and test lists intact.
    import yaml
    files = (rec.data / 'train.txt').read_text().splitlines()
    positives = []
    for name in files:
        label = rec.data / 'labels' / (Path(name).stem + '.txt')
        if any(line.startswith('1 ') for line in label.read_text().splitlines()):
            positives.append(name)
    (rec.data / 'train_balanced.txt').write_text('\n'.join(files + positives * 4) + '\n')
    config = yaml.safe_load((rec.data / 'data.yaml').read_text())
    config['train'] = 'train_balanced.txt'
    dataset = rec.data / 'balanced.yaml'
    dataset.write_text(yaml.safe_dump(config))
    model = YOLO(str(checkpoint))
    model.train(data=str(dataset), project=str(rec.data/'runs'), name='balanced',
                epochs=8, patience=8, imgsz=960, batch=6, workers=0, device='cpu',
                rect=True, freeze=15, optimizer='AdamW', lr0=.00055, lrf=.12,
                warmup_epochs=.5, translate=.025, scale=.1, fliplr=.3, mosaic=0,
                amp=False, plots=False, seed=36, verbose=False)
    return model.trainer.last


def save_weights(rec, checkpoint):
    (rec.data/'weights').mkdir(exist_ok=True)
    dest = rec.data/'weights'/f'{rec.prefix}.pt'
    if rec is CROSSING:
        payload = torch.load(checkpoint, map_location='cpu', weights_only=False)
        payload['road_visibility'] = {'lift_width_px': 58, 'walker_height_px': 26, 'walker_confidence': .38,
                                     'cab_bottom_fraction': .76}
        torch.save(payload, dest)
    else:
        shutil.copyfile(checkpoint, dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    add_clip_argument(parser)
    rec = RECORDINGS[parser.parse_args().clip]
    torch.set_num_threads(4)
    model = YOLO(str(rec.initial_weights))
    model.add_callback('on_fit_epoch_end', stop_at_presentation_epoch)
    model.train(data=str(rec.data/'data.yaml'), project=str(rec.data/'runs'), name='crossing',
                epochs=32, patience=8, imgsz=960, batch=6, workers=0, device='cpu',
                rect=True, freeze=15, optimizer='AdamW', lr0=.0015, lrf=.12,
                warmup_epochs=1, translate=.025, scale=.1, fliplr=.3, mosaic=0,
                amp=False, plots=False, seed=36, verbose=False)
    checkpoint = model.trainer.best
    if rec is CROSSING:
        checkpoint = refine_walker(rec, checkpoint)
    save_weights(rec, checkpoint)
