/** UTC calendar helpers. Dates are "YYYY-MM-DD" strings, matching the API. */

export function toIsoDate(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export function isIsoDate(value: unknown): value is string {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value));
}

export function isWeekend(isoDate: string): boolean {
  const day = new Date(isoDate).getUTCDay();
  return day === 0 || day === 6;
}

/** Today (UTC), or the next Monday if today is a weekend - the clinic is closed then. */
export function defaultBookingDate(now: Date): string {
  const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  while (d.getUTCDay() === 0 || d.getUTCDay() === 6) d.setUTCDate(d.getUTCDate() + 1);
  return toIsoDate(d);
}

/** Start of a UTC day as an ISO datetime the API accepts (timezone-aware). */
export function startOfDayUtc(isoDate: string): string {
  return `${isoDate}T00:00:00Z`;
}
