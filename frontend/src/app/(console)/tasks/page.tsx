import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { RetryButton, RunAutomationButton } from "@/app/(console)/tasks/automation-controls";
import { TaskActions } from "@/app/(console)/tasks/task-actions";
import { Alert, Card, EmptyState, PageHeader, TableSkeleton, tableClass } from "@/components/ui";
import { PriorityBadge, TaskStatusBadge } from "@/components/workflow-badges";
import { apiFetch } from "@/lib/api/client";
import type { OutboxSummary, TaskOut } from "@/lib/api/types";
import { TASK_STATUSES } from "@/lib/constants";
import { getCurrentUser } from "@/lib/dal";
import { formatDateTimeUtc, humanize } from "@/lib/format";
import { firstParam, hrefWith, type SearchParams } from "@/lib/navigation";
import { canWrite, isAdmin } from "@/lib/roles";

export const metadata: Metadata = { title: "Tasks" };

const TABS = [
  { status: "open", label: "Open" },
  { status: "in_progress", label: "In progress" },
  { status: "done", label: "Done" },
  { status: "all", label: "All" },
] as const;

export default function TasksPage({ searchParams }: { searchParams: Promise<SearchParams> }) {
  return (
    <>
      <PageHeader
        title="Tasks"
        description="Work items created by automation rules (no-shows, short-notice bookings, document review, approved referrals)."
      />
      <Suspense fallback={<TableSkeleton rows={6} />}>
        <TasksContent searchParams={searchParams} />
      </Suspense>
    </>
  );
}

function taskLink(t: TaskOut): { href: string; label: string } | null {
  if (t.document_id) return { href: `/documents/${t.document_id}`, label: "Open document" };
  if (t.patient_id) return { href: hrefWith("/appointments", { patient_id: t.patient_id, from: "all" }), label: "Patient's appointments" };
  return null;
}

async function TasksContent({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const user = await getCurrentUser();
  if (!canWrite(user.role)) {
    return <Alert>Operational tasks are handled by operations staff and administrators.</Alert>;
  }
  const params = await searchParams;
  const requested = firstParam(params.status);
  const status = requested === "all" ? "all" : TASK_STATUSES.includes(requested as never) ? requested! : "open";
  const tasks = await apiFetch<TaskOut[]>("/tasks", {
    query: { status: status === "all" ? undefined : status, limit: 200 },
  });
  await connection(); // "overdue" depends on the current time
  const now = new Date();

  return (
    <div className="space-y-6">
      <nav aria-label="Task status" className="flex flex-wrap gap-1">
        {TABS.map((t) => (
          <Link
            key={t.status}
            href={hrefWith("/tasks", { status: t.status === "open" ? undefined : t.status })}
            aria-current={t.status === status ? "page" : undefined}
            className={`rounded-md px-3 py-1.5 text-sm font-medium ${
              t.status === status ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            {t.label}
          </Link>
        ))}
      </nav>

      {tasks.length === 0 ? (
        <EmptyState title="No tasks here" hint="Tasks appear after the automation worker processes events." />
      ) : (
        <div className={tableClass.wrapper}>
          <table className={tableClass.table}>
            <thead>
              <tr>
                <th scope="col" className={tableClass.th}>Priority</th>
                <th scope="col" className={tableClass.th}>Task</th>
                <th scope="col" className={tableClass.th}>Due (UTC)</th>
                <th scope="col" className={tableClass.th}>Owner</th>
                <th scope="col" className={tableClass.th}>Status</th>
                <th scope="col" className={tableClass.th}>Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {tasks.map((t) => {
                const link = taskLink(t);
                const overdue = t.due_at && ["open", "in_progress"].includes(t.status) && new Date(t.due_at) < now;
                return (
                  <tr key={t.id} className="hover:bg-slate-50">
                    <td className={tableClass.td}><PriorityBadge priority={t.priority} /></td>
                    <td className={`${tableClass.td} whitespace-normal`}>
                      <span className="font-medium text-slate-900">{t.title}</span>
                      <span className="block text-xs text-slate-500">
                        {humanize(t.kind)} · {t.details}{" "}
                        {link ? (
                          <Link href={link.href} className="text-teal-700 hover:underline">{link.label}</Link>
                        ) : null}
                      </span>
                    </td>
                    <td className={tableClass.td}>
                      {t.due_at ? formatDateTimeUtc(t.due_at) : "—"}
                      {overdue ? <span className="ml-1 text-xs font-medium text-red-700">overdue</span> : null}
                    </td>
                    <td className={tableClass.td}>{t.assignee_id ? (t.assignee_id === user.id ? "You" : "Assigned") : "—"}</td>
                    <td className={tableClass.td}><TaskStatusBadge status={t.status} /></td>
                    <td className={tableClass.td}>
                      {["open", "in_progress"].includes(t.status) ? (
                        <TaskActions id={t.id} status={t.status} mine={t.assignee_id === user.id} />
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {isAdmin(user.role) ? <AutomationPanel /> : null}
    </div>
  );
}

async function AutomationPanel() {
  const outbox = await apiFetch<OutboxSummary>("/automation/outbox", { query: { limit: 15 } });
  return (
    <Card
      title="Automation outbox (admin)"
      subtitle="Events are written in the same transaction as the change that caused them; the worker delivers them at least once, and rules make the effects idempotent."
    >
      <div className="mb-4 flex flex-wrap items-center gap-4 text-sm">
        {Object.entries(outbox.counts).map(([s, n]) => (
          <span key={s}>
            {humanize(s)}: <strong className="tabular-nums">{n}</strong>
          </span>
        ))}
        <RunAutomationButton />
      </div>
      {outbox.events.length === 0 ? (
        <p className="text-sm text-slate-500">No events yet.</p>
      ) : (
        <div className={tableClass.wrapper}>
          <table className={tableClass.table}>
            <thead>
              <tr>
                <th scope="col" className={tableClass.th}>Event</th>
                <th scope="col" className={tableClass.th}>Occurred (UTC)</th>
                <th scope="col" className={tableClass.th}>Status</th>
                <th scope="col" className={tableClass.th}>Attempts</th>
                <th scope="col" className={tableClass.th}>Last error</th>
                <th scope="col" className={tableClass.th}></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {outbox.events.map((e) => (
                <tr key={e.id}>
                  <td className={tableClass.td}><span className="font-mono text-xs">{e.name}</span></td>
                  <td className={tableClass.td}>{formatDateTimeUtc(e.occurred_at)}</td>
                  <td className={tableClass.td}>{e.status}</td>
                  <td className={`${tableClass.td} tabular-nums`}>{e.attempts}</td>
                  <td className={`${tableClass.td} max-w-xs truncate`} title={e.last_error ?? undefined}>{e.last_error ?? "—"}</td>
                  <td className={tableClass.td}>{e.status === "failed" ? <RetryButton id={e.id} /> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
