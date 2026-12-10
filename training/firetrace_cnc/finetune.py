"""Fine-tune a recording-specific person, visible flame and plume detector."""
import argparse
import os
from pathlib import Path
from prepare import DATA, ROOT

os.environ.setdefault('YOLO_OFFLINE','true')
os.environ.setdefault('YOLO_CONFIG_DIR',str(ROOT/'backend/data/ultralytics'))
import torch
from ultralytics import YOLO

if __name__ == '__main__':
    torch.set_num_threads(4)
    parser = argparse.ArgumentParser()
    parser.add_argument('--weights', type=Path, default=ROOT/'models/fire-smoke-yolov8n.pt')
    parser.add_argument('--data', type=Path, default=DATA/'data.yaml')
    parser.add_argument('--epochs', type=int, default=60)
    parser.add_argument('--name', default='cnc')
    args = parser.parse_args()
    model = YOLO(str(args.weights))
    model.train(data=str(args.data),project=str(DATA/'runs'),name=args.name,epochs=args.epochs,
                patience=15,imgsz=640,batch=8,workers=0,device='cpu',freeze=7,
                optimizer='AdamW',lr0=(.0003 if args.weights.name != 'fire-smoke-yolov8n.pt' else .0015),lrf=.08,warmup_epochs=1,
                translate=.025,scale=.08,mosaic=.08,close_mosaic=min(8, args.epochs),fliplr=.15,
                amp=False,plots=False,seed=31,verbose=False)
