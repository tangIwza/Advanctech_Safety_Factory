import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api } from '../api';
import type { Packet } from '../types';
import SourcePanel from './SourcePanel';

vi.mock('../api', () => ({ api: vi.fn() }));
afterEach(cleanup);
beforeEach(() => { vi.resetAllMocks(); vi.mocked(api).mockResolvedValue({ muted: false }); });

it('starts selected videos in selection order and loops the full playlist', async () => {
  const videos = [
    { id: 'first', name: 'First.mp4', size: 1, sample: false },
    { id: 'second', name: 'Second.mp4', size: 1, sample: false },
  ];
  render(<SourcePanel videos={videos} packet={null} settings={null} ready onVideos={vi.fn()} onError={vi.fn()} />);
  const first = screen.getByRole('checkbox', { name: /First.mp4/ });
  const second = screen.getByRole('checkbox', { name: /Second.mp4/ });
  fireEvent.click(second);
  fireEvent.click(first);
  fireEvent.click(screen.getByRole('checkbox', { name: 'Loop playlist' }));
  fireEvent.click(screen.getByRole('button', { name: 'Start monitoring' }));
  await waitFor(() => expect(api).toHaveBeenCalledWith('/api/stream/start', {
    method: 'POST', body: { kind: 'video', video_ids: ['second', 'first'], loop: true },
  }));
});

it('asks for the file by name and preserves the selection when deletion is cancelled', async () => {
  const videos = [{ id: 'clip-a', name: 'A.mp4', size: 1, sample: false }];
  const reload = vi.fn().mockResolvedValue(undefined);
  render(<SourcePanel videos={videos} packet={null} settings={null} ready onVideos={reload} onError={vi.fn()} />);
  const select = screen.getByRole('checkbox', { name: /A.mp4/ }) as HTMLInputElement;
  fireEvent.click(select);
  const trash = screen.getByRole('button', { name: 'Delete A.mp4' });
  fireEvent.click(trash);
  expect(screen.getByRole('dialog').textContent).toContain('A.mp4');
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(select.checked).toBe(true);
  expect(api).not.toHaveBeenCalledWith('/api/videos/clip-a', { method: 'DELETE' });
  fireEvent.click(trash);
  fireEvent.click(screen.getByRole('button', { name: 'Delete video' }));
  await waitFor(() => expect(reload).toHaveBeenCalledOnce());
  expect(api).toHaveBeenCalledWith('/api/videos/clip-a', { method: 'DELETE' });
  expect(select.checked).toBe(false);
});

it('locks only videos in the active or paused playlist', () => {
  const videos = ['current', 'queued', 'unused'].map(id => ({id, name: id + '.mp4', sample: false, size: 1}));
  const packet = { state: 'paused', source: { id: 'current', kind: 'video' },
    playlist: { video_ids: ['current', 'queued'], index: 0, loop: true }, zones: [] } as unknown as Packet;
  render(<SourcePanel videos={videos} packet={packet} settings={null} ready onVideos={vi.fn()} onError={vi.fn()} />);
  for (const id of ['current','queued','unused']) {
    const button = screen.getByRole('button', { name: 'Delete ' + id + '.mp4' }) as HTMLButtonElement;
    expect(button.disabled).toBe(id !== 'unused');
  }
});
