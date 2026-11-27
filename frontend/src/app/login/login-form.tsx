"use client";

import { useActionState } from "react";

import { login } from "@/app/actions/auth";
import type { ActionState } from "@/app/actions/types";
import { Alert, buttonClass, inputClass, labelClass } from "@/components/ui";

export function LoginForm({ next, expired }: { next: string; expired: boolean }) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(login, {});

  return (
    <form action={formAction} className="space-y-4">
      {expired && !state.error ? (
        <Alert tone="info">Your session has expired. Please sign in again.</Alert>
      ) : null}
      {state.error ? <Alert tone="error">{state.error}</Alert> : null}

      <input type="hidden" name="next" value={next} />
      <div>
        <label htmlFor="email" className={labelClass}>
          Email
        </label>
        <input
          id="email"
          name="email"
          type="email"
          autoComplete="username"
          required
          defaultValue={state.values?.email ?? ""}
          className={inputClass}
        />
      </div>
      <div>
        <label htmlFor="password" className={labelClass}>
          Password
        </label>
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          className={inputClass}
        />
      </div>
      <button type="submit" disabled={pending} className={`${buttonClass.primary} w-full`}>
        {pending ? "Signing in…" : "Sign in"}
      </button>
      <p className="text-xs text-slate-500">
        Demo accounts are listed in <code className="font-mono">backend/.env.example</code>.
      </p>
    </form>
  );
}
