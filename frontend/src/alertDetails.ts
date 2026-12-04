import type { Alert } from './types';

const titles: Record<Alert['kind'], string> = {
  intrusion: 'Person entered zone',
  missing_ppe: 'Missing required PPE',
  vehicle_exit: 'Vehicle left pathway',
  vehicle_overspeed: 'Vehicle exceeded speed limit',
};

const speedNumber = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });

export function alertDetails(alert: Alert) {
  const isVehicle = alert.kind === 'vehicle_exit' || alert.kind === 'vehicle_overspeed';
  const subject = isVehicle ? (alert.vehicle_class || 'Vehicle') : 'Person';
  const entity = `${subject[0].toUpperCase()}${subject.slice(1)} #${Math.abs(alert.track_id)}`;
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
    title: titles[alert.kind],
    entity,
    speed: speeds.join(' · '),
  };
}
