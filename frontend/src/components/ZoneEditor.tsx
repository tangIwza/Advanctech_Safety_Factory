import { useState } from 'react';
import { Save } from 'lucide-react';
import type { ClassInfo, DisplayFrame, Point, Rect, ReferenceLineCalibration, SpeedCalibration, Zone, ZoneInput, ZoneKind, ZoneShape } from '../types';
import { isConvexQuadrilateral, polygonBounds, polygonError } from '../geometry';
import { newZoneKinds, zoneKinds } from '../zoneKinds';
import { Modal } from './ui';
import ReferenceLinePicker from './ReferenceLinePicker';

type Props = { sourceId: string; zone?: Zone; rect: Rect; shape?: ZoneShape; points?: Point[] | null; frame?: DisplayFrame | null; classes: ClassInfo[]; onSave: (value: ZoneInput, expectedVersion?: number) => Promise<void>; onClose: () => void };

export default function ZoneEditor({ sourceId, zone, rect, shape=zone?.shape || 'rectangle', points=zone?.points || null, frame=null, classes, onSave, onClose }: Props) {
  const initialCalibration = zone?.speed_calibration;
  const groundCalibration = initialCalibration && !('method' in initialCalibration) ? initialCalibration : null;
  const referenceCalibration = initialCalibration && 'method' in initialCalibration ? initialCalibration : null;
  const [name, setName] = useState(zone?.name || 'New safety zone');
  const [kind, setKind] = useState<ZoneKind>(zone?.kind || 'ppe');
  const [color, setColor] = useState<string | null>(zone?.color ?? null);
  const [anchor, setAnchor] = useState<'feet' | 'centroid'>(zone?.anchor || 'feet');
  const [required, setRequired] = useState(zone?.required_class_ids || classes.filter(item => item.name === 'helmet' || item.name === 'safety-vest').map(item => item.id));
  const [coordinates, setCoordinates] = useState(rect);
  const [vertices, setVertices] = useState(points || []);
  const [enabled, setEnabled] = useState(zone?.enabled ?? true);
  const [calibrationEnabled, setCalibrationEnabled] = useState(!zone || !!zone.speed_calibration);
  const [calibrationMethod, setCalibrationMethod] = useState<'reference_line' | 'ground'>(groundCalibration ? 'ground' : 'reference_line');
  const [referenceLine, setReferenceLine] = useState<Pick<ReferenceLineCalibration, 'start' | 'end'> | null>(referenceCalibration ? { start: referenceCalibration.start, end: referenceCalibration.end } : null);
  const [referenceDistance, setReferenceDistance] = useState(referenceCalibration?.distance_m.toString() ?? '1');
  const [widthMetres, setWidthMetres] = useState(groundCalibration?.width_m.toString());
  const [lengthMetres, setLengthMetres] = useState(groundCalibration?.length_m.toString());
  const [maximumSpeed, setMaximumSpeed] = useState(zone?.max_speed_kmh?.toString() ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const wearable = classes.filter(item => item.kind === 'ppe');
  const availableKinds = zone?.kind === 'vehicle_pathway' ? [...newZoneKinds, zone.kind] : newZoneKinds;
  const vehicle = zoneKinds[kind].vehicle;
  const usesPolygonCorners = shape === 'polygon' && isConvexQuadrilateral(vertices);
  const [defaultWidth, defaultLength] = kind === 'forklift_pathway' ? ['3', '10'] : ['3.5', '20'];
  const widthInput = widthMetres ?? defaultWidth;
  const lengthInput = lengthMetres ?? defaultLength;

  return <Modal title={zone ? `Edit zone · ${zone.name}` : 'Create detection zone'} onClose={() => { if (!busy) onClose(); }}>
    <form className="space-y-5" onSubmit={async event => {
      event.preventDefault(); setError('');
      if (kind === 'ppe' && !required.length) { setError('Select at least one required PPE item.'); return; }
      if (shape === 'polygon') {
        const failure=polygonError(vertices);
        if (failure) { setError(failure); return; }
      } else if (coordinates.x2 - coordinates.x1 < 0.005 || coordinates.y2 - coordinates.y1 < 0.005) { setError('Rectangle must have positive width and height.'); return; }
      const usesCalibration = !!vehicle && calibrationEnabled;
      const width = Number(widthInput), length = Number(lengthInput), limit = Number(maximumSpeed);
      const distance = Number(referenceDistance);
      if (usesCalibration && calibrationMethod === 'reference_line' && (!referenceLine || Math.hypot(referenceLine.end.x - referenceLine.start.x, referenceLine.end.y - referenceLine.start.y) < .005)) {
        setError('Draw a reference line on the video before saving speed calibration.'); return;
      }
      if (usesCalibration && calibrationMethod === 'reference_line' && (!Number.isFinite(distance) || distance < .1 || distance > 1000)) {
        setError('Enter a reference distance between 0.1 and 1,000 metres.'); return;
      }
      if (usesCalibration && calibrationMethod === 'ground' && (!Number.isFinite(width) || !Number.isFinite(length) || width < 0.1 || width > 1000 || length < 0.1 || length > 1000)) {
        setError('Enter a ground width and length between 0.1 and 1,000 metres.');
        return;
      }
      if (usesCalibration && maximumSpeed && (!Number.isFinite(limit) || limit <= 0 || limit > 200)) {
        setError('Enter a maximum speed above 0 and up to 200 km/h.');
        return;
      }
      const calibration: SpeedCalibration | null = !usesCalibration ? null : calibrationMethod === 'reference_line' && referenceLine
        ? { method: 'reference_line', ...referenceLine, distance_m: distance }
        : { width_m: width, length_m: length };
      const speedSettings = vehicle || zone?.speed_calibration || zone?.max_speed_kmh != null
        ? {
            speed_calibration: calibration,
            max_speed_kmh: usesCalibration && maximumSpeed ? limit : null,
          }
        : {};
      setBusy(true);
      try {
        await onSave({
          source_id: sourceId, name: name.trim(), kind, color, shape,
          points: shape === 'polygon' ? vertices : null,
          rect: shape === 'polygon' ? polygonBounds(vertices) : coordinates,
          required_class_ids: kind === 'ppe' ? required : [],
          anchor: kind === 'worker_walkway' ? 'feet' : anchor, enabled, ...speedSettings,
        }, zone?.version);
      }
      catch (failure) { setError(failure instanceof Error ? failure.message : 'Unable to save zone'); }
      finally { setBusy(false); }
    }}>
      <div><label className="field-label" htmlFor="zone-name">Zone name</label><input id="zone-name" required maxLength={80} className="field" value={name} onChange={e => setName(e.target.value)} autoFocus /></div>
      <fieldset>
        <legend className="field-label">Zone rules</legend>
        <div className="grid grid-cols-2 gap-3">
          {availableKinds.map(option => {
            const { label, icon: Icon, iconClass, selectedClass, ruleLabel, subtitle } = zoneKinds[option];
            return <button key={option} type="button" aria-pressed={kind === option}
              className={`rounded-xl border p-3 text-left transition-colors ${kind === option ? selectedClass : 'border-gray-200 hover:bg-gray-50'}`}
              onClick={() => setKind(option)}>
              <Icon size={20} className={`${iconClass} mb-2`} />
              <strong className="text-xs text-gray-800 block">{label}</strong>
              <span className="text-[10px] text-gray-500">{subtitle || ruleLabel}</span>
            </button>;
          })}
        </div>
      </fieldset>
      <div><label className="field-label" htmlFor="zone-color">Zone color</label><div className="flex items-center gap-3"><input id="zone-color" type="color" className="h-10 w-14 cursor-pointer rounded border border-gray-200 p-1" value={color ?? zoneKinds[kind].color} onChange={event => setColor(event.target.value)} /><span className="text-xs font-mono text-gray-600">{(color ?? zoneKinds[kind].color).toUpperCase()}</span><button type="button" className="btn-secondary" disabled={color === null} onClick={() => setColor(null)}>Use default</button></div><p className="help-text mt-1">Choose any color. Active alerts are highlighted in red.</p></div>
      {kind === 'ppe' ? <fieldset><legend className="field-label">Required PPE on each person</legend><div className="grid grid-cols-2 gap-2">{wearable.map(item => <label key={item.id} className={`flex items-center gap-2 rounded-lg border p-2.5 cursor-pointer text-xs ${required.includes(item.id) ? 'bg-blue-50 border-blue-200 text-blue-900' : 'border-gray-200 text-gray-600'}`}><input type="checkbox" className="accent-blue-900" checked={required.includes(item.id)} onChange={e => setRequired(previous => e.target.checked ? [...previous, item.id] : previous.filter(id => id !== item.id))} /><span>{item.name}</span></label>)}</div><p className="text-[11px] text-gray-500 mt-2 leading-relaxed">PPE is matched to each person's body. Body-part classes such as foot are not equipment.</p><p className="text-[11px] text-amber-700 mt-2 leading-relaxed">ADAM orange light and Alarm 1 activate after missing PPE is detected continuously for 8 seconds. Visual alerts appear immediately; the alarm can be muted in Input source.</p></fieldset> : kind === 'restricted' ? <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800 leading-relaxed">Any person whose selected anchor point enters this zone triggers an intrusion alert, regardless of PPE.</div> : null}
      {vehicle && <fieldset className="space-y-3">
        <legend className="field-label">Vehicle speed</legend>
        <div>
          <label className="field-label" htmlFor="maximum-speed">Maximum speed (km/h)</label>
          <input id="maximum-speed" className="field" type="number" inputMode="decimal" step="any"
            value={maximumSpeed} placeholder="Optional"
            aria-describedby="speed-limit-help"
            onChange={event => {
              const value = event.target.value;
              setMaximumSpeed(value);
              if (value) setCalibrationEnabled(true);
            }} />
          <p className="help-text mt-1" id="speed-limit-help">Alert when estimated speed exceeds this limit inside the pathway.</p>
        </div>
        <details open className="rounded-lg border border-gray-200 px-3 py-2">
          <summary className="cursor-pointer text-xs font-semibold text-gray-800">
            Speed calibration{calibrationEnabled && (calibrationMethod === 'reference_line' ? ` · Reference line · ${referenceDistance || 1} m` : ` · ${widthInput} m × ${lengthInput} m`)}
          </summary>
          <div className="space-y-2 pt-3">
            <label className="flex items-center gap-2 text-xs text-gray-700">
              <input type="checkbox" className="accent-blue-900" checked={calibrationEnabled}
                onChange={event => {
                  setCalibrationEnabled(event.target.checked);
                  if (!event.target.checked) setMaximumSpeed('');
                }} />
              Estimate speed in km/h
            </label>
            {calibrationEnabled && <>
              <div><label className="field-label" htmlFor="calibration-method">Calibration method</label>
                <select id="calibration-method" className="field" value={calibrationMethod} onChange={event => setCalibrationMethod(event.target.value as 'reference_line' | 'ground')}>
                  <option value="reference_line">Draw a reference line (default 1 m)</option>
                  <option value="ground">Ground rectangle / perspective calibration</option>
                </select>
              </div>
              {calibrationMethod === 'reference_line' ? <>
                <label className="field-label" htmlFor="reference-distance">Reference distance (m)</label>
                <input id="reference-distance" className="field" type="number" inputMode="decimal" min={.1} max={1000} step="any"
                  value={referenceDistance} onChange={event => setReferenceDistance(event.target.value)} />
                <ReferenceLinePicker frame={frame} value={referenceLine} distance={Number(referenceDistance) || 1} onChange={setReferenceLine} />
                <p className="help-text">Use a measured ground segment near the vehicle path. A single line gives a local approximate scale; perspective can change the scale farther from the line.</p>
              </> : <>
              <div className="grid grid-cols-2 gap-2">
                <label className="field-label">Ground width (m)
                  <input className="field mt-1" type="number" inputMode="decimal" step="any"
                    value={widthInput} onChange={event => setWidthMetres(event.target.value)} />
                </label>
                <label className="field-label">Ground length (m)
                  <input className="field mt-1" type="number" inputMode="decimal" step="any"
                    value={lengthInput} onChange={event => setLengthMetres(event.target.value)} />
                </label>
              </div>
              <p className="help-text">
                {usesPolygonCorners
                  ? 'Draw around a rectangular patch of ground. The edge from point 1 to 2 is the width, and the edge from point 2 to 3 is the length.'
                  : shape === 'polygon'
                    ? 'This estimate uses a uniform scale from the bounding rectangle around this polygon. For perspective correction, redraw with four convex corners.'
                    : 'The top edge is the width and the side edge is the length. For perspective correction, use a four-corner polygon.'}
                {' '}Replace the suggested estimates with measured distances for better accuracy.
              </p>
              </>}
            </>}
          </div>
        </details>
      </fieldset>}
      {kind === 'worker_walkway' && <p className="help-text">วาดตามขอบทางเดินบนพื้น ระบบใช้จุดกึ่งกลางด้านล่างของกรอบคนแทนตำแหน่งเท้า และแจ้งเตือนเมื่อจุดนี้อยู่นอกทางเดินทุกเส้นที่เปิดใช้ในกล้องนี้</p>}
      {kind !== 'fire_smoke' && kind !== 'worker_walkway' && <div><label className="field-label" htmlFor="zone-anchor">{vehicle ? `Person and ${vehicle.singular} location inside the zone` : 'Person location inside the zone'}</label><select id="zone-anchor" className="field" value={anchor} onChange={e => setAnchor(e.target.value as 'feet' | 'centroid')}><option value="feet">Bottom-center{vehicle ? '' : ' / feet point'} (recommended)</option><option value="centroid">Bounding-box centroid</option></select></div>}
      {kind === 'fire_smoke' && <p className="help-text">The center of a fire or smoke box must be inside this zone. Smoke requires three consecutive processed detections. Fire requires three, or two at 50% confidence or higher.</p>}
      {shape==='polygon' ? <fieldset><legend className="field-label">Polygon · normalized points (0–1)</legend><p className="help-text mb-3">{vertices.length} points · The last point connects to the first. Edit coordinates here or use Redraw zone to place a new outline.</p><div className="space-y-2 max-h-48 overflow-y-auto modern-scrollbar pr-1">{vertices.map((vertex,index)=><div key={index} className="grid grid-cols-[28px_1fr_1fr] items-center gap-2"><span className="text-[10px] text-gray-400 font-semibold">#{index+1}</span>{(['x','y'] as const).map(axis=><label key={axis} className="text-[10px] text-gray-500 uppercase">{axis}<input type="number" aria-label={'Point '+(index+1)+' '+axis} className="field mt-1 !px-2" min={0} max={1} step="any" required value={Number(vertex[axis].toFixed(4))} onChange={event=>setVertices(previous=>previous.map((point,i)=>i===index ? {...point,[axis]:Number(event.target.value)} : point))} /></label>)}</div>)}</div></fieldset> : <fieldset><legend className="field-label">Normalized rectangle coordinates (0–1)</legend><div className="grid grid-cols-4 gap-2">{(['x1','y1','x2','y2'] as const).map(key => <label key={key} className="text-[11px] text-gray-500 uppercase">{key}<input type="number" aria-label={key} className="field mt-1 !px-2" min={0} max={1} step="any" required value={Number(coordinates[key].toFixed(4))} onChange={e => setCoordinates({ ...coordinates, [key]: Number(e.target.value) })} /></label>)}</div></fieldset>}
      <label className="flex items-center gap-2 text-xs text-gray-700"><input type="checkbox" className="accent-blue-900" checked={enabled} onChange={e => setEnabled(e.target.checked)} />Enable this zone immediately</label>
      {error && <p role="alert" className="rounded-lg bg-red-50 text-red-700 border border-red-200 px-3 py-2 text-xs">{error}</p>}
      <div className="flex justify-end gap-2 pt-4 border-t border-gray-100"><button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>Cancel</button><button type="submit" className="btn-primary" disabled={busy || !name.trim()}><Save size={14} />{busy ? 'Saving…' : 'Save zone'}</button></div>
    </form>
  </Modal>;
}
