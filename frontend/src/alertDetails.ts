import type { Alert } from './types';

const titles: Record<Alert['kind'], string> = {
  intrusion: 'Person entered zone',
  outside_walkway: 'Person outside worker walkway',
  missing_ppe: 'Missing required PPE',
  vehicle_exit: 'Vehicle left pathway',
  vehicle_overspeed: 'Vehicle exceeded speed limit',
  fire_detected: 'Fire detected',
  smoke_detected: 'Smoke detected',
  person_near_fire: 'Person near fire',
  person_near_smoke: 'Person near smoke',
};

const speedNumber = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });

export function alertDetails(alert: Alert) {
  const isVehicle = alert.kind === 'vehicle_exit' || alert.kind === 'vehicle_overspeed';
  const subject = alert.kind === 'fire_detected' ? 'Fire' : alert.kind === 'smoke_detected' ? 'Smoke' : isVehicle ? (alert.vehicle_class || 'Vehicle') : 'Person';
  const entity = alert.kind === 'fire_detected' || alert.kind === 'smoke_detected'
    ? `${subject}${typeof alert.confidence === 'number' ? ` · ${(alert.confidence * 100).toFixed(0)}%` : ''}`
    : `${subject[0].toUpperCase()}${subject.slice(1)} #${Math.abs(alert.track_id)}`;
  const speeds = [];
  if (alert.kind === 'vehicle_overspeed') {
    if (typeof alert.speed_kmh === 'number' && Number.isFinite(alert.speed_kmh)) {
      speeds.push(`Estimated ${speedNumber.format(alert.speed_kmh)} km/h`);
    }
    if (typeof alert.max_speed_kmh === 'number' && Number.isFinite(alert.max_speed_kmh)) {
      speeds.push(`Limit ${speedNumber.format(alert.max_speed_kmh)} km/h`);
    }
  }
  return {
    title: alert.kind === 'missing_ppe' && alert.missing_classes.length === 1 && alert.missing_classes[0] === 'safety-vest'
      ? 'ไม่ใส่เสื้อกั๊กสะท้อนแสง' : titles[alert.kind],
    entity,
    speed: speeds.join(' · '),
  };
}
