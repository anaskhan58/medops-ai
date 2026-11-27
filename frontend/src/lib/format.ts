/**
 * Display formatting. Everything is shown in UTC, because the backend's clinic
 * hours are UTC (docs/DESIGN_DECISIONS.md DD-003). Built from UTC getters rather
 * than Intl so output is identical on every machine and ICU version.
 */

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const pad = (n: number) => String(n).padStart(2, "0");

/** "09:30" */
export function formatTimeUtc(iso: string): string {
  const d = new Date(iso);
  return `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
}

/** "Fri 18 Dec" - accepts a datetime or a YYYY-MM-DD date */
export function formatDayUtc(iso: string): string {
  const d = new Date(iso);
  return `${WEEKDAYS[d.getUTCDay()]} ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`;
}

/** "Fri 18 Dec, 09:30" */
export function formatDateTimeUtc(iso: string): string {
  return `${formatDayUtc(iso)}, ${formatTimeUtc(iso)}`;
}

/** "12 Apr 1988" for a YYYY-MM-DD date */
export function formatLongDate(isoDate: string): string {
  const d = new Date(isoDate);
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}

/** 0.1095 -> "11.0%"; null/undefined -> "—" (no data is not the same as 0%) */
export function formatPercent(rate: number | null | undefined, digits = 1): string {
  if (rate === null || rate === undefined || Number.isNaN(rate)) return "—";
  return `${(rate * 100).toFixed(digits)}%`;
}

/** 390 -> "6.5h", 2400 -> "40h" (one decimal, never rounded to whole hours) */
export function formatHours(minutes: number): string {
  const hours = Math.round((minutes / 60) * 10) / 10;
  return `${Number.isInteger(hours) ? hours : hours.toFixed(1)}h`;
}

/** "follow_up" -> "Follow up" */
export function humanize(value: string): string {
  const spaced = value.replaceAll("_", " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function fullName(p: { first_name: string; last_name: string }): string {
  return `${p.first_name} ${p.last_name}`;
}
