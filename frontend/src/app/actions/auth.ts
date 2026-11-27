"use server";

import { redirect } from "next/navigation";

import type { ActionState } from "@/app/actions/types";
import { apiFetch } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { TokenResponse } from "@/lib/api/types";
import { safeNextPath } from "@/lib/navigation";
import { clearSession, setSession } from "@/lib/session";

export async function login(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const next = safeNextPath(formData.get("next"));

  if (!email || !password) {
    return { error: "Email and password are required.", values: { email } };
  }

  let token: TokenResponse;
  try {
    token = await apiFetch<TokenResponse>("/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    });
  } catch (error) {
    if (error instanceof ApiError) {
      const message = error.status === 401 ? "Invalid email or password." : error.message;
      return { error: message, values: { email } }; // never echo the password
    }
    throw error;
  }

  await setSession(token.access_token, token.expires_in);
  redirect(next); // outside try/catch: redirect() works by throwing
}

export async function logout(): Promise<void> {
  await clearSession();
  redirect("/login");
}
