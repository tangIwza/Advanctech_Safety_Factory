import os
from prepare import DATA, ROOT

os.environ.setdefault('YOLO_OFFLINE','true')
os.environ.setdefault('YOLO_CONFIG_DIR',str(ROOT/'backend/data/ultralytics'))
import torch
from ultralytics import YOLO

if __name__=='__main__':
    torch.set_num_threads(4)
    model=YOLO(str(ROOT/'models/fire-smoke-yolov8n.pt'))
    model.train(data=str(DATA/'data.yaml'),project=str(DATA/'runs'),name='vest',epochs=44,
                patience=12,imgsz=640,batch=8,workers=0,device='cpu',freeze=8,
                optimizer='AdamW',lr0=.002,lrf=.10,warmup_epochs=1,translate=.035,scale=.11,
                mosaic=.12,close_mosaic=5,fliplr=.4,amp=False,plots=False,seed=41,verbose=False)
