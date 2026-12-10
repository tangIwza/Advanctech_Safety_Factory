import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Alert } from '../types';
import AlertFeed from './AlertFeed';

afterEach(cleanup);

const event = {
  id: 'event-1',
  zone_id: 'zone-1',
  zone_name: 'Truck lane',
  source_id: 'video-1',
  source_name: 'Factory clip',
  track_id: -12,
  person_bbox: [0.2, 0.2, 0.3, 0.3],
  created_at: '2026-11-26T01:00:00Z',
  acknowledged_at: null,
  resolved_at: null,
  snapshot_url: null,
  missing_class_ids: [],
  missing_classes: [],
};

function renderAlert(alert: Alert) {
  render(<AlertFeed alerts={[alert]} onAcknowledge={vi.fn()} onSnapshot={vi.fn()} />);
}

describe('vehicle alerts', () => {
  it('shows an overspeed estimate and the applicable limit for the tracked truck', () => {
    renderAlert({ ...event, kind: 'vehicle_overspeed', vehicle_class: 'truck', speed_kmh: 19.24, max_speed_kmh: 15 });

    expect(screen.getByText('Vehicle exceeded speed limit')).toBeInTheDocument();
    expect(screen.getByText(/Truck #12/)).toBeInTheDocument();
    expect(screen.getByText('Estimated 19.2 km/h · Limit 15 km/h')).toBeInTheDocument();
  });

  it('continues to display an older vehicle exit without a speed estimate', () => {
    renderAlert({ ...event, kind: 'vehicle_exit', vehicle_class: 'forklift' });

    expect(screen.getByText('Vehicle left pathway')).toBeInTheDocument();
    expect(screen.getByText(/Forklift #12/)).toBeInTheDocument();
    expect(screen.queryByText(/km\/h/)).not.toBeInTheDocument();
  });
});

it('shows a separate alert when a person is near smoke', () => {
  renderAlert({ ...event, kind: 'person_near_smoke', track_id: 3 });
  expect(screen.getByText('Person near smoke')).toBeInTheDocument();
  expect(screen.getByText(/Person #3/)).toBeInTheDocument();
});

it('shows who is missing a reflective vest', () => {
  renderAlert({ ...event, kind: 'missing_ppe', track_id: 2, missing_class_ids: [9], missing_classes: ['safety-vest'] });
  expect(screen.getByText('ไม่ใส่เสื้อกั๊กสะท้อนแสง')).toBeInTheDocument();
  expect(screen.getByText(/Person #2/)).toBeInTheDocument();
});
