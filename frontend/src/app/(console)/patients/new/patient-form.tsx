"use client";

import { useActionState } from "react";

import { createPatient } from "@/app/actions/patients";
import type { ActionState } from "@/app/actions/types";
import { Alert, buttonClass, inputClass, labelClass } from "@/components/ui";

export function PatientForm() {
  const [state, formAction, pending] = useActionState<ActionState, FormData>(createPatient, {});
  const v = state.values ?? {};

  return (
    <form action={formAction} className="space-y-5">
      {state.error ? <Alert tone="error">{state.error}</Alert> : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="first_name" className={labelClass}>First name</label>
          <input id="first_name" name="first_name" required maxLength={80} defaultValue={v.first_name} className={inputClass} />
        </div>
        <div>
          <label htmlFor="last_name" className={labelClass}>Last name</label>
          <input id="last_name" name="last_name" required maxLength={80} defaultValue={v.last_name} className={inputClass} />
        </div>
        <div>
          <label htmlFor="date_of_birth" className={labelClass}>Date of birth</label>
          <input id="date_of_birth" name="date_of_birth" type="date" required defaultValue={v.date_of_birth} className={inputClass} />
        </div>
        <div>
          <label htmlFor="phone" className={labelClass}>
            Phone <span className="font-normal text-slate-400">(optional)</span>
          </label>
          <input
            id="phone"
            name="phone"
            type="tel"
            pattern="\+?[0-9 \(\)\-]{7,20}"
            title="7-20 digits, spaces, dashes or brackets, optional leading +"
            defaultValue={v.phone}
            className={inputClass}
          />
        </div>
        <div className="sm:col-span-2">
          <label htmlFor="email" className={labelClass}>
            Email <span className="font-normal text-slate-400">(optional)</span>
          </label>
          <input id="email" name="email" type="email" defaultValue={v.email} className={inputClass} />
        </div>
      </div>

      <p className="text-xs text-slate-500">
        A medical record number (MRN) is generated automatically. The API re-validates every field.
      </p>
      <button type="submit" disabled={pending} className={buttonClass.primary}>
        {pending ? "Registering…" : "Register patient"}
      </button>
    </form>
  );
}
