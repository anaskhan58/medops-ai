import "server-only";

import { redirect } from "next/navigation";

import { ApiError, detailToMessage } from "@/lib/api/errors";
import { getToken } from "@/lib/session";

/** Server-only: the API address is never shipped to the browser. */
const API_URL = (process.env.MEDOPS_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
const API_PREFIX = "/api/v1";

type QueryValue = string | number | null | undefined;

type ApiFetchOptions = {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Record<string, QueryValue>;
  /** false for the login call itself; true (default) attaches the session token. */
  auth?: boolean;
};

/**
 * The single gateway from the Next.js server to FastAPI.
 * - attaches the JWT from the httpOnly cookie
 * - 401 on an authenticated call -> session is dead -> send the user to /login
 * - other non-2xx -> ApiError with a readable message
 * - never cached: this is per-user operational data
 */
export async function apiFetch<T>(path: string, options: ApiFetchOptions = {}): Promise<T> {
  const { method = "GET", body, query, auth = true } = options;

  const url = new URL(API_URL + API_PREFIX + path);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  }

  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth) {
    const token = await getToken();
    if (!token) redirect("/login");
    headers.Authorization = `Bearer ${token}`;
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(503, "The MedOps API is unreachable. Is the backend running?");
  }

  if (response.status === 401 && auth) {
    redirect("/login?reason=expired");
  }
  if (!response.ok) {
    let detail: unknown;
    try {
      detail = ((await response.json()) as { detail?: unknown }).detail;
    } catch {
      detail = undefined;
    }
    throw new ApiError(response.status, detailToMessage(detail));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
