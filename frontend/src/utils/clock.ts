/**
 * Shared India pilot clock helpers locked to Asia/Kolkata (IST, UTC+05:30).
 * Uses formatToParts() for deterministic output regardless of host OS locale.
 */

export const PILOT_TIME_ZONE = 'Asia/Kolkata';

const _dateTimeFormatter = new Intl.DateTimeFormat('en-GB', {
  timeZone: PILOT_TIME_ZONE,
  day: '2-digit',
  month: 'short',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hour12: true,
});

const _isoDateFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: PILOT_TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

/**
 * Formats a Date in Asia/Kolkata as e.g. "27 Dec 2026, 08:19 PM IST".
 */
export function formatPilotDateTime(date: Date): string {
  const parts = _dateTimeFormatter.formatToParts(date);
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? '';
  const day = get('day');
  const month = get('month');
  const year = get('year');
  const hour = get('hour');
  const minute = get('minute');
  const dayPeriod = get('dayPeriod').toUpperCase();
  return `${day} ${month} ${year}, ${hour}:${minute} ${dayPeriod} IST`;
}

/**
 * Formats a Date as YYYY-MM-DD in Asia/Kolkata (handles UTC -> IST day rollover).
 */
export function formatPilotIsoDate(date: Date): string {
  const parts = _isoDateFormatter.formatToParts(date);
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')}`;
}
