import type { Role } from "@/lib/api/types";

/** Mirrors backend RBAC (app/core/deps.py) for showing/hiding UI only. The API is the real gate. */
export function canWrite(role: Role): boolean {
  return role === "admin" || role === "staff";
}

export function isAdmin(role: Role): boolean {
  return role === "admin";
}

export const ROLE_LABEL: Record<Role, string> = {
  admin: "Administrator",
  staff: "Operations staff",
  provider: "Clinician",
};
