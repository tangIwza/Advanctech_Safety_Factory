import { useRef, useState } from 'react';
import { normalizedPoint } from '../geometry';
import type { DisplayFrame, Point, ReferenceLineCalibration } from '../types';

type Line = Pick<ReferenceLineCalibration, 'start' | 'end'>;
type Props = {
  frame: DisplayFrame | null;
  value: Line | null;
  distance: number;
  onChange: (line: Line | null) => void;
};

const longEnough = (a: Point, b: Point) => Math.hypot(b.x - a.x, b.y - a.y) >= .005;

export default function ReferenceLinePicker({ frame, value, distance, onChange }: Props) {
  const image = useRef<HTMLImageElement>(null);
  const pressed = useRef<Point | null>(null);
  const [start, setStart] = useState<Point | null>(null);
  const [hover, setHover] = useState<Point | null>(null);
  const [snapshot, setSnapshot] = useState<{ url: string; width: number; height: number } | null>(null);
  const [error, setError] = useState('');

  const freeze = () => {
    const element = image.current;
    if (snapshot || !element?.complete || !element.naturalWidth) return;
    const canvas = document.createElement('canvas');
    canvas.width = element.naturalWidth; canvas.height = element.naturalHeight;
    const context = canvas.getContext('2d');
    if (context) {
      context.drawImage(element, 0, 0);
      setSnapshot({ url: canvas.toDataURL('image/jpeg', .9), width: canvas.width, height: canvas.height });
    }
  };
  const finish = (a: Point, b: Point) => {
    if (!longEnough(a, b)) { setError('Draw a longer reference line.'); return; }
    onChange({ start: a, end: b });
    setStart(null); setHover(null); setError('');
  };
  const resetDraft = () => { pressed.current = null; setStart(null); setHover(null); setError(''); };
  const line = start && hover ? { start, end: hover } : value;
  const width = snapshot?.width || frame?.packet.width || 1280;
  const height = snapshot?.height || frame?.packet.height || 720;
  const point = (event: React.PointerEvent<SVGSVGElement>) =>
    normalizedPoint(event.clientX, event.clientY, event.currentTarget.getBoundingClientRect());

  return <div className="space-y-2">
    <p className="help-text" id="reference-line-help">Drag a line, or click its two ends, over a measured {distance || 1} m section of ground. The preview freezes when you start drawing.</p>
    {frame ? <div className="relative overflow-hidden rounded-lg bg-slate-900" style={{ aspectRatio: `${width}/${height}` }}>
      <img ref={image} src={snapshot?.url || frame.url} alt="Video frame for speed calibration" draggable={false} className="absolute inset-0 h-full w-full select-none object-fill" />
      <svg viewBox={`0 0 ${width} ${height}`} className="absolute inset-0 h-full w-full touch-none cursor-crosshair"
        role="img" aria-label="Draw reference line on video" aria-describedby="reference-line-help" tabIndex={0}
        onPointerDown={event => {
          if (event.button !== 0) return;
          event.preventDefault(); event.currentTarget.focus(); freeze();
          const next = point(event);
          if (start) { finish(start, next); pressed.current = null; return; }
          pressed.current = next; setStart(next); setHover(next); setError('');
          event.currentTarget.setPointerCapture?.(event.pointerId);
        }}
        onPointerMove={event => { if (start) setHover(point(event)); }}
        onPointerUp={event => {
          const a = pressed.current;
          pressed.current = null;
          if (event.currentTarget.hasPointerCapture?.(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
          if (a && longEnough(a, point(event))) finish(a, point(event));
        }}
        onPointerCancel={resetDraft}
        onKeyDown={event => {
          if (event.key === 'Escape' && start) { event.preventDefault(); event.stopPropagation(); resetDraft(); }
        }}>
        {line && <g>
          <line x1={line.start.x * width} y1={line.start.y * height} x2={line.end.x * width} y2={line.end.y * height}
            stroke="#22d3ee" strokeWidth={3} vectorEffect="non-scaling-stroke" />
          {[line.start, line.end].map((p, index) => <circle key={index} cx={p.x * width} cy={p.y * height} r={height * .012} fill="#22d3ee" stroke="white" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />)}
          <text x={(line.start.x + line.end.x) * width / 2} y={Math.max(height * .05, (line.start.y + line.end.y) * height / 2 - height * .025)}
            textAnchor="middle" fill="white" stroke="#0f172a" strokeWidth={3} paintOrder="stroke" fontSize={height * .045} fontWeight="bold">{distance || 1} m</text>
        </g>}
      </svg>
    </div> : <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-800">Start this source in Live Monitoring to draw its reference line.</p>}
    <div className="flex items-center justify-between gap-2">
      <span className="text-xs text-gray-600" role="status">{start ? 'Choose the second end of the line' : value ? `Reference line set · ${distance || 1} m` : 'No reference line drawn'}</span>
      <button type="button" className="btn-secondary" disabled={!value && !start} onClick={() => { resetDraft(); onChange(null); setSnapshot(null); }}>Redraw line</button>
    </div>
    {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
  </div>;
}
