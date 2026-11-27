"use client";

import { useActionState } from "react";

import { retryEvent, runAutomation } from "@/app/actions/tasks";
import type { ActionState } from "@/app/actions/types";
import { buttonClass } from "@/components/ui";

export function RunAutomationButton() {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(() => runAutomation(), {});
  return (
    <form action={formAction} className="flex items-center gap-2">
      <button type="submit" disabled={pending} className={buttonClass.small}>
        {pending ? "Running…" : "Run now"}
      </button>
      {state.message ? <span role="status" className="text-xs text-slate-600">{state.message}</span> : null}
      {state.error ? <span role="alert" className="text-xs text-red-700">{state.error}</span> : null}
    </form>
  );
}

export function RetryButton({ id }: { id: string }) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(retryEvent, {});
  return (
    <form action={formAction} className="flex items-center gap-1.5">
      <input type="hidden" name="id" value={id} />
      <button type="submit" disabled={pending} className={buttonClass.small}>
        Retry
      </button>
      {state.error ? <span role="alert" className="text-xs text-red-700">{state.error}</span> : null}
    </form>
  );
}
