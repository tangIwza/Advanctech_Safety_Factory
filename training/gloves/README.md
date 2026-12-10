# ตัวตรวจถุงมือสำหรับ AiCS

โมเดลนี้ตรวจถุงมือที่สวมอยู่ทีละข้าง เว็บใช้กรอบจากโมเดลนี้เป็นคลาส `5 gloves` ร่วมกับผล PPE และคนจากโมเดลเดิม ใช้ได้ทั้งกับกล้องและไฟล์วิดีโอ โดยทำงานจากภาพที่รับเข้ามาโดยตรง

## ข้อมูลที่ใช้

- คลิป Photo Booth มีป้ายถุงมือ 254 กรอบใน 127 ภาพ แบ่งตามช่วงเวลาเป็นภาพฝึก 66 ภาพ ภาพตรวจระหว่างฝึก 16 ภาพ และภาพทดสอบ 21 ภาพ เว้นระยะอีก 24 ภาพระหว่างช่วงเพื่อหลีกเลี่ยงเฟรมที่คล้ายกันมาก
- ชุด Ultralytics Construction-PPE มีทั้งภาพที่คนเก็บรวบรวมและภาพที่สร้างขึ้น ใช้ 640 ภาพฝึกและ 160 ภาพตั้งค่าจากส่วน train ส่วน val ทางการอีก 200 ภาพใช้ทดสอบ รุ่นนี้ใช้เฉพาะป้ายถุงมือเป็นเป้าหมาย และใช้ป้ายมือเปล่าเพื่อวัดการตีกรอบผิด ชุดข้อมูลและป้ายกำกับโดยทีม Ultralytics พฤศจิกายน 2026 [ชุดข้อมูล](https://docs.ultralytics.com/datasets/detect/construction-ppe/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- ชุดทดสอบภายนอกวัดความสามารถในการตรวจถุงมือข้ามภาพและฉาก ข้อมูลชุดนี้ไม่มีรหัสผู้สวมสำหรับคำนวณผลแยกรายคน

## เทรนและตรวจสอบ

รันคำสั่งจากโฟลเดอร์โครงการ โดยแทนที่เส้นทางไฟล์ ZIP และโฟลเดอร์ผลลัพธ์ตามเครื่อง สคริปต์ฝึกใช้ส่วนสกัดคุณลักษณะของ PPE เดิมและฝึกส่วนตรวจถุงมือ ทั้งตำแหน่งกรอบและความมั่นใจของโมเดล

```sh
.venv/bin/python training/gloves/train.py /path/to/gloves-yolo.zip /path/to/construction-ppe.zip /path/to/run
.venv/bin/python training/gloves/export.py /path/to/gloves-yolo.zip /path/to/construction-ppe.zip /path/to/run/runs/gloves/weights/best.pt /path/to/run/candidate.pt
.venv/bin/python training/gloves/appearance.py /path/to/gloves-yolo.zip /path/to/construction-ppe.zip /path/to/run/candidate.pt /path/to/run/best.gloves.pt
.venv/bin/python training/gloves/evaluate.py /path/to/gloves-yolo.zip /path/to/run/best.gloves.pt /path/to/run/test.json --split test --public /path/to/construction-ppe.zip --nms-iou .45
```

ภายในไฟล์โมเดลมีตัวตรวจซ้ำที่เรียนรู้จากภาพตัดบริเวณถุงมือและมือเปล่า เพื่อตัดกรอบที่ดูคล้ายถุงมือแต่มีลักษณะของมือเปล่าออก โดยไม่มีคลาสมือเปล่าที่แสดงบนเว็บ

การทดสอบเทียบหนึ่งกรอบต่อหนึ่งถุงมือ โดยใช้ confidence 0.25 และ IoU อย่างน้อย 0.50 พร้อมย่อภาพด้วยกติกาเดียวกับ Live Monitoring การเลือกขนาดภาพและปรับความมั่นใจใช้เฉพาะชุดตรวจระหว่างฝึก เมื่อยอมรับผลแล้วให้วางไฟล์ `best.gloves.pt` ข้าง `models/best.pt` แล้วรีสตาร์ต backend ตรวจสถานะ `glove_model.loaded` ได้ที่ `/api/classes`
