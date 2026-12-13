const fs = require('node:fs');
const path = require('node:path');
const sharp = require('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/sharp');

const out = __dirname;
const sha = '06d9c46599de696cd88876fea0befb0248d2de2c';
const repo = 'https://github.com/tangIwza/Advanctech_Safety_Factory';
const src = (file, lines='') => `${repo}/blob/${sha}/${file}${lines ? '#L'+lines : ''}`;
const C = {ink:'#17263c', muted:'#53657a', line:'#b7c7d6', blue:'#245fd3', teal:'#087d7b', tealLight:'#eef9f7', blueLight:'#eef4ff', amber:'#a25b07', amberLight:'#fff5e6', bg:'#f7f9fc', white:'#ffffff'};
const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
let pieces, bounds;
function start(title, desc) {
  pieces = [`<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" role="img" aria-labelledby="title desc"><title id="title">${esc(title)}</title><desc id="desc">${esc(desc)}</desc><defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="4" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L8,4 L0,8" fill="none" stroke="${C.muted}" stroke-width="1.5"/></marker></defs><rect width="1920" height="1080" fill="${C.bg}"/>`];
  bounds=[];
}
function rect(x,y,w,h,fill=C.white,stroke=C.line,r=18,dash='') {
  bounds.push({x,y,w,h}); pieces.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="2" ${dash ? `stroke-dasharray="${dash}"` : ''}/>`);
}
function text(x,y,s,size=24,weight=400,color=C.ink,opts='') {
  pieces.push(`<text x="${x}" y="${y}" fill="${color}" font-family="Segoe UI,Arial,sans-serif" font-size="${size}" font-weight="${weight}" ${opts}>${esc(s)}</text>`);
}
function lines(x,y,a,size=24,color=C.muted,leading=34,weight=400) { a.forEach((s,i)=>text(x,y+i*leading,s,size,weight,color)); }
function linkLine(d,dashed=false) {pieces.push(`<path d="${d}" fill="none" stroke="${C.muted}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" marker-end="url(#arrow)" ${dashed?'stroke-dasharray="8 7"':''}/>`);}
function pill(x,y,w,s,color=C.teal) {rect(x,y,w,34,color,color,9);text(x+w/2,y+24,s,18,600,C.white,'text-anchor="middle"');}
function footer(label) {
  pieces.push(`<path d="M68 1015 H1852" stroke="${C.line}" stroke-width="1"/>`);
  text(68,1048,'AiCS  |  Implemented architecture on GitHub main 06d9c46  |  Reviewed 10 Dec 2026',19,400,C.muted);
  text(1852,1048,label,19,600,C.muted,'text-anchor="end"');
}
async function save(name) {
  if(bounds.some(b=>b.x<0||b.y<0||b.x+b.w>1920||b.y+b.h>1080)) throw Error('Shape outside canvas');
  const svg=pieces.join('\n')+'</svg>';
  fs.writeFileSync(path.join(out,name+'.svg'),svg);
  await sharp(Buffer.from(svg)).resize(3840,2160).png().toFile(path.join(out,name+'.png'));
  await sharp(Buffer.from(svg)).resize(1440,810).png().toFile(path.join(out,name+'-preview.png'));
}

async function aiDiagram() {
  start('AiCS AI architecture','Full-frame YOLO inference followed by normalized detections, short-lived tracking, geometric safety rules, temporal confirmation and event outputs.');
  text(68,65,'01 / AI ARCHITECTURE',22,700,C.teal);
  text(68,128,'Object detection becomes safety events through explicit rules',49,700);
  text(68,175,'Local inference with task-specific models, then spatial association, tracking and temporal confirmation',25,400,C.muted);
  ['INPUT','LEARNED DETECTION','ASSOCIATION & MOTION','SAFETY DECISIONS'].forEach((s,i)=>text([68,365,958,1341][i],226,s,20,700,C.muted));
  rect(68,250,244,480,C.blueLight,'#bbcdf2');
  text(92,300,'Video frames',28,700);
  lines(92,344,['Camera or file','Sequential playlist'],23);
  pieces.push('<path d="M92 389 H288" stroke="#bbcdf2" stroke-width="2"/>');
  text(92,434,'OpenCV',27,700,C.blue);
  lines(92,475,['Decode and resize','to fit 1280 × 960'],23);
  text(92,585,'Full image',25,700);
  lines(92,624,['Models see the','whole frame.','Zones apply later.'],22);
  linkLine('M312 490 H365');
  rect(365,250,540,480,C.white,'#a4ceca');
  const cards=[
    {y:275,title:'Custom PPE YOLO',body:'best.pt  |  10 detection classes',body2:'8 wearable PPE + person + foot',opt:false},
    {y:381,title:'Dedicated person detector',body:'yolo11s.pt  |  if installed',body2:'Replaces PPE-model person boxes',opt:true},
    {y:487,title:'Truck and forklift detectors',body:'YOLO11-S truck + YOLOv8-S forklift',body2:'Run for enabled pathway classes',opt:true},
    {y:593,title:'Fire and smoke detector',body:'fire-smoke-yolov8n.pt',body2:'Runs for enabled fire/smoke zones',opt:true}
  ];
  cards.forEach(v=>{rect(385,v.y,500,91,v.opt?C.white:C.tealLight,v.opt?'#a7bdbd':C.teal,12,v.opt?'6 5':'');text(404,v.y+29,v.title,25,700,C.teal);text(404,v.y+56,v.body,21,400,C.ink);text(404,v.y+80,v.body2,20,400,C.muted);});
  text(385,715,'Logical branches; sequential model calls',19,600,C.muted);
  linkLine('M905 490 H958');
  rect(958,250,330,480,C.tealLight,'#a4ceca');
  text(984,299,'Unified detections',26,700,C.teal);
  lines(984,335,['Box + class + confidence','Coordinates normalized 0–1'],20,C.muted,29);
  text(984,414,'Short-lived IoU tracks',25,700);
  lines(984,450,['People, vehicles, hazards','Object continuity across frames'],20,C.muted,29);
  text(984,529,'PPE → person',25,700);
  lines(984,565,['Overlap assigns one owner','per detected PPE box'],21,C.muted,29);
  text(984,641,'Vehicle motion',25,700);
  lines(984,676,['Ground-plane calibration','enables speed in km/h'],21,C.muted,29);
  linkLine('M1288 490 H1341');
  rect(1341,250,511,480,C.white,'#a4ceca');
  text(1367,299,'Deterministic rule engine',28,700,C.teal);
  const ruleRows=[['PPE compliance','Required items minus associated detections'],['Zone membership','PPE, no-entry and vehicle pathways'],['Vehicle events','Pathway exit, intrusion and calibrated speed'],['Hazard confirmation','Fire/smoke persistence and person proximity']];
  ruleRows.forEach((v,i)=>{text(1367,361+i*88,v[0],25,700);text(1367,392+i*88,v[1],20,400,C.muted);});
  linkLine('M1596 730 V780');
  rect(958,780,894,170,C.blueLight,'#bbcdf2');
  text(984,820,'Event and monitoring outputs',28,700,C.blue);
  lines(984,862,['Live detections and violations → browser overlays','Deduplicated alerts → SQLite + annotated snapshots','Selected conditions → ADAM digital output demand'],23,C.ink,32);
  rect(68,780,837,170,C.white,C.line);
  text(92,819,'Offline training and deployment',27,700);
  lines(92,859,['SH17 → 17-to-10 class remap → YOLO training → best.pt','Official train/validation splits retained; weights installed separately'],22,C.muted,32);
  text(92,929,'Dashed detector cards are conditional; no training runs during monitoring',19,400,C.muted);
  text(958,987,'Tracking and rules are application logic; the diagram does not assert neural layer topology',20,400,C.muted);
  footer('AI pipeline');
  await save('01-ai-architecture');
}

async function systemDiagram() {
  start('AiCS system architecture','A browser connects through REST and WebSockets to one FastAPI process on an edge computer. That process captures one source, runs models, stores evidence locally and can command ADAM I/O over Modbus TCP.');
  text(68,65,'02 / SYSTEM ARCHITECTURE',22,700,C.blue);
  text(68,128,'One edge host connects video, operators and hardware outputs',49,700);
  text(68,175,'React interface + FastAPI modular application + local AI, database and evidence storage',25,400,C.muted);
  rect(68,300,250,415,C.white,C.line);
  text(92,345,'Video inputs',28,700);
  text(92,400,'IP / CCTV camera',23,700,C.blue);
  text(92,432,'RTSP / HTTP streams',20,400,C.muted);
  text(92,493,'USB webcam',23,700,C.blue);
  text(92,525,'Backend camera index',20,400,C.muted);
  text(92,586,'Uploaded video',23,700,C.blue);
  lines(92,618,['MP4 / AVI / MOV','Sequential playlist'],20,C.muted,29);
  rect(390,225,810,735,'#f1f5fb','#94afce',22);
  text(418,267,'EDGE COMPUTER  /  Windows or macOS',25,700,C.blue);
  text(418,299,'One FastAPI process, one shared active source',21,400,C.muted);
  rect(418,330,328,280,C.white,'#9ab7d8');
  text(442,372,'Monitoring worker',28,700,C.teal);
  lines(442,418,['OpenCV capture','Local YOLO inference','Tracking + zone rules','Event lifecycle + snapshots'],23,C.ink,39);
  text(442,585,'CPU or NVIDIA CUDA',20,600,C.muted);
  rect(823,330,349,280,C.white,'#9ab7d8');
  text(847,372,'API and live stream',27,700,C.blue);
  lines(847,418,['FastAPI + Uvicorn','REST controls and history','JSON + binary JPEG over WS','Serves built React files'],22,C.ink,39);
  text(847,585,'main.py + adam.py',20,600,C.muted);
  linkLine('M318 470 H418');
  linkLine('M746 470 H823');
  rect(418,683,328,167,C.white,'#9ab7d8');
  text(442,725,'SQLite / WAL',27,700);
  lines(442,763,['Zones, settings, videos','Alerts, acknowledge, resolve'],22,C.muted,32);
  rect(823,683,349,167,C.white,'#9ab7d8');
  text(847,725,'Local filesystem',27,700);
  lines(847,763,['Model checkpoint files','Uploaded videos + snapshots'],22,C.muted,32);
  linkLine('M582 610 V683');
  linkLine('M998 610 V683');
  text(418,898,'Single worker launch on 127.0.0.1:8000',22,600,C.blue);
  text(418,932,'Shared operator workspace; source-specific zones',21,400,C.muted);
  rect(1375,245,477,340,C.blueLight,'#bbcdf2');
  text(1401,290,'Operator browser',31,700,C.blue);
  text(1401,332,'React + TypeScript + Tailwind',23,600);
  lines(1401,380,['Live JPEG + canvas overlays','Zone editor and source controls','Alert history, evidence and CSV','Model, settings and ADAM panels'],23,C.ink,39);
  text(1401,559,'Up to 16 viewers share one monitor',20,400,C.muted);
  linkLine('M1375 364 H1200 V364 H1172');
  text(1278,339,'REST',21,600,C.blue,'text-anchor="middle"');
  linkLine('M1172 477 H1375');
  text(1273,454,'WS: state + JPEG',20,600,C.blue,'text-anchor="middle"');
  rect(1375,683,477,230,C.amberLight,'#dcc39d');
  text(1401,727,'ADAM-6050 I/O',30,700,C.amber);
  lines(1401,770,['Modbus TCP  |  10.0.0.1:502','Digital outputs DO1–DO5','Manual control + selected auto triggers'],22,C.ink,34);
  text(1401,890,'Live-camera auto path currently covers PPE',20,400,C.amber);
  linkLine('M1172 570 H1284 V794 H1375');
  text(1266,650,'Modbus',20,600,C.amber,'text-anchor="middle"');
  text(1266,677,'TCP',20,600,C.amber,'text-anchor="middle"');
  text(1375,946,'Manual I/O uses a separate /ws/adam connection',20,400,C.muted);
  text(68,990,'Default transport is local HTTP/WS. A TLS reverse proxy is an additional deployment component when remote access is required.',21,400,C.muted);
  footer('Runtime and deployment');
  await save('02-system-architecture');
}

async function main(){await aiDiagram();await systemDiagram(); console.log('Created two SVG diagrams, two 4K PNG diagrams, and two previews.');}
main().catch(e=>{console.error(e);process.exitCode=1;});
