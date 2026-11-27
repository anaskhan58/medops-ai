"use client";

import { useActionState } from "react";

import { reindexKnowledge, type ReindexState } from "@/app/actions/assistant";
import { buttonClass } from "@/components/ui";

export function ReindexButton() {
  const [state, formAction, pending] = useActionState<ReindexState>(reindexKnowledge, {});
  return (
    <form action={formAction} className="space-y-2">
      <button type="submit" disabled={pending} className={buttonClass.secondary}>
        {pending ? "Re-indexing…" : "Re-index documents"}
      </button>
      {state.message ? <p className="text-xs text-emerald-700" role="status">{state.message}</p> : null}
      {state.error ? <p className="text-xs text-red-700" role="alert">{state.error}</p> : null}
    </form>
  );
}
