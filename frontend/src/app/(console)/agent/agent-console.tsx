"use client";

import { useActionState, useRef, useState, useTransition } from "react";

import { ProposalCard } from "@/app/(console)/agent/proposal-card";
import { sendAgentMessage, type AgentChatState } from "@/app/actions/agents";
import { AgentReply } from "@/components/agent-turn";
import { Alert, buttonClass, inputClass } from "@/components/ui";

const EXAMPLES = [
  "Is Dr Rao free tomorrow?",
  "Book Maya Okafor with Dr Rao tomorrow at 2pm",
  "What's the no-show rate over the last 30 days?",
  "Who is the busiest clinician this week?",
  "How much notice do I need to give to cancel an appointment?",
];

export function AgentConsole() {
  const [state, formAction, pending] = useActionState<AgentChatState, FormData>(sendAgentMessage, { turns: [] });
  const [draft, setDraft] = useState("");
  const [, startTransition] = useTransition();
  const formRef = useRef<HTMLFormElement>(null);

  /** One-click follow-ups (choose a patient, a slot, a day...) are just new messages. */
  function send(message: string) {
    const data = new FormData();
    data.set("message", message);
    startTransition(() => formAction(data));
  }

  return (
    <div className="space-y-5">
      <ol className="space-y-5" aria-label="Conversation">
        {state.turns.map((turn) => (
          <li key={turn.id} className="space-y-2">
            <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-slate-900 px-3 py-2 text-sm text-white">
              {turn.message}
            </p>
            {turn.response ? (
              <AgentReply
                response={turn.response}
                onOption={send}
                disabled={pending}
                renderProposal={(proposal) => <ProposalCard initial={proposal} />}
              />
            ) : (
              <Alert tone="error">{turn.error ?? "No response."}</Alert>
            )}
          </li>
        ))}
      </ol>
      {state.turns.length === 0 ? (
        <p className="text-sm text-slate-500">
          Ask to check availability, book an appointment (you confirm before anything is booked),
          see clinic metrics, or ask a policy question.
        </p>
      ) : null}

      <form
        ref={formRef}
        action={(data) => {
          formAction(data);
          setDraft("");
        }}
        className="space-y-3 border-t border-slate-100 pt-4"
      >
        <label htmlFor="agent-message" className="sr-only">Message</label>
        <textarea
          id="agent-message"
          name="message"
          rows={2}
          maxLength={500}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              formRef.current?.requestSubmit();
            }
          }}
          placeholder="e.g. Book Liam Okafor with Dr Huang on Monday at 10:30"
          className={inputClass}
        />
        <div className="flex flex-wrap items-center gap-2">
          <button type="submit" disabled={pending || draft.trim().length < 2} className={buttonClass.primary}>
            {pending ? "Working…" : "Send"}
          </button>
          {pending ? (
            <span className="text-xs text-slate-500">Requests that need the local model can take 10–30 s.</span>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-2" aria-label="Example requests">
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => setDraft(example)}
              className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs text-slate-600 hover:border-teal-600 hover:text-teal-800"
            >
              {example}
            </button>
          ))}
        </div>
      </form>
    </div>
  );
}
