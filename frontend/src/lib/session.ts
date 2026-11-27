import "server-only";

import { cookies } from "next/headers";

import { SESSION_COOKIE } from "@/lib/constants";

/**
 * Backend-for-frontend session: the FastAPI JWT lives in an httpOnly cookie that
 * only the Next.js server reads. Browser JavaScript (and therefore XSS) cannot
 * read it, and the browser never talks to FastAPI directly.
 */
export async function getToken(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value;
}

/** Only callable from Server Actions / Route Handlers (cookies can't be set while rendering). */
export async function setSession(token: string, maxAgeSeconds: number): Promise<void> {
  (await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true,
    sameSite: "lax", // not sent on cross-site POSTs -> basic CSRF protection
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: maxAgeSeconds, // cookie dies when the JWT expires
  });
}

export async function clearSession(): Promise<void> {
  (await cookies()).delete(SESSION_COOKIE);
}
