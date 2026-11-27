"use server";

import { refresh } from "next/cache";

import { apiFetch } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { AskResponse, IngestReport } from "@/lib/api/types";

export type AssistantState = { question?: string; result?: AskResponse; error?: string };
export type ReindexState = { message?: string; error?: string };

export async function askAssistant(_prev: AssistantState, formData: FormData): Promise<AssistantState> {
  const question = String(formData.get("question") ?? "").trim();
  if (question.length < 3) return { question, error: "Please type a question (at least 3 characters)." };
  try {
    const result = await apiFetch<AskResponse>("/assistant/ask", { method: "POST", body: { question } });
    return { question, result };
  } catch (error) {
    if (error instanceof ApiError) return { question, error: error.message };
    throw error;
  }
}

/** Used with useActionState; the previous state isn't needed, so it isn't declared. */
export async function reindexKnowledge(): Promise<ReindexState> {
  let report: IngestReport;
  try {
    report = await apiFetch<IngestReport>("/knowledge/reindex", { method: "POST" });
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    throw error;
  }
  refresh(); // re-render the document list
  return {
    message:
      `${report.embedding_model}: ${report.added.length} added, ${report.updated.length} updated, ` +
      `${report.unchanged.length} unchanged, ${report.removed.length} removed ` +
      `(${report.chunks_embedded} chunks embedded).`,
  };
}
