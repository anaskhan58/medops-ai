"use client";

import { useActionState } from "react";

import { rejectDocument } from "@/app/actions/documents";
import type { ActionState } from "@/app/actions/types";
import { Alert, buttonClass, inputClass, labelClass } from "@/components/ui";

export function RejectForm({ id }: { id: string }) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(rejectDocument, {});
  if (state.ok) return <Alert>Rejected.</Alert>;
  return (
    <form action={formAction} className="space-y-3">
      {state.error ? <Alert tone="error">{state.error}</Alert> : null}
      <input type="hidden" name="id" value={id} />
      <div>
        <label htmlFor="note" className={labelClass}>Reason</label>
        <input
          id="note"
          name="note"
          required
          minLength={3}
          maxLength={300}
          defaultValue={state.values?.note}
          placeholder="e.g. not for this clinic"
          className={inputClass}
        />
      </div>
      <button type="submit" disabled={pending} className={buttonClass.secondary}>
        {pending ? "Rejecting…" : "Reject document"}
      </button>
    </form>
  );
}
