"use server";

import { refresh } from "next/cache";

import type { ActionState } from "@/app/actions/types";
import { apiFetch } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { OutboxEvent, RunResult, TaskOut } from "@/lib/api/types";

const ID = /^[0-9a-f-]{36}$/i;

const OPERATIONS = {
  assign: { assign_to_me: true },
  start: { status: "in_progress", assign_to_me: true },
  done: { status: "done" },
  cancel: { status: "cancelled" },
} as const;

export async function updateTask(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const id = String(formData.get("id") ?? "");
  const op = String(formData.get("op") ?? "") as keyof typeof OPERATIONS;
  if (!ID.test(id) || !(op in OPERATIONS)) return { error: "Unknown task action." };
  try {
    await apiFetch<TaskOut>(`/tasks/${id}`, { method: "PATCH", body: OPERATIONS[op] });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    throw error;
  }
  refresh();
  return { ok: true };
}

/** Admin: process due outbox events now (the background worker also does this). */
export async function runAutomation(): Promise<ActionState> {
  let result: RunResult;
  try {
    result = await apiFetch<RunResult>("/automation/run", { method: "POST" });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    throw error;
  }
  refresh();
  return {
    ok: true,
    message: `Processed ${result.processed}, retried ${result.retried}, failed ${result.failed}.`,
  };
}

export async function retryEvent(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const id = String(formData.get("id") ?? "");
  if (!ID.test(id)) return { error: "Unknown event." };
  try {
    await apiFetch<OutboxEvent>(`/automation/outbox/${id}/retry`, { method: "POST" });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    throw error;
  }
  refresh();
  return { ok: true };
}
