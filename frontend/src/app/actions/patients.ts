"use server";

import { redirect } from "next/navigation";

import type { ActionState } from "@/app/actions/types";
import { apiFetch } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { PatientOut } from "@/lib/api/types";
import { hrefWith } from "@/lib/navigation";

const FIELDS = ["first_name", "last_name", "date_of_birth", "phone", "email"] as const;

export async function createPatient(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const values = Object.fromEntries(
    FIELDS.map((f) => [f, String(formData.get(f) ?? "").trim()]),
  ) as Record<(typeof FIELDS)[number], string>;

  // Server-side validation is the backend's job (Pydantic); here we only map
  // empty optional fields to null so the API doesn't reject "" as an email.
  let patient: PatientOut;
  try {
    patient = await apiFetch<PatientOut>("/patients", {
      method: "POST",
      body: {
        first_name: values.first_name,
        last_name: values.last_name,
        date_of_birth: values.date_of_birth,
        phone: values.phone || null,
        email: values.email || null,
      },
    });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message, values };
    throw error;
  }
  redirect(hrefWith("/patients", { q: patient.mrn, created: patient.mrn }));
}
