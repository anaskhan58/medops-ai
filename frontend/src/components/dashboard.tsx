import type { DailyCount, ProviderUtilization } from "@/lib/api/types";
import { formatDayUtc, formatHours, formatPercent } from "@/lib/format";

export function KpiCard({
  label,
  value,
  detail,
}: {
  label: string;
  value: string | number;
  detail?: string;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-2 text-3xl font-semibold tabular-nums text-slate-900">{value}</p>
      {detail ? <p className="mt-1 text-xs text-slate-500">{detail}</p> : null}
    </div>
  );
}

/** Horizontal bars: scheduled appointments per day. Width is relative to the busiest day. */
export function UpcomingBars({ days }: { days: DailyCount[] }) {
  const max = Math.max(1, ...days.map((d) => d.scheduled));
  return (
    <ul className="space-y-2.5" aria-label="Scheduled appointments per day">
      {days.map((d) => {
        const pct = Math.round((d.scheduled / max) * 100);
        return (
          <li key={d.date} className="grid grid-cols-[6.5rem_1fr_2.5rem] items-center gap-3 text-sm">
            <span className="text-slate-600">{formatDayUtc(d.date)}</span>
            <span className="h-2.5 overflow-hidden rounded-full bg-slate-100">
              <span
                data-testid="bar"
                className="block h-full rounded-full bg-teal-600"
                style={{ width: `${pct}%` }}
              />
            </span>
            <span className="text-right tabular-nums text-slate-900">{d.scheduled}</span>
          </li>
        );
      })}
    </ul>
  );
}

/** Clinician utilization, busiest first. */
export function UtilizationList({ rows }: { rows: ProviderUtilization[] }) {
  const sorted = [...rows].sort((a, b) => b.utilization - a.utilization);
  return (
    <ul className="divide-y divide-slate-100">
      {sorted.map((r) => (
        <li key={r.provider_id} className="py-2.5">
          <div className="flex items-baseline justify-between gap-4 text-sm">
            <span className="truncate text-slate-700">{r.full_name}</span>
            <span className="shrink-0 tabular-nums text-slate-900">
              {formatPercent(r.utilization)}{" "}
              <span className="text-xs text-slate-400">
                ({formatHours(r.booked_minutes)} / {formatHours(r.capacity_minutes)})
              </span>
            </span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-indigo-500"
              style={{ width: `${Math.min(100, r.utilization * 100)}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}
