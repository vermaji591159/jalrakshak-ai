import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, act, waitFor } from '@testing-library/react';
import React from 'react';
import { Header } from '../components/layout/Header';
import { AppProvider } from '../context/AppContext';
import { apiService } from '../services/api';
import { formatPilotDateTime, formatPilotIsoDate } from '../utils/clock';

describe('Header live Asia/Kolkata clock & simulation separation', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('formats Asia/Kolkata timestamps and handles UTC -> IST day rollover accurately', () => {
    // 2026-12-27T14:49:00Z = 27 Dec 2026, 08:19 PM IST
    const evening = new Date('2026-12-27T14:49:00Z');
    expect(formatPilotDateTime(evening)).toBe('27 Dec 2026, 08:19 PM IST');
    expect(formatPilotIsoDate(evening)).toBe('2026-12-27');

    // 2026-12-27T18:29:00Z = 27 Dec 2026, 11:59 PM IST (still 27th)
    const beforeMidnightIst = new Date('2026-12-27T18:29:00Z');
    expect(formatPilotDateTime(beforeMidnightIst)).toBe('27 Dec 2026, 11:59 PM IST');
    expect(formatPilotIsoDate(beforeMidnightIst)).toBe('2026-12-27');

    // 2026-12-27T18:30:00Z = 28 Dec 2026, 12:00 AM IST (rolled over to 28th!)
    const midnightIst = new Date('2026-12-27T18:30:00Z');
    expect(formatPilotDateTime(midnightIst)).toBe('28 Dec 2026, 12:00 AM IST');
    expect(formatPilotIsoDate(midnightIst)).toBe('2026-12-28');
  });

  it('renders live IST clock, ticks periodically, cleans up timer on unmount, and keeps simulation separate', () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-27T18:29:30Z')); // 27 Dec 2026, 11:59 PM IST
    const clearIntervalSpy = vi.spyOn(window, 'clearInterval');
    vi.spyOn(apiService, 'fetchRegions').mockResolvedValue([]);
    vi.spyOn(apiService, 'fetchHealth').mockResolvedValue({ status: 'healthy', api_status: 'online' } as any);

    const { unmount } = render(
      <AppProvider>
        <Header />
      </AppProvider>
    );

    const clockEl = screen.getByTestId('header-live-clock');
    expect(clockEl.textContent).toBe('27 Dec 2026, 11:59 PM IST');
    expect(screen.queryByText(/28 Oct 2026, 10:30 AM/i)).not.toBeInTheDocument();

    // Advance 60 seconds across IST midnight rollover
    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(clockEl.textContent).toBe('28 Dec 2026, 12:00 AM IST');

    // Status simulation dropdown must be explicitly labeled Simulated and not alter live clock
    fireEvent.click(screen.getByTitle(/Simulate interface status states/i));
    expect(screen.getByText('Fresh Data (Simulated)')).toBeInTheDocument();
    expect(screen.queryByText(/Fresh Data \(28 Oct 2026\)/i)).not.toBeInTheDocument();
    fireEvent.click(screen.getByText('Stale Data State'));
    expect(clockEl.textContent).toBe('28 Dec 2026, 12:00 AM IST');

    // Unmount cleans up interval timer
    unmount();
    expect(clearIntervalSpy).toHaveBeenCalled();
  });

  it('shows Wake Backend when offline and reconnects automatically on click', async () => {
    const regionsSpy = vi.spyOn(apiService, 'fetchRegions').mockResolvedValue([]);
    const healthSpy = vi
      .spyOn(apiService, 'fetchHealth')
      .mockRejectedValueOnce(new Error('backend asleep'))
      .mockResolvedValueOnce({ status: 'healthy', api_status: 'online' } as any);

    render(
      <AppProvider>
        <Header />
      </AppProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('backend-wake-button')).toHaveTextContent('Wake Backend');
    });

    const initialRegionCalls = regionsSpy.mock.calls.length;
    fireEvent.click(screen.getByTestId('backend-wake-button'));

    await waitFor(() => {
      expect(healthSpy).toHaveBeenCalledTimes(2);
      expect(screen.getByTestId('backend-wake-button')).toHaveTextContent('Backend Live');
    });
    expect(regionsSpy.mock.calls.length).toBeGreaterThan(initialRegionCalls);
  });
});
