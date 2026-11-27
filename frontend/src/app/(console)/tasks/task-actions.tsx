"use client";

import { useActionState } from "react";

import { updateTask } from "@/app/actions/tasks";
import type { ActionState } from "@/app/actions/types";
import { buttonClass } from "@/components/ui";
import { taskOperations } from "@/lib/workflow";

export function TaskActions({ id, status, mine }: { id: string; status: string; mine: boolean }) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(updateTask, {});
  return (
    <form action={formAction} className="flex items-center gap-1.5">
      <input type="hidden" name="id" value={id} />
      {taskOperations(status, mine).map((o) => (
        <button key={o.op} type="submit" name="op" value={o.op} disabled={pending} className={buttonClass.small}>
          {o.label}
        </button>
      ))}
      {state.error ? (
        <span role="alert" className="ml-1 text-xs text-red-700">
          {state.error}
        </span>
      ) : null}
    </form>
  );
}
