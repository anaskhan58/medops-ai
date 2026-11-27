"use server";

import { apiFetch } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { AgentProposal, AgentResponse } from "@/lib/api/types";

export type AgentTurn = { id: string; message: string; response?: AgentResponse; error?: string };
export type AgentChatState = { turns: AgentTurn[] };
export type ProposalState = { proposal?: AgentProposal; error?: string };

const MAX_TURNS = 20; // the transcript lives in client state; keep it bounded

export async function sendAgentMessage(prev: AgentChatState, formData: FormData): Promise<AgentChatState> {
  const message = String(formData.get("message") ?? "").trim();
  if (message.length < 2) return prev;
  const turn: AgentTurn = { id: crypto.randomUUID(), message };
  try {
    turn.response = await apiFetch<AgentResponse>("/agents/chat", { method: "POST", body: { message } });
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    turn.error = error.message;
  }
  return { turns: [...prev.turns, turn].slice(-MAX_TURNS) };
}

async function decide(id: string, decision: "confirm" | "reject"): Promise<ProposalState> {
  try {
    const proposal = await apiFetch<AgentProposal>(
      `/agents/proposals/${encodeURIComponent(id)}/${decision}`,
      { method: "POST" },
    );
    return { proposal };
  } catch (error) {
    if (error instanceof ApiError) return { error: error.message };
    throw error;
  }
}

/** Human-in-the-loop: the only path by which an agent proposal becomes a booking. */
export async function decideProposal(_prev: ProposalState, formData: FormData): Promise<ProposalState> {
  const id = String(formData.get("id") ?? "");
  const decision = formData.get("decision") === "confirm" ? "confirm" : "reject";
  return decide(id, decision);
}
