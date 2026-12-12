import { fireEvent, render, screen, waitFor, cleanup } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import ZoneEditor from './ZoneEditor';
import type { ClassInfo } from '../types';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });
const classes: ClassInfo[] = [
  { id: 0, name: 'person', kind: 'person', color: '#123' },
  { id: 3, name: 'foot', kind: 'body_part', color: '#123' },
  { id: 6, name: 'helmet', kind: 'ppe', color: '#123' },
  { id: 9, name: 'safety-vest', kind: 'ppe', color: '#123' }
];
const props = { sourceId: 'source', rect: { x1: .1234, y1: .2, x2: .9, y2: .9 }, classes, onClose: vi.fn() };

describe('dynamic zone PPE selection', () => {
  it('defaults to a one-metre reference and requires a drawn line before saving', async () => {
    const save = vi.fn();
    render(<ZoneEditor {...props} onSave={save} />);
    fireEvent.click(screen.getByRole('button', { name: /^Forklift pathway/ }));
    expect(screen.getByLabelText('Calibration method')).toHaveValue('reference_line');
    expect(screen.getByLabelText('Reference distance (m)')).toHaveValue(1);
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Draw a reference line');
    expect(save).not.toHaveBeenCalled();
  });
  it('saves a drawn reference line and its speed limit', async () => {
    vi.stubGlobal('PointerEvent', MouseEvent);
    const save = vi.fn().mockResolvedValue(undefined);
    const frame = { url: 'frame.jpg', packet: { width: 640, height: 360 } } as import('../types').DisplayFrame;
    render(<ZoneEditor {...props} frame={frame} onSave={save} />);
    fireEvent.click(screen.getByRole('button', { name: /^Forklift pathway/ }));
    fireEvent.change(screen.getByLabelText('Maximum speed (km/h)'), { target: { value: '5' } });
    const canvas = screen.getByRole('img', { name: 'Draw reference line on video' });
    vi.spyOn(canvas, 'getBoundingClientRect').mockReturnValue({ left: 0, top: 0, width: 200, height: 100 } as DOMRect);
    fireEvent.pointerDown(canvas, { button: 0, clientX: 20, clientY: 50 });
    fireEvent.pointerUp(canvas, { clientX: 100, clientY: 50 });
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0]).toMatchObject({
      kind: 'forklift_pathway', max_speed_kmh: 5,
      speed_calibration: { method: 'reference_line', distance_m: 1, start: { x: .1, y: .5 }, end: { x: .5, y: .5 } },
    });
  });
  it('preserves an existing reference calibration when editing another field', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const calibration = { method: 'reference_line' as const, distance_m: 1, start: { x: .1, y: .5 }, end: { x: .5, y: .5 } };
    const zone = { id: 'line', version: 2, updated_at: '', source_id: 'source', name: 'Forklift', kind: 'forklift_pathway' as const,
      rect: props.rect, required_class_ids: [], anchor: 'feet' as const, enabled: true, speed_calibration: calibration, max_speed_kmh: 5 };
    render(<ZoneEditor {...props} zone={zone} onSave={save} />);
    fireEvent.change(screen.getByLabelText('Zone name'), { target: { value: 'Updated lane' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0]).toMatchObject({ name: 'Updated lane', speed_calibration: calibration });
  });
  it('saves an independently chosen color and can return to the type default', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    render(<ZoneEditor {...props} onSave={save} />);
    const picker = screen.getByLabelText('Zone color');
    fireEvent.change(picker, { target: { value: '#12ab34' } });
    expect(screen.getByText('#12AB34')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0].color).toBe('#12ab34');
    fireEvent.click(screen.getByRole('button', { name: 'Use default' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
    expect(save.mock.calls[1][0].color).toBeNull();
  });
  it('offers only wearable PPE with the actual model IDs', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    render(<ZoneEditor {...props} onSave={save} />);
    expect(screen.getByRole('checkbox', { name: 'helmet' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'safety-vest' })).toBeChecked();
    expect(screen.queryByRole('checkbox', { name: 'foot' })).not.toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: 'person' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0].required_class_ids).toEqual([6, 9]);
    expect(save.mock.calls[0][0].rect.x1).toBe(.1234);
  });
  it('saves a worker walkway with the feet anchor and no PPE or speed rule', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    render(<ZoneEditor {...props} onSave={save} />);
    fireEvent.change(screen.getByLabelText('Person location inside the zone'), { target: { value: 'centroid' } });
    fireEvent.click(screen.getByRole('button', { name: /Worker walkway/ }));
    expect(screen.queryByRole('checkbox', { name: 'helmet' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Maximum speed (km/h)')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0]).toMatchObject({kind: 'worker_walkway', rect: props.rect, required_class_ids: [], anchor: 'feet'});
  });
  it('clears PPE requirements in restricted-zone submissions', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    render(<ZoneEditor {...props} onSave={save} />);
    fireEvent.click(screen.getByRole('button', { name: /Restricted \/ no entry/ }));
    expect(screen.queryByRole('checkbox', { name: 'helmet' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0].kind).toBe('restricted');
    expect(save.mock.calls[0][0].required_class_ids).toEqual([]);
  });
  it.each([
    ['Truck pathway', 'truck_pathway', 3.5, 20],
    ['Forklift pathway', 'forklift_pathway', 3, 10],
  ])('saves the %s with its speed limit and estimated dimensions', async (label, kind, width, length) => {
    const save = vi.fn().mockResolvedValue(undefined);
    render(<ZoneEditor {...props} onSave={save} />);
    expect(screen.queryByRole('button', { name: /^Vehicle pathway/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: new RegExp(`^${label}`) }));
    fireEvent.change(screen.getByLabelText('Calibration method'), { target: { value: 'ground' } });
    fireEvent.change(screen.getByRole('spinbutton', { name: 'Maximum speed (km/h)' }), { target: { value: '12.5' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0]).toMatchObject({
      kind, required_class_ids: [],
      max_speed_kmh: 12.5, speed_calibration: { width_m: width, length_m: length },
    });
  });
  it('allows a speed limit on a concave pathway via its bounding rectangle', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const points = [{ x: .1, y: .1 }, { x: .9, y: .1 }, { x: .3, y: .3 }, { x: .1, y: .9 }];
    render(<ZoneEditor {...props} shape="polygon" points={points} onSave={save} />);
    fireEvent.click(screen.getByRole('button', { name: /^Truck pathway/ }));
    fireEvent.change(screen.getByLabelText('Calibration method'), { target: { value: 'ground' } });
    fireEvent.change(screen.getByRole('spinbutton', { name: 'Maximum speed (km/h)' }), { target: { value: '10' } });
    fireEvent.click(screen.getByText(/Speed calibration/));
    expect(screen.getByText(/uniform scale from the bounding rectangle/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0]).toMatchObject({
      speed_calibration: { width_m: 3.5, length_m: 20 }, max_speed_kmh: 10, points,
    });
  });
  it('clears calibration and limit when changing away from a vehicle pathway', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const zone = {
      id: 'truck', version: 3, updated_at: '', source_id: 'source', name: 'Truck pathway',
      kind: 'truck_pathway' as const, rect: props.rect, required_class_ids: [], anchor: 'feet' as const,
      enabled: true, speed_calibration: { width_m: 4, length_m: 15 }, max_speed_kmh: 12,
    };
    render(<ZoneEditor {...props} zone={zone} onSave={save} />);
    expect(screen.getByRole('spinbutton', { name: 'Maximum speed (km/h)' })).toHaveValue(12);
    fireEvent.click(screen.getByRole('button', { name: /^Restricted/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0]).toMatchObject({ speed_calibration: null, max_speed_kmh: null });
  });
  it('preserves a speed limit and dimensions when redrawing a pathway', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const points = [{ x: .1, y: .1 }, { x: .9, y: .1 }, { x: .3, y: .3 }, { x: .1, y: .9 }];
    const zone = {
      id: 'truck', version: 3, updated_at: '', source_id: 'source', name: 'Truck pathway',
      kind: 'truck_pathway' as const, rect: props.rect, required_class_ids: [], anchor: 'feet' as const,
      enabled: true, speed_calibration: { width_m: 4, length_m: 15 }, max_speed_kmh: 12,
    };
    render(<ZoneEditor {...props} zone={zone} shape="polygon" points={points} onSave={save} />);
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0]).toMatchObject({
      speed_calibration: { width_m: 4, length_m: 15 }, max_speed_kmh: 12, points,
    });
  });
  it('keeps existing mixed pathways editable', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    const zone = {
      id: 'mixed', version: 2, updated_at: '', source_id: 'source', name: 'Shared pathway',
      kind: 'vehicle_pathway' as const, rect: props.rect, required_class_ids: [], anchor: 'feet' as const, enabled: true,
    };
    render(<ZoneEditor {...props} zone={zone} onSave={save} />);
    expect(screen.getByRole('button', { name: /^Vehicle pathway/ })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    await waitFor(() => expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0].kind).toBe('vehicle_pathway');
    expect(save.mock.calls[0][1]).toBe(2);
  });
  it('blocks empty PPE rules before sending them', async () => {
    const save = vi.fn();
    render(<ZoneEditor {...props} onSave={save} />);
    fireEvent.click(screen.getByRole('checkbox', { name: 'helmet' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'safety-vest' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save zone' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Select at least one');
    expect(save).not.toHaveBeenCalled();
  });
  it('preserves polygon points and recalculates bounds after editing a point', async () => {
    const save=vi.fn().mockResolvedValue(undefined);
    const points=[{x:.1,y:.1},{x:.9,y:.1},{x:.1,y:.9}];
    render(<ZoneEditor {...props} shape="polygon" points={points} onSave={save} />);
    expect(screen.queryByRole('spinbutton',{name:'x1'})).not.toBeInTheDocument();
    fireEvent.change(screen.getByRole('spinbutton',{name:'Point 2 x'}),{target:{value:'.8'}});
    fireEvent.click(screen.getByRole('button',{name:'Save zone'}));
    await waitFor(()=>expect(save).toHaveBeenCalledOnce());
    expect(save.mock.calls[0][0].shape).toBe('polygon');
    expect(save.mock.calls[0][0].points[1]).toEqual({x:.8,y:.1});
    expect(save.mock.calls[0][0].rect).toEqual({x1:.1,y1:.1,x2:.8,y2:.9});
  });
  it('blocks a self-intersecting polygon before sending rules', async () => {
    const save=vi.fn();
    const points=[{x:0,y:0},{x:1,y:1},{x:0,y:1},{x:1,y:0}];
    render(<ZoneEditor {...props} shape="polygon" points={points} onSave={save} />);
    fireEvent.click(screen.getByRole('button',{name:'Save zone'}));
    expect(await screen.findByRole('alert')).toHaveTextContent('cannot cross');
    expect(save).not.toHaveBeenCalled();
  });
});
