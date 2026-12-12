import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ReferenceLinePicker from './ReferenceLinePicker';
import type { DisplayFrame } from '../types';

const frame = { url: 'frame.jpg', packet: { width: 640, height: 360 } } as DisplayFrame;
const bounds = { left: 40, top: 20, width: 320, height: 180, right: 360, bottom: 200, x: 40, y: 20, toJSON: () => ({}) };
beforeEach(() => vi.stubGlobal('PointerEvent', MouseEvent));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });
function surface() {
  const element = screen.getByRole('img', { name: 'Draw reference line on video' });
  vi.spyOn(element, 'getBoundingClientRect').mockReturnValue(bounds);
  return element;
}

describe('reference line drawing', () => {
  it('maps a drag to normalized coordinates at the displayed size', () => {
    const change = vi.fn();
    render(<ReferenceLinePicker frame={frame} value={null} distance={1} onChange={change} />);
    const element = surface();
    fireEvent.pointerDown(element, { button: 0, clientX: 72, clientY: 56 });
    fireEvent.pointerMove(element, { clientX: 232, clientY: 56 });
    fireEvent.pointerUp(element, { clientX: 232, clientY: 56 });
    expect(change).toHaveBeenCalledExactlyOnceWith({ start: { x: .1, y: .2 }, end: { x: .6, y: .2 } });
  });
  it('also accepts two clicks and rejects a zero-length line', () => {
    const change = vi.fn();
    render(<ReferenceLinePicker frame={frame} value={null} distance={1} onChange={change} />);
    const element = surface();
    fireEvent.pointerDown(element, { button: 0, clientX: 72, clientY: 56 });
    fireEvent.pointerUp(element, { clientX: 72, clientY: 56 });
    fireEvent.pointerDown(element, { button: 0, clientX: 72, clientY: 56 });
    expect(change).not.toHaveBeenCalled();
    expect(screen.getByRole('alert')).toHaveTextContent('longer');
    fireEvent.pointerDown(element, { button: 0, clientX: 232, clientY: 56 });
    expect(change).toHaveBeenCalledOnce();
  });
  it('freezes the shown image while subsequent stream frames arrive', () => {
    const { rerender } = render(<ReferenceLinePicker frame={frame} value={null} distance={1} onChange={vi.fn()} />);
    const image = screen.getByAltText('Video frame for speed calibration');
    Object.defineProperties(image, { complete: { value: true }, naturalWidth: { value: 640 }, naturalHeight: { value: 360 } });
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage: vi.fn() } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue('data:image/jpeg;base64,frozen');
    fireEvent.pointerDown(surface(), { button: 0, clientX: 72, clientY: 56 });
    rerender(<ReferenceLinePicker frame={{ ...frame, url: 'next-frame.jpg' }} value={null} distance={1} onChange={vi.fn()} />);
    expect(image).toHaveAttribute('src', 'data:image/jpeg;base64,frozen');
  });
  it('explains that the matching source must be started when no frame is available', () => {
    render(<ReferenceLinePicker frame={null} value={null} distance={1} onChange={vi.fn()} />);
    expect(screen.getByText(/Start this source/)).toBeInTheDocument();
  });
});
