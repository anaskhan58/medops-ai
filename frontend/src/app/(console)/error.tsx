"use client"; // Error boundaries must be Client Components

import { useEffect } from "react";

import { buttonClass } from "@/components/ui";

/**
 * Next.js 16 passes `error: unknown` and `retry()` (not the older `reset`).
 * In production, server error messages are replaced by a digest, so we never
 * leak internals to the browser; details stay in the server logs.
 */
export default function ConsoleError({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  const digest =
    typeof error === "object" && error !== null && "digest" in error ? String(error.digest) : undefined;
  const message = error instanceof Error ? error.message : undefined;

  return (
    <div className="mx-auto max-w-lg rounded-lg border border-red-200 bg-white p-6 shadow-sm">
      <h2 className="text-lg font-semibold text-slate-900">Something went wrong</h2>
      <p className="mt-2 text-sm text-slate-600">
        {message && process.env.NODE_ENV !== "production"
          ? message
          : "The page could not be loaded. If the API is down, start it and try again."}
      </p>
      {digest ? <p className="mt-2 font-mono text-xs text-slate-400">Reference: {digest}</p> : null}
      <button type="button" onClick={() => retry()} className={`${buttonClass.primary} mt-4`}>
        Try again
      </button>
    </div>
  );
}
