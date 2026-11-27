/** Pure helpers for the document review and task screens (unit-tested, no I/O). */
import type { IntakeDocument } from "@/lib/api/types";

/** Review-form prefill: the valid value, else what was written, so the reviewer sees what to fix. */
export function prefill(doc: Pick<IntakeDocument, "fields">, name: string): string {
  const f = doc.fields[name];
  if (!f) return "";
  return (f.valid ? f.value : f.raw) ?? "";
}

/** Which buttons a task offers: open -> start (assigns to me); in progress -> done. */
export function taskOperations(status: string, mine: boolean): { op: string; label: string }[] {
  const ops: { op: string; label: string }[] = [];
  if (!mine) ops.push({ op: "assign", label: "Assign to me" });
  if (status === "open") ops.push({ op: "start", label: "Start" });
  ops.push({ op: "done", label: "Done" }, { op: "cancel", label: "Cancel" });
  return ops;
}

const FIELD_LABELS: Record<string, string> = {
  mrn: "MRN",
  date_of_birth: "Date of birth",
  new_phone: "New phone",
  new_email: "New email",
  member_id: "Member ID",
};

/** "mrn" -> "MRN", "requested_specialty" -> "Requested specialty" */
export function fieldLabel(name: string): string {
  return FIELD_LABELS[name] ?? (name.charAt(0).toUpperCase() + name.slice(1)).replaceAll("_", " ");
}
