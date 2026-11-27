"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import type { ActionState } from "@/app/actions/types";
import { apiFetch } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { IntakeDocument, PatientPage } from "@/lib/api/types";

const ID = /^[0-9a-f-]{36}$/i;

export async function uploadDocument(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const filename = String(formData.get("filename") ?? "").trim() || "pasted-document.txt";
  const text = String(formData.get("text") ?? "").trim();
  const values = { filename, text };
  if (text.length < 20) return { error: "Paste the document text (at least 20 characters).", values };

  let doc: IntakeDocument;
  try {
    doc = await apiFetch<IntakeDocument>("/documents", { method: "POST", body: { filename, text } });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message, values };
    throw error;
  }
  redirect(`/documents/${doc.id}`);
}

/** Reviewer corrections: only fields the reviewer actually changed are sent. */
function changedFields(formData: FormData): Record<string, string> {
  const fields: Record<string, string> = {};
  for (const [key, value] of formData.entries()) {
    if (!key.startsWith("field:")) continue;
    const name = key.slice("field:".length);
    const next = String(value).trim();
    const original = String(formData.get(`orig:${name}`) ?? "").trim();
    if (next && next !== original) fields[name] = next;
  }
  return fields;
}

async function resolvePatient(formData: FormData): Promise<string | { error: string }> {
  const chosen = String(formData.get("patient_id") ?? "");
  if (chosen && chosen !== "other") return chosen;
  const mrn = String(formData.get("patient_mrn") ?? "").trim().toUpperCase();
  if (!mrn) return { error: "Choose the patient this document belongs to (or enter their MRN)." };
  const page = await apiFetch<PatientPage>("/patients", { query: { q: mrn, limit: 5 } });
  const hit = page.items.find((p) => p.mrn === mrn);
  return hit ? hit.id : { error: `No patient has the MRN ${mrn}.` };
}

export async function approveDocument(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const id = String(formData.get("id") ?? "");
  if (!ID.test(id)) return { error: "Unknown document." };
  const docType = String(formData.get("doc_type") ?? "");

  try {
    const patient = await resolvePatient(formData);
    if (typeof patient !== "string") return patient;
    await apiFetch<IntakeDocument>(`/documents/${id}/approve`, {
      method: "POST",
      body: { patient_id: patient, fields: changedFields(formData), doc_type: docType || null },
    });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    throw error;
  }
  refresh();
  return { ok: true, message: "Approved. Follow-up tasks are created by the automation worker." };
}

export async function rejectDocument(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const id = String(formData.get("id") ?? "");
  const note = String(formData.get("note") ?? "").trim();
  if (!ID.test(id)) return { error: "Unknown document." };
  if (note.length < 3) return { error: "Say briefly why the document is rejected.", values: { note } };
  try {
    await apiFetch<IntakeDocument>(`/documents/${id}/reject`, { method: "POST", body: { note } });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message, values: { note } };
    throw error;
  }
  refresh();
  return { ok: true };
}
