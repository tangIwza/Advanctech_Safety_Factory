import { useEffect, useRef, useState } from 'react';
import { Camera, Laptop, FileVideo, Upload, Play, Pause, Square, Loader2, RefreshCw, Trash2, Volume2, VolumeX } from 'lucide-react';
import { api } from '../api';
import type { MonitorSettings, Packet, VideoSource } from '../types';
import { formatTime } from '../geometry';
import { Badge, Card, Modal } from './ui';

type Start = { kind: 'camera'; address: string } | { kind: 'video'; video_ids: string[]; loop: boolean };
type Props = { videos: VideoSource[]; packet: Packet | null; settings: MonitorSettings | null; ready: boolean; onVideos: () => Promise<void>; onError: (message: string) => void };

export default function SourcePanel({ videos, packet, settings, ready, onVideos, onError }: Props) {
  const [mode, setMode] = useState<'video' | 'camera'>('video');
  const [selection, setSelectedVideos] = useState<string[]>([]);
  const available = new Set(videos.map(item => item.id));
  const selectedVideos = selection.filter(id => available.has(id));
  const [deleteTarget, setDeleteTarget] = useState<VideoSource | null>(null);
  const [address, setAddress] = useState('');
  const [loop, setLoop] = useState(false);
  const [busy, setBusy] = useState('');
  const [alarmMuted, setAlarmMuted] = useState<boolean | null>(null);
  const [alarmBusy, setAlarmBusy] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const playlistSeen = useRef('');
  useEffect(() => {
    let disposed = false;
    const update = () => { if (!alarmBusy) void api<{ muted: boolean }>('/api/adam/alarm').then(value => { if (!disposed) setAlarmMuted(value.muted); }).catch(() => { if (!disposed) setAlarmMuted(null); }); };
    update();
    const timer = window.setInterval(update, 5000);
    return () => { disposed = true; window.clearInterval(timer); };
  }, [alarmBusy]);
  useEffect(() => {
    if (packet?.source) setMode(packet.source.kind);
  }, [packet?.source?.id]);
  const playlistKey = packet?.playlist ? JSON.stringify([packet.playlist.video_ids, packet.playlist.loop]) : '';
  useEffect(() => {
    if (!playlistKey || playlistSeen.current === playlistKey || !packet?.playlist) return;
    playlistSeen.current = playlistKey;
    setSelectedVideos(packet.playlist.video_ids);
    setLoop(packet.playlist.loop);
  }, [playlistKey, packet?.playlist]);
  const active = ['running','paused','opening'].includes(packet?.state || '');
  const inUse = (id: string) => active && (packet?.source?.id === id || !!packet?.playlist?.video_ids.includes(id));
  const deleteVideo = async (video: VideoSource) => {
    setBusy('delete');
    try {
      await api(`/api/videos/${encodeURIComponent(video.id)}`, { method: 'DELETE' });
      setDeleteTarget(null);
      setSelectedVideos(previous => previous.filter(id => id !== video.id));
      await onVideos();
    } catch (error) { onError(error instanceof Error ? error.message : 'Unable to delete video'); }
    finally { setBusy(''); }
  };
  const action = async (path: string, body?: unknown, operation = path) => {
    setBusy(operation);
    try { await api(path, { method: 'POST', body }); }
    catch (error) { onError(error instanceof Error ? error.message : 'Source operation failed'); }
    finally { setBusy(''); }
  };
  const start = (value: Start) => action('/api/stream/start', value);
  const toggleAlarm = async () => {
    if (alarmMuted === null) return;
    setAlarmBusy(true);
    try { setAlarmMuted((await api<{ muted: boolean }>('/api/adam/alarm', { method: 'PUT', body: { muted: !alarmMuted } })).muted); }
    catch (error) { onError(error instanceof Error ? error.message : 'Unable to control ADAM alarm'); }
    finally { setAlarmBusy(false); }
  };
  const upload = async (file: File) => {
    if (file.size > (settings?.max_upload_mb || 500) * 1024 * 1024) { onError(`Video exceeds ${settings?.max_upload_mb || 500} MB limit`); return; }
    setBusy('upload');
    try {
      const body = new FormData(); body.append('file', file);
      const result = await api<VideoSource>('/api/videos', { method: 'POST', body });
      await onVideos(); setSelectedVideos([result.id]);
      await api('/api/stream/start', { method: 'POST', body: { kind: 'video', video_id: result.id, loop } });
    } catch (error) { onError(error instanceof Error ? error.message : 'Unable to upload video'); }
    finally { setBusy(''); }
  };
  return <Card>
    <div className="section-header"><div className="flex items-center gap-2"><FileVideo size={16} className="text-blue-900" /><h2 className="text-sm font-bold text-gray-800">Input source</h2></div><Badge tone={packet?.state === 'running' ? 'green' : packet?.state === 'error' ? 'red' : 'slate'}>{packet?.state || 'idle'}</Badge></div>
    <div className="p-4 space-y-4">
      <div className="flex bg-slate-100 rounded-lg p-1 text-xs font-semibold"><button className={`flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-md ${mode === 'video' ? 'bg-white text-blue-900 shadow-sm' : 'text-gray-500'}`} onClick={() => setMode('video')}><FileVideo size={14} />Video file</button><button className={`flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-md ${mode === 'camera' ? 'bg-white text-blue-900 shadow-sm' : 'text-gray-500'}`} onClick={() => setMode('camera')}><Camera size={14} />Live camera</button></div>
      {mode === 'video' ? <div className="space-y-3"><div><div className="flex items-center justify-between gap-2"><span className="field-label">Video playlist</span><button className="icon-button border border-gray-200 shrink-0" title="Refresh videos" aria-label="Refresh videos" onClick={() => void onVideos().catch(e => onError(e.message))}><RefreshCw size={14} /></button></div><p className="help-text mb-2">Select videos in the order you want them to play.</p><div className="max-h-48 overflow-y-auto rounded-lg border border-gray-200 divide-y divide-gray-100">{videos.map(item => {
        const order = selectedVideos.indexOf(item.id);
        const locked = inUse(item.id);
        return <div key={item.id} className="flex items-center gap-1 px-2 text-xs text-gray-700">
          <label className="flex flex-1 min-w-0 items-center gap-2 px-1 py-2">
            <input type="checkbox" className="accent-blue-900" checked={order >= 0}
              onChange={event => {
                const checked = event.currentTarget.checked;
                setSelectedVideos(previous => checked ? [...previous, item.id] : previous.filter(id => id !== item.id));
              }} />
            <span className="flex-1 min-w-0 break-words">{item.sample ? 'Sample · ' : ''}{item.name}</span>
            {order >= 0 && <span className="text-blue-900 font-semibold">{order + 1}</span>}
          </label>
          {!item.sample && <button type="button" className="icon-button shrink-0 hover:!text-red-600"
            title={locked ? 'Stop monitoring to delete this clip' : 'Delete video'}
            aria-label={`Delete ${item.name}`} disabled={locked || !!busy}
            onClick={() => setDeleteTarget(item)}><Trash2 size={14} /></button>}
        </div>;
      })}{!videos.length && <p className="p-3 text-xs text-gray-500">No videos available.</p>}</div><p className="help-text mt-1">{selectedVideos.length} selected{packet?.playlist && packet.source?.kind === 'video' && active ? ` · Playing ${packet.playlist.index + 1} of ${packet.playlist.video_ids.length}` : ''}</p></div><button className="btn-secondary w-full !py-2.5 border-dashed" disabled={!ready || !!busy} onClick={() => fileInput.current?.click()}>{busy === 'upload' ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}{busy === 'upload' ? 'Uploading and validating…' : 'Upload & play video'}</button><input ref={fileInput} type="file" accept=".mp4,.avi,.mov" className="hidden" onChange={e => { const file = e.target.files?.[0]; if (file) void upload(file); e.target.value = ''; }} /><div className="flex items-center justify-between gap-2 text-[11px] text-gray-500"><span>MP4, AVI, MOV · up to {settings?.max_upload_mb || 500} MB</span><label className="flex items-center gap-1.5"><input className="accent-blue-900" type="checkbox" checked={loop} onChange={e => setLoop(e.target.checked)} />Loop playlist</label></div></div> :
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-2">
            <button className="btn-primary" disabled={!ready || !!busy}
              onClick={() => void action('/api/stream/start', { kind: 'camera', address: '0' }, 'webcam')}>
              {busy === 'webcam' ? <Loader2 size={15} className="animate-spin" /> : <Laptop size={15} />}
              Laptop webcam
            </button>
            <button className="btn-primary" disabled={!ready || !!busy}
              onClick={() => void action('/api/stream/ip-camera')}>
              {busy === '/api/stream/ip-camera' ? <Loader2 size={15} className="animate-spin" /> : <Camera size={15} />}
              IP camera
            </button>
          </div>
          <details className="text-xs text-gray-600">
            <summary className="cursor-pointer">Other camera</summary>
            <label className="field-label mt-3" htmlFor="camera-address">Camera index or stream URL</label>
            <div className="flex gap-2"><input id="camera-address" className="field min-w-0" spellCheck={false}
              autoComplete="off" placeholder="Index or RTSP / HTTP(S) URL" value={address} onChange={e => setAddress(e.target.value)} />
              <button className="btn-secondary" disabled={!ready || !!busy || !address.trim()}
                onClick={() => void start({ kind: 'camera', address: address.trim() })}>Connect</button></div>
          </details>
        </div>}
      <div className="flex gap-2">{mode === 'video' && <button className="btn-primary flex-1" disabled={!ready || !!busy || !selectedVideos.length}
        onClick={() => void start({ kind: 'video', video_ids: selectedVideos, loop })}>{busy === '/api/stream/start' ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}{active ? 'Switch / restart' : 'Start monitoring'}</button>}{active && <><button className="btn-secondary !px-2.5" title={packet?.state === 'paused' ? 'Resume' : 'Pause'} aria-label={packet?.state === 'paused' ? 'Resume monitoring' : 'Pause monitoring'} disabled={!!busy || packet?.state === 'opening'} onClick={() => void action(packet?.state === 'paused' ? '/api/stream/resume' : '/api/stream/pause')}>{packet?.state === 'paused' ? <Play size={14} /> : <Pause size={14} />}</button><button className="btn-secondary !px-2.5 text-red-600" title="Stop" aria-label="Stop monitoring" disabled={!!busy} onClick={() => void action('/api/stream/stop')}><Square size={14} /></button></>}</div>
      {mode === 'video' && active && <p className="help-text">Playlist changes apply after Switch / restart.</p>}
      <div className="flex items-center justify-between gap-3"><span className="text-xs text-gray-600">ADAM alarm · DO1 / DO2</span><button type="button" className={alarmMuted ? 'btn-secondary' : 'btn-primary'} aria-pressed={alarmMuted ?? false} disabled={alarmMuted === null || alarmBusy} onClick={() => void toggleAlarm()}>{alarmBusy ? <Loader2 size={14} className="animate-spin" /> : alarmMuted ? <VolumeX size={14} /> : <Volume2 size={14} />}{alarmMuted === null ? 'Unavailable' : alarmMuted ? 'Alarm muted' : 'Mute alarm'}</button></div>
      {alarmMuted && <p className="text-[11px] leading-relaxed text-amber-700" role="status">ADAM audible alarms are muted; warning lights and visual alerts remain active.</p>}
      {!!packet?.duration_seconds && <div><div className="h-1.5 rounded-full bg-slate-100 overflow-hidden"><div className="h-full bg-blue-900 rounded-full transition-all" style={{ width: `${Math.min(100, packet.position_seconds / packet.duration_seconds * 100)}%` }} /></div><div className="mt-1 flex justify-between text-[10px] text-gray-400 tabular-nums"><span>{formatTime(packet.position_seconds)}</span><span>{formatTime(packet.duration_seconds)}</span></div></div>}
      {packet?.source?.kind === 'video' && packet.zones.some(zone => zone.enabled && zone.kind === 'fire_smoke') && <p className="text-[11px] leading-relaxed text-gray-500">Fire &amp; smoke video analysis checks up to {packet.source.clip_model_kind === 'firetrace' ? 30 : 5} frames per video second. Playback may slow down when processing takes longer.</p>}
    </div>
    {deleteTarget && <Modal title="Delete video" onClose={() => { if (!busy) setDeleteTarget(null); }}>
      <p className="text-sm text-gray-700">Delete <strong className="break-all">{deleteTarget.name}</strong> and its detection zones from this library?</p>
      <p className="help-text mt-2">Saved alerts and snapshots stay in Alert History.</p>
      <div className="mt-5 flex justify-end gap-2">
        <button className="btn-secondary" disabled={!!busy} onClick={() => setDeleteTarget(null)}>Cancel</button>
        <button className="btn-danger" disabled={!!busy || inUse(deleteTarget.id)} onClick={() => void deleteVideo(deleteTarget)}>
          {busy === 'delete' ? 'Deleting…' : 'Delete video'}
        </button>
      </div>
    </Modal>}
  </Card>;
}
