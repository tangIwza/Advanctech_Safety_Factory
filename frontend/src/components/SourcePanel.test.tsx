import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api } from '../api';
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
