import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Pagination } from "@/components/pagination";
import { Alert, EmptyState, PageHeader, TableSkeleton, buttonClass, inputClass, tableClass } from "@/components/ui";
import { apiFetch } from "@/lib/api/client";
import type { PatientPage } from "@/lib/api/types";
import { PAGE_SIZE } from "@/lib/constants";
import { getCurrentUser } from "@/lib/dal";
import { formatLongDate, fullName } from "@/lib/format";
import { firstParam, hrefWith, pageFromParam, type SearchParams } from "@/lib/navigation";
import { canWrite } from "@/lib/roles";

export const metadata: Metadata = { title: "Patients" };

export default function PatientsPage({ searchParams }: { searchParams: Promise<SearchParams> }) {
  return (
    <>
      <PageHeader
        title="Patients"
        description="Synthetic administrative records. Search by name or MRN."
        action={
          <Suspense fallback={null}>
            <NewPatientButton />
          </Suspense>
        }
      />
      <Suspense fallback={<TableSkeleton />}>
        <PatientsTable searchParams={searchParams} />
      </Suspense>
    </>
  );
}

async function NewPatientButton() {
  const user = await getCurrentUser();
  if (!canWrite(user.role)) return null;
  return (
    <Link href="/patients/new" className={buttonClass.primary}>
      Register patient
    </Link>
  );
}

async function PatientsTable({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  const q = firstParam(params.q)?.trim() ?? "";
  const page = pageFromParam(params.page);
  const created = firstParam(params.created);

  const [data, user] = await Promise.all([
    apiFetch<PatientPage>("/patients", {
      query: { q, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE },
    }),
    getCurrentUser(),
  ]);
  const writer = canWrite(user.role);

  return (
    <div className="space-y-4">
      {created ? <Alert tone="success">Patient {created} registered.</Alert> : null}

      {/* Plain GET form: works without JavaScript, and the result is a shareable URL. */}
      <form action="/patients" method="get" role="search" className="flex max-w-md gap-2">
        <label htmlFor="q" className="sr-only">
          Search patients
        </label>
        <input id="q" name="q" defaultValue={q} placeholder="Name or MRN…" className={inputClass} />
        <button type="submit" className={buttonClass.secondary}>
          Search
        </button>
      </form>

      {data.items.length === 0 ? (
        <EmptyState
          title={q ? `No patients match “${q}”` : "No patients yet"}
          hint={q ? <Link href="/patients" className="text-teal-700 underline">Clear search</Link> : null}
        />
      ) : (
        <div className={tableClass.wrapper}>
          <table className={tableClass.table}>
            <thead>
              <tr>
                <th scope="col" className={tableClass.th}>MRN</th>
                <th scope="col" className={tableClass.th}>Name</th>
                <th scope="col" className={tableClass.th}>Date of birth</th>
                <th scope="col" className={tableClass.th}>Phone</th>
                <th scope="col" className={tableClass.th}>Email</th>
                <th scope="col" className={tableClass.th}><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50">
                  <td className={`${tableClass.td} font-mono text-xs`}>{p.mrn}</td>
                  <td className={`${tableClass.td} font-medium text-slate-900`}>{fullName(p)}</td>
                  <td className={tableClass.td}>{formatLongDate(p.date_of_birth)}</td>
                  <td className={tableClass.td}>{p.phone ?? "—"}</td>
                  <td className={tableClass.td}>{p.email ?? "—"}</td>
                  <td className={`${tableClass.td} space-x-3 text-right`}>
                    <Link href={hrefWith("/appointments", { patient_id: p.id, from: "all" })} className="text-teal-700 hover:underline">
                      Appointments
                    </Link>
                    {writer ? (
                      <Link href={hrefWith("/appointments/new", { patient_id: p.id })} className="text-teal-700 hover:underline">
                        Book
                      </Link>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Pagination path="/patients" params={{ q: q || undefined }} page={page} pageSize={PAGE_SIZE} total={data.total} />
    </div>
  );
}
