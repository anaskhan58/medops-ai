import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { RejectForm } from "@/app/(console)/documents/[id]/reject-form";
import { ReviewForm } from "@/app/(console)/documents/[id]/review-form";
import { Alert, Card, Skeleton, tableClass } from "@/components/ui";
import { ConfidenceBadge, DocumentStatusBadge, SourceBadge } from "@/components/workflow-badges";
import { apiFetch } from "@/lib/api/client";
import { nullIfMissing } from "@/lib/api/errors";
import type { IntakeDocument } from "@/lib/api/types";
import { getCurrentUser } from "@/lib/dal";
import { formatDateTimeUtc, formatLongDate, fullName, humanize } from "@/lib/format";
import { canWrite } from "@/lib/roles";
import { fieldLabel } from "@/lib/workflow";

export const metadata: Metadata = { title: "Review document" };

const MATCH_LABEL: Record<string, string> = {
  "mrn+dob": "MRN and date of birth agree with the record",
  mrn: "MRN found; no date of birth to cross-check",
  "name+dob": "No MRN; exactly one patient with this name and date of birth",
  conflict: "MRN found but the name or date of birth disagrees",
  ambiguous: "Several patients match",
  none: "No patient identified (never matched on a name alone)",
};

export default function DocumentPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <>
      <Link href="/documents" className="text-sm text-teal-700 hover:underline">
        ← All documents
      </Link>
      <Suspense fallback={<Skeleton className="mt-4 h-96" />}>
        <DocumentContent params={params} />
      </Suspense>
    </>
  );
}

async function DocumentContent({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [doc, user] = await Promise.all([
    nullIfMissing(apiFetch<IntakeDocument>(`/documents/${encodeURIComponent(id)}`)),
    getCurrentUser(),
  ]);
  if (!doc) notFound();
  const reviewable = doc.status === "needs_review" && canWrite(user.role);
  const fieldEntries = Object.entries(doc.fields);

  return (
    <div className="mt-4 space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{doc.filename}</h1>
        <DocumentStatusBadge status={doc.status} />
        <ConfidenceBadge level={doc.confidence} />
      </div>
      <p className="text-sm text-slate-500">
        Received {formatDateTimeUtc(doc.created_at)} UTC · type <strong>{humanize(doc.doc_type)}</strong> (classified by{" "}
        {doc.classified_by === "llm" ? "the language model" : doc.classified_by === "rules" ? "rules" : "nobody - not recognised"}) ·{" "}
        {doc.llm_calls} model call{doc.llm_calls === 1 ? "" : "s"}
      </p>

      {doc.status !== "needs_review" ? (
        <Alert tone={doc.status === "approved" ? "success" : "info"}>
          {doc.status === "approved" ? "Approved" : "Rejected"}
          {doc.reviewed_at ? ` on ${formatDateTimeUtc(doc.reviewed_at)} UTC` : ""}
          {doc.review_note ? ` - "${doc.review_note}"` : ""}.
        </Alert>
      ) : null}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card title="Document text" subtitle="Treated as data: instructions inside it are never followed.">
          <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap break-words rounded bg-slate-50 p-3 font-mono text-xs text-slate-800">
            {doc.text}
          </pre>
        </Card>

        <div className="space-y-6">
          <Card title="Why this indicator" subtitle="A checklist of validation results - not a calibrated probability.">
            <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
              {doc.confidence_reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </Card>

          <Card title="Extracted fields">
            {fieldEntries.length === 0 ? (
              <p className="text-sm text-slate-500">Nothing extracted.</p>
            ) : (
              <div className={tableClass.wrapper}>
                <table className={tableClass.table}>
                  <thead>
                    <tr>
                      <th scope="col" className={tableClass.th}>Field</th>
                      <th scope="col" className={tableClass.th}>Value</th>
                      <th scope="col" className={tableClass.th}>Source</th>
                      <th scope="col" className={tableClass.th}>Check</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {fieldEntries.map(([name, f]) => (
                      <tr key={name}>
                        <td className={tableClass.td}>{fieldLabel(name)}</td>
                        <td className={`${tableClass.td} whitespace-normal`}>
                          {f.value ?? <span className="text-slate-400">—</span>}
                          {f.raw && f.raw !== f.value ? (
                            <span className="block text-xs text-slate-400">as written: {f.raw}</span>
                          ) : null}
                        </td>
                        <td className={tableClass.td}><SourceBadge source={f.source} /></td>
                        <td className={`${tableClass.td} whitespace-normal`}>
                          {f.valid ? (
                            <span className="text-emerald-700">valid{f.note ? ` (${f.note})` : ""}</span>
                          ) : (
                            <span className="text-red-700">{f.note ?? "invalid"}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card title="Patient match" subtitle={MATCH_LABEL[doc.match_method] ?? doc.match_method}>
            {doc.patient ? (
              <p className="text-sm text-slate-700">
                <strong>{fullName(doc.patient)}</strong> <span className="font-mono text-xs">{doc.patient.mrn}</span> · born{" "}
                {formatLongDate(doc.patient.date_of_birth)}
              </p>
            ) : doc.candidates.length > 0 ? (
              <ul className="space-y-1 text-sm text-slate-700">
                {doc.candidates.map((c) => (
                  <li key={c.id}>
                    Candidate: {fullName(c)} <span className="font-mono text-xs">{c.mrn}</span> · born {formatLongDate(c.date_of_birth)}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500">The reviewer chooses the patient by MRN.</p>
            )}
          </Card>
        </div>
      </div>

      {reviewable ? (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <Card title="Approve" subtitle="Corrections are re-validated by the API. Approval applies the change in one transaction.">
            <ReviewForm doc={doc} />
          </Card>
          <Card title="Reject">
            <RejectForm id={doc.id} />
          </Card>
        </div>
      ) : null}
    </div>
  );
}
