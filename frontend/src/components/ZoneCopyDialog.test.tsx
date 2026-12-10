import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api';
import type { VideoSource, Zone } from '../types';
import ZoneCopyDialog from './ZoneCopyDialog';

vi.mock('../api', () => ({ api: vi.fn() }));
afterEach(cleanup);
beforeEach(() => vi.resetAllMocks());

const videos: VideoSource[] = [
  { id: 'one', name: 'Original.mp4', size: 10, sample: false },
  { id: 'two', name: 'Destination.mp4', size: 10, sample: false },
];
const zone: Zone = {
  id: 'zone-1', version: 3, updated_at: '2026-01-01', source_id: 'one', name: 'Forklift lane',
  kind: 'forklift_pathway', color: '#12ab34', shape: 'polygon', rect: { x1: .1, y1: .1, x2: .8, y2: .8 },
  points: [{ x: .1, y: .1 }, { x: .8, y: .1 }, { x: .8, y: .8 }, { x: .1, y: .8 }],
  anchor: 'feet', required_class_ids: [], enabled: true,
  speed_calibration: { width_m: 3, length_m: 10 }, max_speed_kmh: 3,
};

describe('copying a saved zone', () => {
  it('saves its shape and rules for the selected video, disabled until reviewed', async () => {
    const onCopied = vi.fn();
    vi.mocked(api).mockResolvedValue({});
    render(<ZoneCopyDialog zone={zone} videos={videos} onClose={vi.fn()} onCopied={onCopied} />);
    expect(screen.queryByRole('option', { name: 'Original.mp4' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save copy' })).toBeDisabled();
    expect(screen.getByText(/Verify the pathway dimensions/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Destination video'), { target: { value: 'two' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save copy' }));
    await waitFor(() => expect(onCopied).toHaveBeenCalledWith(videos[1]));
    expect(api).toHaveBeenCalledWith('/api/zones', { method: 'POST', body: {
      source_id: 'two', name: zone.name, kind: zone.kind, color: '#12ab34', shape: zone.shape, rect: zone.rect,
      points: zone.points, required_class_ids: [], anchor: 'feet', enabled: false,
      speed_calibration: zone.speed_calibration, max_speed_kmh: 3,
    } });
  });

  it('keeps the dialog open and reports a failed save', async () => {
    const onCopied = vi.fn();
    vi.mocked(api).mockRejectedValue(new Error('Destination is full'));
    render(<ZoneCopyDialog zone={zone} videos={videos} onClose={vi.fn()} onCopied={onCopied} />);
    fireEvent.change(screen.getByLabelText('Destination video'), { target: { value: 'two' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save copy' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Destination is full');
    expect(onCopied).not.toHaveBeenCalled();
  });
});
