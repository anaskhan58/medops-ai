/** Error type for non-2xx API responses, plus FastAPI error-body normalisation. */

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/**
 * For optional lookups driven by URL params (e.g. a stale ?booked=<id>): a missing
 * (404) or malformed (422) id yields null instead of breaking the whole page.
 * Anything else (500, 503, 403...) still propagates to the error boundary.
 */
export async function nullIfMissing<T>(promise: Promise<T>): Promise<T | null> {
  try {
    return await promise;
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 422)) return null;
    throw error;
  }
}

type ValidationItem = { loc?: unknown; msg?: unknown };

/**
 * FastAPI returns `detail` either as a string (our DomainErrors, 401/403/404/409)
 * or as a list of `{loc, msg}` objects (422 request validation). Turn both into
 * one human-readable sentence.
 */
export function detailToMessage(detail: unknown): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item: ValidationItem) => {
        const loc = Array.isArray(item?.loc)
          ? item.loc.filter((part) => part !== "body" && part !== "query").join(".")
          : "";
        const msg = typeof item?.msg === "string" ? item.msg : "invalid value";
        return loc ? `${loc}: ${msg}` : msg;
      })
      .join("; ");
  }
  return "Unexpected error from the API";
}
