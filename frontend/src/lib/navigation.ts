/** URL helpers. UI state (search, filters, page, booking steps) lives in the URL. */

export type SearchParams = Record<string, string | string[] | undefined>;

export function firstParam(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

/** Positive page number from a query param; anything invalid -> 1. */
export function pageFromParam(value: string | string[] | undefined): number {
  const n = Number(firstParam(value));
  return Number.isInteger(n) && n >= 1 ? n : 1;
}

/** Build "/path?a=1&b=2", dropping empty values so URLs stay clean. */
export function hrefWith(path: string, params: Record<string, string | number | null | undefined>): string {
  const sp = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") sp.set(key, String(value));
  }
  const query = sp.toString();
  return query ? `${path}?${query}` : path;
}

/**
 * Only allow same-site relative paths after login. Rejects absolute URLs,
 * protocol-relative "//evil.com" and "/\evil.com" (an open-redirect vector).
 */
export function safeNextPath(next: unknown, fallback = "/"): string {
  if (typeof next !== "string" || next.length === 0) return fallback;
  if (!next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  if (next.startsWith("/login")) return fallback;
  return next;
}
