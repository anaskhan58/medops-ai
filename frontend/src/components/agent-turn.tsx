import type { ReactNode } from "react";

import type { AgentProposal, AgentResponse } from "@/lib/api/types";

const STATUS_TONE: Record<AgentResponse["status"], string> = {
  answered: "border-slate-200 bg-white",
  needs_confirmation: "border-teal-300 bg-teal-50/50",
  needs_clarification: "border-sky-200 bg-sky-50/60",
  refused: "border-amber-300 bg-amber-50",
  no_answer: "border-slate-200 bg-slate-50",
};

const INTENT_LABEL: Record<AgentResponse["intent"], string> = {
  book: "Scheduling agent · booking",
  availability: "Scheduling agent · availability",
  analytics: "Analytics agent",
  knowledge: "Knowledge agent",
  unsupported: "Supervisor",
  refused: "Safety guardrail",
};

/**
 * Presentational view of one agent reply. Interactive pieces are injected so this
 * component has no server dependencies (and is unit-testable):
 *  - onOption: send a suggested follow-up message
 *  - renderProposal: the confirm/reject controls for a pending proposal
 */
export function AgentReply({
  response,
  onOption,
  renderProposal,
  disabled = false,
}: {
  response: AgentResponse;
  onOption: (message: string) => void;
  renderProposal: (proposal: AgentProposal) => ReactNode;
  disabled?: boolean;
}) {
  return (
    <div className={`rounded-lg border p-4 shadow-sm ${STATUS_TONE[response.status]}`}>
      <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">
        {INTENT_LABEL[response.intent]}
      </p>
      <p className="whitespace-pre-line text-sm leading-6 text-slate-800">{response.reply}</p>

      {response.proposal ? <div className="mt-3">{renderProposal(response.proposal)}</div> : null}

      {response.options.length ? (
        <div className="mt-3 flex flex-wrap gap-2" aria-label="Suggested follow-ups">
          {response.options.map((option) => (
            <button
              key={option.message}
              type="button"
              disabled={disabled}
              onClick={() => onOption(option.message)}
              className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs text-slate-700 hover:border-teal-600 hover:text-teal-800 disabled:opacity-50"
            >
              {option.label}
            </button>
          ))}
        </div>
      ) : null}

      {response.table ? (
        <div className="mt-3 overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead>
              <tr>
                {response.table.columns.map((c) => (
                  <th key={c} className="border-b border-slate-200 px-3 py-1.5 text-left text-xs font-semibold text-slate-500">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {response.table.rows.map((row, i) => (
                <tr key={i}>
                  {row.map((cell, j) => (
                    <td key={j} className="border-b border-slate-100 px-3 py-1.5 tabular-nums text-slate-700">
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {response.sources.length ? (
        <ul className="mt-3 space-y-1 text-xs text-slate-600" aria-label="Sources">
          {response.sources
            .filter((s) => s.cited)
            .map((s) => (
              <li key={s.n}>
                <span className="font-semibold text-teal-700">[{s.n}]</span> {s.heading}
              </li>
            ))}
        </ul>
      ) : null}

      <details className="mt-3 text-xs text-slate-500">
        <summary className="cursor-pointer select-none">
          Trace · {response.route_source} routing · {response.llm_calls} model call
          {response.llm_calls === 1 ? "" : "s"} · {response.latency_ms} ms
        </summary>
        <ol className="mt-2 space-y-1 border-l border-slate-200 pl-3">
          {response.trace.map((t, i) => (
            <li key={i}>
              <span className="font-mono text-slate-700">{t.node}</span> ({t.duration_ms} ms): {t.detail}
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}
