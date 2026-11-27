import type { AskResponse } from "@/lib/api/types";
import { splitCitations } from "@/lib/citations";

const STATUS_STYLE: Record<AskResponse["status"], { label: string; box: string }> = {
  answered: { label: "Answer", box: "border-slate-200 bg-white" },
  no_answer: { label: "Not in the documents", box: "border-sky-200 bg-sky-50" },
  refused_clinical: { label: "Outside this assistant's scope", box: "border-amber-300 bg-amber-50" },
  refused_emergency: { label: "Emergency", box: "border-red-300 bg-red-50" },
};

/** Presentational: answer with clickable [n] citations + the passages it was based on. */
export function AssistantAnswer({ result }: { result: AskResponse }) {
  const style = STATUS_STYLE[result.status];
  return (
    <div className="space-y-4">
      <div className={`rounded-lg border p-5 shadow-sm ${style.box}`} role={result.status === "refused_emergency" ? "alert" : undefined}>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold text-slate-900">{style.label}</h2>
          {result.status === "answered" && !result.grounded ? (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
              No citations — verify against the sources
            </span>
          ) : null}
        </div>
        <p className="text-sm leading-6 text-slate-800">
          {splitCitations(result.answer).map((part, i) =>
            part.kind === "text" ? (
              <span key={i}>{part.text}</span>
            ) : (
              <a
                key={i}
                href={`#source-${part.n}`}
                className="mx-0.5 rounded bg-teal-50 px-1 text-xs font-semibold text-teal-800 ring-1 ring-teal-600/20 hover:bg-teal-100"
                aria-label={`Source ${part.n}`}
              >
                {part.n}
              </a>
            ),
          )}
        </p>
        <p className="mt-3 text-xs text-slate-500">
          {result.model ? `Model ${result.model} · ` : "No model was called · "}
          {result.latency_ms} ms
          {result.retrieval_top_score !== null && result.retrieval_top_score !== undefined
            ? ` · best match ${result.retrieval_top_score.toFixed(2)} (threshold ${result.min_score?.toFixed(2)})`
            : ""}
        </p>
      </div>

      {result.sources.length ? (
        <section aria-label="Sources">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Sources</h3>
          <ol className="space-y-2">
            {result.sources.map((s) => (
              <li
                key={s.n}
                id={`source-${s.n}`}
                className={`rounded-md border p-3 text-sm ${s.cited ? "border-teal-300 bg-white" : "border-slate-200 bg-slate-50"}`}
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="font-medium text-slate-900">
                    <span className="mr-1.5 text-teal-700">[{s.n}]</span>
                    {s.heading}
                  </p>
                  <span className="text-xs tabular-nums text-slate-500">
                    {s.cited ? "cited · " : ""}similarity {s.score.toFixed(2)}
                  </span>
                </div>
                <p className="mt-1 text-slate-600">{s.snippet}</p>
              </li>
            ))}
          </ol>
        </section>
      ) : null}
    </div>
  );
}
