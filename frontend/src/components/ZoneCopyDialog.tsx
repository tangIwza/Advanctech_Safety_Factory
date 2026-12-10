import { useState } from 'react';
import { Copy, Loader2 } from 'lucide-react';
import { api } from '../api';
import type { VideoSource, Zone, ZoneInput } from '../types';
import { Modal } from './ui';

type Props = { zone: Zone; videos: VideoSource[]; onClose: () => void; onCopied: (video: VideoSource) => void };

export default function ZoneCopyDialog({ zone, videos, onClose, onCopied }: Props) {
  const choices = videos.filter(video => video.id !== zone.source_id);
  const [target, setTarget] = useState('');
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const copy = async () => {
    const destination = choices.find(video => video.id === target);
    if (!destination || busy) return;
    const value: ZoneInput = {
      source_id: destination.id, name: zone.name, kind: zone.kind, color: zone.color,
      shape: zone.shape, rect: zone.rect, points: zone.points,
      required_class_ids: zone.required_class_ids, anchor: zone.anchor,
      enabled, speed_calibration: zone.speed_calibration, max_speed_kmh: zone.max_speed_kmh,
    };
    setBusy(true); setError('');
    try {
      await api<Zone>('/api/zones', { method: 'POST', body: value });
      onCopied(destination);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to copy zone');
    } finally { setBusy(false); }
  };

  return <Modal title="Copy detection zone to video" onClose={() => { if (!busy) onClose(); }}>
    <div className="space-y-4">
      <p className="text-sm text-gray-700">Copy <strong>{zone.name}</strong> to another video. The shape and rules are copied as a separate zone.</p>
      <div><label htmlFor="copy-zone-video" className="field-label">Destination video</label><select id="copy-zone-video" className="field" value={target} disabled={busy || !choices.length} onChange={event => setTarget(event.target.value)}><option value="" disabled>{choices.length ? 'Select a video' : 'No other videos available'}</option>{choices.map(video => <option key={video.id} value={video.id}>{video.name}</option>)}</select></div>
      <p className="text-xs leading-relaxed text-amber-700">Check the zone position on the destination video before enabling it. Different camera views can change where the zone falls.{zone.speed_calibration && ' Verify the pathway dimensions and speed calibration for the destination view.'}</p>
      <label className="flex items-center gap-2 text-xs text-gray-700"><input type="checkbox" className="accent-blue-900" checked={enabled} disabled={busy} onChange={event => setEnabled(event.target.checked)} />Enable the copied zone immediately</label>
      <p className="text-[11px] text-gray-500">Otherwise, open the destination video, review the copied zone and switch it on.</p>
      {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
      <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" disabled={busy} onClick={onClose}>Cancel</button><button type="button" className="btn-primary" disabled={busy || !target} onClick={() => void copy()}>{busy ? <Loader2 size={14} className="animate-spin" /> : <Copy size={14} />}Save copy</button></div>
    </div>
  </Modal>;
}
