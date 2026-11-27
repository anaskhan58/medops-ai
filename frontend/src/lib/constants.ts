/** Shared constants safe for both server and client code. */

/** httpOnly cookie holding the backend JWT. Never readable from browser JavaScript. */
export const SESSION_COOKIE = "medops_session";

export const PAGE_SIZE = 20;

export const APPOINTMENT_STATUSES = ["scheduled", "completed", "cancelled", "no_show"] as const;

export const VISIT_TYPES = [
  "consultation",
  "follow_up",
  "lab_review",
  "vaccination",
  "administrative",
] as const;

export const SLOT_LENGTHS = [15, 30, 60] as const;

export const DOCUMENT_STATUSES = ["needs_review", "approved", "rejected"] as const;
export const DOCUMENT_TYPES = ["referral", "insurance", "contact_update"] as const;

/**
 * Which inputs the review form shows per document type. Mirrors FIELDS_BY_TYPE in
 * backend/app/modules/documents/extraction.py; the API re-validates every value.
 */
export const DOCUMENT_FIELDS: Record<(typeof DOCUMENT_TYPES)[number], readonly string[]> = {
  referral: ["patient_name", "date_of_birth", "mrn", "referring_clinician", "requested_specialty", "urgency"],
  insurance: ["patient_name", "date_of_birth", "mrn", "insurer", "member_id", "valid_until"],
  contact_update: ["patient_name", "date_of_birth", "mrn", "new_phone", "new_email"],
};

export const TASK_STATUSES = ["open", "in_progress", "done", "cancelled"] as const;
