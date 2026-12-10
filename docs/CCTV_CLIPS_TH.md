# คลิป CCTV และการทดสอบ AiCS

ดาวน์โหลดคลิปได้จาก [โฟลเดอร์ Google Drive ของโปรเจกต์](https://drive.google.com/drive/folders/17b1nY5JS2-yTVcnMT7MbA6XdclLn1lww?usp=sharing) โดยใช้บัญชีที่มีสิทธิ์เข้าถึง จากนั้นเปิด **Live Monitoring → Video file → Upload & play video** หรือเลือกไฟล์ที่อัปโหลดแล้วใน Video library ไฟล์วิดีโอและฐานข้อมูลหน้างานไม่ถูกคอมมิตลง Git

## คลิป forklift และคนเดินที่มีอยู่เดิมบน Drive

| คลิป | สิ่งที่เห็นและการทดสอบที่เหมาะสม |
| --- | --- |
| [01_forklift_crossing_20s.mp4](https://drive.google.com/file/d/1LNBrSpbsSiZvQUdzptkEIkPsi33B1sOk/view?usp=drivesdk) | รถยกเลี้ยวผ่านทางข้าม เห็นคนขับในรถและคนงานข้างชั้นวางฝั่งซ้ายช่วงประมาณ 8–13 วินาที ใช้ดูการแยกคนขับจากคนเดินเข้าเขตทางรถ [ป้ายกำกับและผลทดสอบ](../training/forklift_crossing/README.md) |
| [02_forklift_loaded_20s.mp4](https://drive.google.com/file/d/173M_ArcZMibmMDU7cIKwHqDx6zVriRqt/view?usp=drivesdk) | ประมาณ 20 วินาที รถบรรทุกสินค้าเคลื่อนผ่านและเลี้ยว ช่วงต้นเห็นคนเดินสองคนบริเวณถนนใกล้ทางข้าม เหมาะทดสอบการตรวจคนในพื้นที่ทางรถและการติดตาม forklift ที่บรรทุกของ |
| [03_forklift_approaching_09s.mp4](https://drive.google.com/file/d/1_fGW2kmA5EoIIUj0MM7tQeNuoKRMtNRa/view?usp=drivesdk) | ประมาณ 9 วินาที รถวิ่งเข้าหากล้อง เห็นคนบริเวณขอบถนน ใช้ทดสอบรถในมุมด้านหน้าและคนใกล้พื้นที่ทางรถ |
| [Forklift_Speed_Alert_Desktop_Raw.mp4](https://drive.google.com/file/d/1LXWn8wOaBJwpWgtxgKVyF7Q80uSqjQby/view?usp=drivesdk) | ประมาณ 27 วินาที เป็นวิดีโอบันทึกหน้าจอการทดสอบ AiCS และการแจ้งเตือน forklift ที่อยู่ในโฟลเดอร์ `footage` ใช้ดูตัวอย่างการใช้งาน ไม่ใช่ไฟล์ CCTV ต้นฉบับ |

**ทดสอบคนเดินข้ามถนน:** เลือกคลิป 02 และวาดโซนบริเวณที่ต้องการเฝ้าระวัง การแจ้งคนเข้าโซนใน AiCS เป็นการตรวจว่าคนเข้าเขตที่กำหนด ไม่ได้พิสูจน์ว่าบุคคลข้ามถนนผิดกฎหรือคำนวณความเสี่ยงชนกับรถโดยอัตโนมัติ ในตัวอย่างเฟรมที่สุ่มช่วง 0–3 วินาที โมเดลคนตรวจพบกล่องบริเวณคนสองคน แต่ยังมีกรอบคะแนนต่ำอื่นในบางเฟรม

**ทดสอบความเร็วทางตรงและทางโค้ง:** วาด Forklift pathway บนพื้นราบ เลือกจุดมุมให้ตรงกับพื้นที่จริง และกรอกความกว้าง/ความยาวที่วัดจริงใน Speed calibration ก่อนตั้งขีดจำกัด km/h ตัวเลขตัวอย่าง 3 × 10 เมตรในโปรแกรมเป็นเพียงค่าเริ่มต้น ไม่ใช่ขนาดจริงของภาพนี้ บนทางโค้งควรแบ่งตรวจเป็นช่วงสั้น ๆ ที่สอบเทียบได้ เพราะระบบประมาณความเร็วจากการเปลี่ยนตำแหน่งระหว่างสองจุดในช่วงประมาณครึ่งวินาที มุมมองกล้อง การหมุนรถ การบัง และทางโค้งทำให้คลาดเคลื่อนได้ ต้องเทียบกับความเร็วอ้างอิงที่วัดจริงก่อนใช้ตัดสินความเร็วหน้างาน

ตรวจโมเดล forklift บนเครื่องโดยสุ่มทุก 0.5 วินาที ด้วย confidence 0.25: คลิป 01 มีผลตรวจ forklift อย่างน้อยหนึ่งกรอบใน 31 จาก 40 เฟรมตัวอย่าง, คลิป 02 ใน 31 จาก 40 และคลิป 03 ใน 5 จาก 18 ในการทดสอบเชิงหน้าที่ด้วยโซนเต็มภาพและขนาดสมมติ 3 × 10 เมตร ระบบคำนวณค่าความเร็วได้ใน 27, 26 และ 3 เฟรมตามลำดับ ขนาดนี้ไม่ได้วัดจากสถานที่จริง จึง **ไม่ใช่ผลยืนยันความเร็วจริงหรือความแม่นยำ** จำนวนเฟรมที่มีกรอบอาจรวมกรอบผิดหรือหลายคัน การตรวจคลิป 03 ไม่ต่อเนื่องเป็นข้อจำกัดที่ต้องปรับปรุง

## คลิป CCTV ที่เพิ่มสำหรับทดสอบ PPE และไฟ/ควัน

| คลิป | การใช้งาน |
| --- | --- |
| [factory_cctv_authorized_5_te10.mp4](https://drive.google.com/file/d/1UHCzicov9krON0ZkvOFifbKNSx13oB7m/view?usp=drivesdk) | 4.97 วินาที ภาพโรงงานที่เห็นพนักงานใส่เสื้อสะท้อนแสง ใช้ตรวจ PPE และกรณีที่คนถูกบังหรืออยู่ชิดขอบภาพ โมเดลเฉพาะคลิปแสดงสถานะเสื้อกั๊กรายคนและเตือนคนที่ไม่ใส่ [ผลทดสอบทุกเฟรม](../training/authorized_vest/README.md) |
| [factory_cctv_walkway_4_te3.mp4](https://drive.google.com/file/d/1uwuWVhxWybKEoAMSY5WFxyveEuLnGkR6/view?usp=drivesdk) | 4.18 วินาที คนเดินในโรงงานและคนทำงานใกล้เครื่องจักร ใช้ตรวจคนและ PPE ภาพทั้งสองคลิปมาจากกล้องมุมเดียวกัน |
| [firetrace-cnc-cctv-08-27.mp4](https://drive.google.com/file/d/1eNudL_IP3W-U85I_o9FbF-kviBhK2S_B/view?usp=drivesdk) | ประมาณ 18.99 วินาที ภาพเหตุเพลิงไหม้เครื่อง CNC ที่ผู้เผยแพร่ตัดต่อภาพซูมซ้อน ใช้ตรวจควัน ไฟ และคนใกล้ควัน ภาพสีขาวอาจรวมสารดับเพลิง ไม่สามารถยืนยันว่าเป็นควันทั้งหมด |
| [Arson005-19s-onward.mp4](https://drive.google.com/file/d/1r4JP0DmZ8s8OwAZkq1Dtw3LGRO-AohnY/view?usp=drivesdk) | ประมาณ 20.13 วินาที ภาพเหตุวางเพลิงจากกล้องเฝ้าระวัง ใช้ตรวจไฟและควัน ไม่ใช่ภาพในโรงงาน |
| [AICS_Detect_fire_and_smoke_Raw.mov](https://drive.google.com/file/d/12rxCm1g-TlAoKxRBd0SV-_QfT5iomQEG/view?usp=drivesdk) | ไฟล์บันทึกหน้าจอการทดสอบไฟ/ควันที่มีอยู่เดิมในโฟลเดอร์ `footage` |

คลิปโรงงาน 2 คลิปแรกมาจาก Önal และ Dandıl, [Video Dataset for Safe and Unsafe Behaviours](https://data.mendeley.com/datasets/xjmtb22pff/1), DOI 10.17632/xjmtb22pff.1, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ภาพ CNC มาจาก [Firetrace](https://www.youtube.com/watch?v=fYN0h0N8Wcw) ส่วน Arson005 มาจาก [UCF-Crime](https://huggingface.co/datasets/mteb/ucf-crime/blob/main/videos/Arson/Arson005_x264.mp4) ควรตรวจสิทธิ์การนำคลิปแต่ละแหล่งไปเผยแพร่ต่อก่อนใช้นอกบริบทที่ได้รับอนุญาต

## สิ่งที่เพิ่มเติมใน branch นี้

- รองรับ macOS และสคริปต์ `run_mac.command`; โหลดโมเดล PPE จาก GitHub Release ตาม README โดยไม่คอมมิต weights หรือข้อมูลหน้างาน
- เพิ่มโมเดลไฟ/ควันแยกคลาส โซน Fire & smoke, การยืนยันหลายเฟรม, ภาพ snapshot และประวัติแจ้งเตือน
- เพิ่มโมเดลตรวจคนแยกจาก PPE พร้อม fallback และลดกรอบรองเท้าที่แสดงผิดโดยอาศัยตำแหน่งคน
- เพิ่มเหตุการณ์คนใกล้ไฟ/ควันโดยประมาณจากระยะของกรอบในภาพ พร้อมตัวกรองประวัติ ไม่ใช่การวัดระยะจริงเป็นเมตร
- เพิ่มเอกสารผลตรวจและชุดทดสอบ โดยยังพบข้อจำกัด: เสื้อสะท้อนแสงอาจตรวจไม่พบ คนอาจถูกตรวจผิด และไฟขนาดเล็กในคลิป CNC อาจไม่ผ่านการยืนยัน

รายละเอียดอยู่ใน [FIRE_SMOKE.md](FIRE_SMOKE.md), [PERSON_DETECTION_REVIEW.md](PERSON_DETECTION_REVIEW.md), [PPE_FACTORY_CCTV_TEST.md](PPE_FACTORY_CCTV_TEST.md) และ [CNC_PROXIMITY_REVIEW.md](CNC_PROXIMITY_REVIEW.md)
