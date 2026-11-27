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
