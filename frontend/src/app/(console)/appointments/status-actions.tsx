"use client";

import { useActionState } from "react";

import { updateAppointmentStatus } from "@/app/actions/appointments";
import type { ActionState } from "@/app/actions/types";
import { buttonClass } from "@/components/ui";

const ACTIONS = [
  { status: "completed", label: "Complete" },
  { status: "no_show", label: "No-show" },
  { status: "cancelled", label: "Cancel" },
] as const;

/** One form, three submit buttons: the clicked button's name/value is sent as `status`. */
export function StatusActions({ appointmentId }: { appointmentId: string }) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(updateAppointmentStatus, {});

  return (
    <form action={formAction} className="flex items-center gap-1.5">
      <input type="hidden" name="id" value={appointmentId} />
      {ACTIONS.map((a) => (
        <button key={a.status} type="submit" name="status" value={a.status} disabled={pending} className={buttonClass.small}>
          {a.label}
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
