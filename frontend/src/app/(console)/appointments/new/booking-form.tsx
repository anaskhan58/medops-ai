"use client";

import { useActionState } from "react";

import { bookAppointment } from "@/app/actions/appointments";
import type { ActionState } from "@/app/actions/types";
import { Alert, buttonClass, inputClass, labelClass } from "@/components/ui";
import type { Slot } from "@/lib/api/types";
import { VISIT_TYPES } from "@/lib/constants";
import { formatTimeUtc, humanize } from "@/lib/format";

export function BookingForm({
  providerId,
  providerName,
  patientId,
  patientName,
  slotMinutes,
  slots,
}: {
  providerId: string;
  providerName: string;
  patientId: string;
  patientName: string;
  slotMinutes: number;
  slots: Slot[];
}) {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(bookAppointment, {});

  return (
    <form action={formAction} className="space-y-5">
      {state.error ? <Alert tone="error">{state.error}</Alert> : null}
      <input type="hidden" name="provider_id" value={providerId} />
      <input type="hidden" name="patient_id" value={patientId} />
      <input type="hidden" name="duration_minutes" value={slotMinutes} />

      <fieldset>
        <legend className={labelClass}>
          Free {slotMinutes}-minute slots ({slots.length})
        </legend>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 lg:grid-cols-6">
          {slots.map((slot) => (
            <label
              key={slot.start_at}
              className="cursor-pointer rounded-md border border-slate-300 bg-white px-2 py-2 text-center text-sm tabular-nums text-slate-700 hover:border-teal-600 has-checked:border-teal-700 has-checked:bg-teal-700 has-checked:text-white has-focus-visible:ring-2 has-focus-visible:ring-teal-600"
            >
              <input type="radio" name="start_at" value={slot.start_at} required className="sr-only" />
              {formatTimeUtc(slot.start_at)}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="visit_type" className={labelClass}>Visit type</label>
          <select id="visit_type" name="visit_type" defaultValue="consultation" className={inputClass}>
            {VISIT_TYPES.map((v) => (
              <option key={v} value={v}>{humanize(v)}</option>
            ))}
          </select>
        </div>
        <div className="sm:col-span-2">
          <label htmlFor="notes" className={labelClass}>
            Admin notes <span className="font-normal text-slate-400">(optional, no clinical details)</span>
          </label>
          <textarea
            id="notes"
            name="notes"
            rows={2}
            maxLength={500}
            defaultValue={state.values?.notes ?? ""}
            className={inputClass}
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
        <button type="submit" disabled={pending} className={buttonClass.primary}>
          {pending ? "Booking…" : "Book appointment"}
        </button>
        <p className="text-sm text-slate-500">
          {patientName} with {providerName}
        </p>
      </div>
    </form>
  );
}
