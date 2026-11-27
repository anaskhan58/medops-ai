import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { BookingForm } from "@/app/(console)/appointments/new/booking-form";
import { Alert, Card, PageHeader, TableSkeleton, buttonClass, inputClass, labelClass } from "@/components/ui";
import { apiFetch } from "@/lib/api/client";
import { nullIfMissing } from "@/lib/api/errors";
import type { Availability, PatientOut, PatientPage, ProviderOut } from "@/lib/api/types";
import { SLOT_LENGTHS } from "@/lib/constants";
import { getCurrentUser } from "@/lib/dal";
import { defaultBookingDate, isIsoDate, isWeekend } from "@/lib/dates";
import { formatDayUtc, formatLongDate, fullName } from "@/lib/format";
import { firstParam, hrefWith, type SearchParams } from "@/lib/navigation";
import { canWrite } from "@/lib/roles";

export const metadata: Metadata = { title: "Book appointment" };

export default function BookAppointmentPage({ searchParams }: { searchParams: Promise<SearchParams> }) {
  return (
    <>
      <PageHeader
        title="Book appointment"
        description="Choose a clinician and day, then the patient, then a free slot. Clinic hours 09:00–17:00 UTC, Monday–Friday."
        action={<Link href="/appointments" className="text-sm text-teal-700 hover:underline">All appointments</Link>}
      />
      <Suspense fallback={<TableSkeleton rows={4} />}>
        <Booking searchParams={searchParams} />
      </Suspense>
    </>
  );
}

async function Booking({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  const user = await getCurrentUser();
  if (!canWrite(user.role)) {
    return <Alert tone="info">Your role ({user.role}) can view schedules but cannot book appointments.</Alert>;
  }

  const providerId = firstParam(params.provider_id) || undefined;
  const rawDate = firstParam(params.date);
  await connection(); // the default day depends on the current time: request-time only
  const date = isIsoDate(rawDate) ? rawDate : defaultBookingDate(new Date());
  const rawSlot = Number(firstParam(params.slot));
  const slotMinutes = (SLOT_LENGTHS as readonly number[]).includes(rawSlot) ? rawSlot : 30;
  const patientId = firstParam(params.patient_id) || undefined;
  const patientQuery = firstParam(params.patient_q)?.trim() ?? "";

  const [providers, patient, matches, availability] = await Promise.all([
    apiFetch<ProviderOut[]>("/providers"),
    patientId ? nullIfMissing(apiFetch<PatientOut>(`/patients/${encodeURIComponent(patientId)}`)) : null,
    !patientId && patientQuery
      ? apiFetch<PatientPage>("/patients", { query: { q: patientQuery, limit: 8 } })
      : null,
    providerId
      ? nullIfMissing(
          apiFetch<Availability>(`/providers/${encodeURIComponent(providerId)}/availability`, {
            query: { date, slot_minutes: slotMinutes },
          }),
        )
      : null,
  ]);
  const provider = providers.find((p) => p.id === providerId);
  const state = { provider_id: providerId, date, slot: slotMinutes, patient_id: patient?.id };

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[22rem_1fr]">
      <div className="space-y-6">
        <Card title="1 · Clinician and day">
          <form action="/appointments/new" method="get" className="space-y-4">
            {patient ? <input type="hidden" name="patient_id" value={patient.id} /> : null}
            <div>
              <label htmlFor="provider_id" className={labelClass}>Clinician</label>
              <select id="provider_id" name="provider_id" defaultValue={providerId ?? ""} required className={inputClass}>
                <option value="" disabled>Select a clinician…</option>
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.full_name} — {p.specialty}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="date" className={labelClass}>Day</label>
                <input id="date" name="date" type="date" required defaultValue={date} className={inputClass} />
              </div>
              <div>
                <label htmlFor="slot" className={labelClass}>Length</label>
                <select id="slot" name="slot" defaultValue={String(slotMinutes)} className={inputClass}>
                  {SLOT_LENGTHS.map((m) => (
                    <option key={m} value={m}>{m} min</option>
                  ))}
                </select>
              </div>
            </div>
            <button type="submit" className={`${buttonClass.secondary} w-full`}>Show availability</button>
          </form>
        </Card>

        <Card title="2 · Patient">
          {patient ? (
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="font-medium text-slate-900">{fullName(patient)}</p>
                <p className="text-sm text-slate-500">
                  <span className="font-mono text-xs">{patient.mrn}</span> · born {formatLongDate(patient.date_of_birth)}
                </p>
              </div>
              <Link href={hrefWith("/appointments/new", { ...state, patient_id: undefined })} className="text-sm text-teal-700 hover:underline">
                Change
              </Link>
            </div>
          ) : (
            <div className="space-y-3">
              <form action="/appointments/new" method="get" role="search" className="flex gap-2">
                {providerId ? <input type="hidden" name="provider_id" value={providerId} /> : null}
                <input type="hidden" name="date" value={date} />
                <input type="hidden" name="slot" value={slotMinutes} />
                <label htmlFor="patient_q" className="sr-only">Search patients</label>
                <input id="patient_q" name="patient_q" defaultValue={patientQuery} placeholder="Name or MRN…" className={inputClass} />
                <button type="submit" className={buttonClass.secondary}>Find</button>
              </form>
              {matches ? (
                matches.items.length ? (
                  <ul className="divide-y divide-slate-100 rounded-md border border-slate-200">
                    {matches.items.map((m) => (
                      <li key={m.id}>
                        <Link
                          href={hrefWith("/appointments/new", { ...state, patient_id: m.id })}
                          className="flex items-center justify-between px-3 py-2 text-sm hover:bg-slate-50"
                        >
                          <span>{fullName(m)}</span>
                          <span className="font-mono text-xs text-slate-400">{m.mrn}</span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-slate-500">No patients match “{patientQuery}”.</p>
                )
              ) : (
                <p className="text-sm text-slate-500">Search for the patient to book.</p>
              )}
            </div>
          )}
        </Card>
      </div>

      <Card title="3 · Time slot" subtitle={provider ? `${provider.full_name} · ${formatDayUtc(date)} · UTC` : undefined}>
        {!provider ? (
          <p className="text-sm text-slate-500">Choose a clinician and day to see free slots.</p>
        ) : isWeekend(date) ? (
          <Alert tone="info">The clinic is closed on weekends. Pick a weekday.</Alert>
        ) : !availability || availability.slots.length === 0 ? (
          <Alert tone="info">No free {slotMinutes}-minute slots left on {formatDayUtc(date)}. Try another day.</Alert>
        ) : !patient ? (
          <p className="text-sm text-slate-500">
            {availability.slots.length} free slots. Choose a patient to continue.
          </p>
        ) : (
          <BookingForm
            providerId={provider.id}
            providerName={provider.full_name}
            patientId={patient.id}
            patientName={fullName(patient)}
            slotMinutes={slotMinutes}
            slots={availability.slots}
          />
        )}
      </Card>
    </div>
  );
}
