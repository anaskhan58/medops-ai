import "server-only";

import { cache } from "react";

import { apiFetch } from "@/lib/api/client";
import type { UserOut } from "@/lib/api/types";

/**
 * Data Access Layer entry point for "who is logged in".
 * React `cache` dedupes calls within one render pass, so the layout, page and
 * any component can all call this and only one /auth/me request is made.
 * Authorization itself is enforced by FastAPI on every call - the UI only uses
 * the role to hide actions the user couldn't perform anyway.
 */
export const getCurrentUser = cache(async (): Promise<UserOut> => apiFetch<UserOut>("/auth/me"));
