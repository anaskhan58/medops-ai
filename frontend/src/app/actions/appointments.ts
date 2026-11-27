"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import type { ActionState } from "@/app/actions/types";
import { apiFetch } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { AppointmentOut } from "@/lib/api/types";
import { hrefWith } from "@/lib/navigation";

const STATUS_TARGETS = new Set(["completed", "cancelled", "no_show"]);

export async function bookAppointment(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const get = (key: string) => String(formData.get(key) ?? "").trim();
  const payload = {
    patient_id: get("patient_id"),
    provider_id: get("provider_id"),
    start_at: get("start_at"),
    duration_minutes: Number(get("duration_minutes")),
    visit_type: get("visit_type"),
    notes: get("notes") || null,
  };
  if (!payload.patient_id || !payload.provider_id || !payload.start_at) {
    return { error: "Choose a patient, a clinician and a time slot.", values: { notes: get("notes") } };
  }

  let appointment: AppointmentOut;
  try {
    appointment = await apiFetch<AppointmentOut>("/appointments", { method: "POST", body: payload });
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 409) {
        // Someone took the slot (or the patient is busy) since the page loaded:
        // reload the server-rendered availability so the stale slot disappears.
        refresh();
        return {
          error: `${error.message}. Availability has been refreshed - please pick another time.`,
          values: { notes: get("notes") },
        };
      }
      return { error: error.message, values: { notes: get("notes") } };
    }
    throw error;
  }
  redirect(hrefWith("/appointments", { booked: appointment.id, from: payload.start_at.slice(0, 10) }));
}

export async function updateAppointmentStatus(
  _prev: ActionState,
  formData: FormData,
): Promise<ActionState> {
  const id = String(formData.get("id") ?? "");
  const status = String(formData.get("status") ?? "");
  if (!STATUS_TARGETS.has(status)) return { error: "Unknown status change." };

  try {
    await apiFetch<AppointmentOut>(`/appointments/${encodeURIComponent(id)}/status`, {
      method: "PATCH",
      body: { status },
    });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    throw error;
  }
  refresh(); // re-render the list with the new status
  return { ok: true };
}
