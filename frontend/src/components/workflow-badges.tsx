import type { DocumentStatus, TaskStatus } from "@/lib/api/types";

const pill = "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset";

const CONFIDENCE: Record<string, string> = {
  high: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  medium: "bg-amber-50 text-amber-800 ring-amber-600/30",
  low: "bg-red-50 text-red-700 ring-red-600/20",
};

/**
 * A validation checklist outcome, NOT a probability: the title says so on hover, and the
 * document page lists the reasons. Unknown values render neutrally rather than crashing.
 */
export function ConfidenceBadge({ level }: { level: string }) {
  return (
    <span
      className={`${pill} ${CONFIDENCE[level] ?? "bg-slate-100 text-slate-600 ring-slate-500/20"}`}
      title="Validation-based indicator (which checks passed), not a calibrated probability"
    >
      {level} confidence
    </span>
  );
}

const DOC_STATUS: Record<DocumentStatus, [string, string]> = {
  needs_review: ["Needs review", "bg-sky-50 text-sky-700 ring-sky-600/20"],
  approved: ["Approved", "bg-emerald-50 text-emerald-700 ring-emerald-600/20"],
  rejected: ["Rejected", "bg-slate-100 text-slate-600 ring-slate-500/20"],
};

export function DocumentStatusBadge({ status }: { status: DocumentStatus }) {
  const [label, tone] = DOC_STATUS[status];
  return <span className={`${pill} ${tone}`}>{label}</span>;
}

const TASK_STATUS: Record<TaskStatus, [string, string]> = {
  open: ["Open", "bg-sky-50 text-sky-700 ring-sky-600/20"],
  in_progress: ["In progress", "bg-violet-50 text-violet-700 ring-violet-600/20"],
  done: ["Done", "bg-emerald-50 text-emerald-700 ring-emerald-600/20"],
  cancelled: ["Cancelled", "bg-slate-100 text-slate-600 ring-slate-500/20"],
};

export function TaskStatusBadge({ status }: { status: TaskStatus }) {
  const [label, tone] = TASK_STATUS[status];
  return <span className={`${pill} ${tone}`}>{label}</span>;
}

export function PriorityBadge({ priority }: { priority: string }) {
  if (priority !== "high") return <span className="text-xs text-slate-500">{priority}</span>;
  return <span className={`${pill} bg-red-50 text-red-700 ring-red-600/20`}>high</span>;
}

const SOURCE: Record<string, string> = {
  rules: "bg-slate-100 text-slate-700 ring-slate-500/20",
  llm: "bg-violet-50 text-violet-700 ring-violet-600/20",
  reviewer: "bg-teal-50 text-teal-800 ring-teal-600/20",
};

/** Where a field value came from: deterministic rules, the language model, or a person. */
export function SourceBadge({ source }: { source: string }) {
  return (
    <span className={`${pill} ${SOURCE[source] ?? SOURCE.rules}`}>{source === "llm" ? "model" : source}</span>
  );
}
