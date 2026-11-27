"use client";

import Link from "next/link";
import { useActionState } from "react";

import { decideProposal, type ProposalState } from "@/app/actions/agents";
import { buttonClass } from "@/components/ui";
import type { AgentProposal } from "@/lib/api/types";
import { formatTimeUtc } from "@/lib/format";
import { hrefWith } from "@/lib/navigation";

/** Human-in-the-loop: nothing is booked until someone presses Confirm here. */
export function ProposalCard({ initial }: { initial: AgentProposal }) {
  const [state, formAction, pending] = useActionState<ProposalState, FormData>(decideProposal, {});
  const proposal = state.proposal ?? initial;
  const isPending = proposal.status === "pending";

  return (
    <div className="rounded-md border border-teal-300 bg-white p-3">
      <p className="text-sm font-medium text-slate-900">{proposal.summary}</p>
      <p className="mt-1 text-xs text-slate-500">
        Status: <span className="font-medium">{proposal.status}</span>
        {isPending ? ` · expires ${formatTimeUtc(proposal.expires_at)} UTC` : ""}
      </p>

      {isPending ? (
        <form action={formAction} className="mt-3 flex gap-2">
          <input type="hidden" name="id" value={proposal.id} />
          <button type="submit" name="decision" value="confirm" disabled={pending} className={buttonClass.primary}>
            {pending ? "Working…" : "Confirm booking"}
          </button>
          <button type="submit" name="decision" value="reject" disabled={pending} className={buttonClass.secondary}>
            Reject
          </button>
        </form>
      ) : null}

      {proposal.status === "confirmed" && proposal.appointment_id ? (
        <p className="mt-2 text-sm text-emerald-700" role="status">
          Booked.{" "}
          <Link href={hrefWith("/appointments", { booked: proposal.appointment_id, from: "all" })} className="underline">
            View appointment
          </Link>
        </p>
      ) : null}
      {proposal.status === "failed" && proposal.error ? (
        <p className="mt-2 text-sm text-red-700" role="alert">Could not book: {proposal.error}</p>
      ) : null}
      {state.error ? (
        <p className="mt-2 text-sm text-red-700" role="alert">{state.error}</p>
      ) : null}
    </div>
  );
}
