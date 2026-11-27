import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { StatusActions } from "@/app/(console)/appointments/status-actions";
import { Pagination } from "@/components/pagination";
import { STATUS_LABEL, StatusBadge } from "@/components/status-badge";
import {
  Alert,
  EmptyState,
  PageHeader,
  TableSkeleton,
  buttonClass,
  inputClass,
  labelClass,
  tableClass,
} from "@/components/ui";
import { apiFetch } from "@/lib/api/client";
import { nullIfMissing } from "@/lib/api/errors";
import type { AppointmentOut, AppointmentPage, PatientOut, ProviderOut } from "@/lib/api/types";
import { APPOINTMENT_STATUSES, PAGE_SIZE } from "@/lib/constants";
import { getCurrentUser } from "@/lib/dal";
import { isIsoDate, startOfDayUtc, toIsoDate } from "@/lib/dates";
import { formatDateTimeUtc, formatDayUtc, formatTimeUtc, fullName, humanize } from "@/lib/format";
import { firstParam, hrefWith, pageFromParam, type SearchParams } from "@/lib/navigation";
import { canWrite } from "@/lib/roles";

export const metadata: Metadata = { title: "Appointments" };

export default function AppointmentsPage({ searchParams }: { searchParams: Promise<SearchParams> }) {
  return (
    <>
      <PageHeader
        title="Appointments"
        description="Filter, review and update appointment status. All times UTC."
        action={
          <Link href="/appointments/new" className={buttonClass.primary}>
            Book appointment
          </Link>
        }
      />
      <Suspense fallback={<TableSkeleton rows={8} />}>
        <AppointmentsContent searchParams={searchParams} />
      </Suspense>
    </>
  );
}

async function AppointmentsContent({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  const status = firstParam(params.status);
  const providerId = firstParam(params.provider_id);
  const patientId = firstParam(params.patient_id);
  const bookedId = firstParam(params.booked);
  const fromParam = firstParam(params.from);
  // "Today" must be computed per request, never baked into the prerendered shell.
  await connection();
  // Default view: from today onwards. "all" removes the date filter (used from patient pages).
  const from = fromParam === "all" ? undefined : isIsoDate(fromParam) ? fromParam : toIsoDate(new Date());
  const page = pageFromParam(params.page);

  const [data, providers, user, patient, booked] = await Promise.all([
    apiFetch<AppointmentPage>("/appointments", {
      query: {
        status: APPOINTMENT_STATUSES.includes(status as never) ? status : undefined,
        provider_id: providerId,
        patient_id: patientId,
        start_from: from ? startOfDayUtc(from) : undefined,
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
      },
    }),
    apiFetch<ProviderOut[]>("/providers"),
    getCurrentUser(),
    patientId ? nullIfMissing(apiFetch<PatientOut>(`/patients/${encodeURIComponent(patientId)}`)) : null,
    bookedId ? nullIfMissing(apiFetch<AppointmentOut>(`/appointments/${encodeURIComponent(bookedId)}`)) : null,
  ]);
  const writer = canWrite(user.role);
  const filterParams = {
    status,
    provider_id: providerId,
    patient_id: patientId,
    from: fromParam === "all" ? "all" : from,
  };

  return (
    <div className="space-y-4">
      {booked ? (
        <Alert tone="success">
          Booked <strong>{fullName(booked.patient)}</strong> with {booked.provider.full_name} on{" "}
          {formatDateTimeUtc(booked.start_at)} UTC.
        </Alert>
      ) : null}

      {patient ? (
        <div className="flex items-center gap-3 text-sm text-slate-600">
          <span>
            Showing appointments for <strong className="text-slate-900">{fullName(patient)}</strong>{" "}
            <span className="font-mono text-xs">({patient.mrn})</span>
          </span>
          <Link href={hrefWith("/appointments", { ...filterParams, patient_id: undefined })} className="text-teal-700 hover:underline">
            Clear
          </Link>
        </div>
      ) : null}

      <form action="/appointments" method="get" className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        {patientId ? <input type="hidden" name="patient_id" value={patientId} /> : null}
        <div>
          <label htmlFor="status" className={labelClass}>Status</label>
          <select id="status" name="status" defaultValue={status ?? ""} className={inputClass}>
            <option value="">All statuses</option>
            {APPOINTMENT_STATUSES.map((s) => (
              <option key={s} value={s}>{STATUS_LABEL[s]}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="provider_id" className={labelClass}>Clinician</label>
          <select id="provider_id" name="provider_id" defaultValue={providerId ?? ""} className={inputClass}>
            <option value="">All clinicians</option>
            {providers.map((p) => (
              <option key={p.id} value={p.id}>{p.full_name}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="from" className={labelClass}>From date</label>
          <input id="from" name="from" type="date" defaultValue={from ?? ""} className={inputClass} />
        </div>
        <button type="submit" className={buttonClass.secondary}>Apply</button>
        <Link href="/appointments" className="pb-2 text-sm text-slate-500 hover:underline">Reset</Link>
      </form>

      {data.items.length === 0 ? (
        <EmptyState title="No appointments match these filters" hint="Try another date or clinician." />
      ) : (
        <div className={tableClass.wrapper}>
          <table className={tableClass.table}>
            <thead>
              <tr>
                <th scope="col" className={tableClass.th}>When (UTC)</th>
                <th scope="col" className={tableClass.th}>Patient</th>
                <th scope="col" className={tableClass.th}>Clinician</th>
                <th scope="col" className={tableClass.th}>Visit</th>
                <th scope="col" className={tableClass.th}>Status</th>
                {writer ? <th scope="col" className={tableClass.th}>Update</th> : null}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((a) => (
                <tr key={a.id} className={a.id === bookedId ? "bg-emerald-50/60" : "hover:bg-slate-50"}>
                  <td className={tableClass.td}>
                    <span className="font-medium text-slate-900">{formatDayUtc(a.start_at)}</span>{" "}
                    <span className="tabular-nums">{formatTimeUtc(a.start_at)}–{formatTimeUtc(a.end_at)}</span>
                  </td>
                  <td className={tableClass.td}>
                    {fullName(a.patient)} <span className="font-mono text-xs text-slate-400">{a.patient.mrn}</span>
                  </td>
                  <td className={tableClass.td}>{a.provider.full_name}</td>
                  <td className={tableClass.td}>{humanize(a.visit_type)}</td>
                  <td className={tableClass.td}><StatusBadge status={a.status} /></td>
                  {writer ? (
                    <td className={tableClass.td}>
                      {a.status === "scheduled" ? <StatusActions appointmentId={a.id} /> : <span className="text-xs text-slate-400">—</span>}
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Pagination path="/appointments" params={filterParams} page={page} pageSize={PAGE_SIZE} total={data.total} />
    </div>
  );
}
