import type { Metadata } from "next";
import { Suspense } from "react";

import { KpiCard, UpcomingBars, UtilizationList } from "@/components/dashboard";
import { StatusBadge } from "@/components/status-badge";
import { Card, PageHeader, Skeleton } from "@/components/ui";
import { apiFetch } from "@/lib/api/client";
import type { AppointmentStatus, DashboardSummary } from "@/lib/api/types";
import { formatDateTimeUtc, formatPercent } from "@/lib/format";

export const metadata: Metadata = { title: "Dashboard" };

export default function DashboardPage() {
  return (
    <>
      <PageHeader title="Operations dashboard" description="Clinic activity at a glance. All times UTC." />
      <Suspense fallback={<DashboardSkeleton />}>
        <DashboardContent />
      </Suspense>
    </>
  );
}

async function DashboardContent() {
  const s = await apiFetch<DashboardSummary>("/dashboard/summary");
  const todayTotal = s.today.scheduled + s.today.completed + s.today.no_show + s.today.cancelled;
  const statuses: AppointmentStatus[] = ["scheduled", "completed", "no_show", "cancelled"];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <KpiCard label="Patients" value={s.total_patients} detail="registered (synthetic)" />
        <KpiCard label="Active clinicians" value={s.active_providers} />
        <KpiCard
          label="Appointments today"
          value={todayTotal}
          detail={`${s.today.scheduled} still scheduled`}
        />
        <KpiCard
          label="No-show rate"
          value={formatPercent(s.last_30d.no_show_rate)}
          detail="last 30 days · no-shows ÷ (completed + no-shows)"
        />
        <KpiCard
          label="Cancellation rate"
          value={formatPercent(s.last_30d.cancellation_rate)}
          detail="last 30 days · cancelled ÷ all"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="Next 7 days" subtitle="Scheduled appointments per day" className="lg:col-span-1">
          <UpcomingBars days={s.upcoming_7d} />
        </Card>
        <Card
          title="Clinician utilization"
          subtitle="Booked ÷ available clinic hours, next 7 days"
          className="lg:col-span-1"
        >
          {s.provider_utilization_7d.length ? (
            <UtilizationList rows={s.provider_utilization_7d} />
          ) : (
            <p className="text-sm text-slate-500">No active clinicians.</p>
          )}
        </Card>
        <Card title="Today by status" subtitle="UTC calendar day" className="lg:col-span-1">
          <ul className="space-y-3">
            {statuses.map((status) => (
              <li key={status} className="flex items-center justify-between">
                <StatusBadge status={status} />
                <span className="text-lg font-semibold tabular-nums">{s.today[status]}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <p className="text-xs text-slate-400">Generated {formatDateTimeUtc(s.generated_at)} UTC</p>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading dashboard">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-28" />
        ))}
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Skeleton className="h-72" />
        <Skeleton className="h-72" />
        <Skeleton className="h-72" />
      </div>
    </div>
  );
}
