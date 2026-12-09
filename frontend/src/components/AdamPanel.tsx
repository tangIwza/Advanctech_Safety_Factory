import { useEffect, useRef, useState } from 'react';
import { readToken, websocketUrl } from '../api';
import { Card } from './ui';

const labels = ['Alarm 1', 'Alarm 2', 'ไฟเขียว · ปกติ', 'ไฟส้ม · เตือน', 'ไฟแดง · อันตราย'];

export default function AdamPanel() {
  const socket = useRef<WebSocket | null>(null);
  const [status, setStatus] = useState('ยังไม่ได้เชื่อมต่อ');
  const [active, setActive] = useState<number[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const close = () => { socket.current?.close(); socket.current = null; };
    const timer = window.setInterval(() => {
      if (socket.current?.readyState === WebSocket.OPEN) socket.current.send('ping');
    }, 5000);
    window.addEventListener('pagehide', close);
    return () => { window.clearInterval(timer); window.removeEventListener('pagehide', close); close(); };
  }, []);

  function connect() {
    if (socket.current) return;
    const token = readToken();
    const url = new URL(websocketUrl());
    url.pathname = '/ws/adam';
    const ws = new WebSocket(url, token ? ['adam', 'bearer.' + token] : ['adam']);
    socket.current = ws;
    setBusy(true);
    setStatus('กำลังเชื่อมต่อ');
    ws.onmessage = event => {
      if (socket.current !== ws) return;
      let channels: unknown;
      try { channels = JSON.parse(event.data)?.active; } catch { channels = null; }
      if (!Array.isArray(channels) || !channels.every(n => Number.isInteger(n) && n >= 1 && n <= 5)) {
        ws.close(4002, 'Unsupported output state');
        return;
      }
      setActive(channels);
      setStatus('เชื่อมต่อแล้ว');
      setBusy(false);
    };
    ws.onclose = event => {
      if (socket.current !== ws) return;
      socket.current = null;
      setBusy(false);
      setActive(null);
      setStatus(event.code === 4002 ? 'รูปแบบสถานะไม่ตรงกับแผง กรุณาตรวจเวอร์ชัน backend' : event.code === 1000 ? 'ตัดการเชื่อมต่อแล้ว' : event.code === 4409 ? 'มีแผงอื่นกำลังควบคุม' : 'การเชื่อมต่อขัดข้อง · ยืนยันสถานะเอาต์พุตไม่ได้');
    };
  }

  function send(command: string) {
    if (busy || socket.current?.readyState !== WebSocket.OPEN) return;
    setBusy(true);
    socket.current.send(command);
  }

  return <Card className="max-w-3xl p-5 space-y-5">
    <div><h2 className="font-bold">ทดสอบเอาต์พุต ADAM-6050</h2>
      <p className="text-sm text-gray-500">10.0.0.1 · Modbus TCP 502 · Device ID 1</p></div>
    <p className="text-sm">กดเพื่อเปิดหรือปิดแต่ละคู่ได้พร้อมกันทั้งสองคู่ ไฟส้มทำงานคู่กับ Alarm 1 และไฟแดงคู่กับ Alarm 2 เมื่อปิดคู่สุดท้าย ไฟเขียวจะติดอีกครั้ง</p>
    <div role="status">{status}{active !== null && (active.length ? ' · ON: ' + active.map(n => 'DO' + n).join(', ') : ' · ทุกช่อง OFF')}</div>
    <div className="flex flex-wrap gap-2">{labels.map((name, i) =>
      <button key={name} aria-pressed={active?.includes(i + 1) ?? false} className={active?.includes(i + 1) ? 'btn-primary' : 'btn-secondary'}
        disabled={busy || active === null || (i === 2 && (active.includes(4) || active.includes(5)))} onClick={() => send(String(i + 1))}>DO{i + 1} · {name}</button>)}</div>
    <div className="flex gap-2">
      {active === null ? <button className="btn-primary" disabled={busy} onClick={connect}>เชื่อมต่อและเปิดไฟเขียว</button> :
        <button className="btn-secondary" disabled={busy} onClick={() => send('disconnect')}>ตัดการเชื่อมต่อ</button>}
      <button className="btn-secondary" disabled={busy || active === null} onClick={() => send('0')}>ปิดทุกช่อง</button>
    </div>
  </Card>;
}
