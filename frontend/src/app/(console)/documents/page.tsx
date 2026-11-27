import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { UploadForm } from "@/app/(console)/documents/upload-form";
import { Alert, Card, EmptyState, PageHeader, TableSkeleton, tableClass } from "@/components/ui";
import { ConfidenceBadge, DocumentStatusBadge } from "@/components/workflow-badges";
import { apiFetch } from "@/lib/api/client";
import type { IntakeDocumentSummary } from "@/lib/api/types";
import { DOCUMENT_STATUSES } from "@/lib/constants";
import { getCurrentUser } from "@/lib/dal";
import { formatDateTimeUtc, humanize } from "@/lib/format";
import { firstParam, hrefWith, type SearchParams } from "@/lib/navigation";
import { canWrite } from "@/lib/roles";

export const metadata: Metadata = { title: "Documents" };

const TABS = [
  { status: "needs_review", label: "Needs review" },
  { status: "approved", label: "Approved" },
  { status: "rejected", label: "Rejected" },
  { status: "all", label: "All" },
] as const;

export default function DocumentsPage({ searchParams }: { searchParams: Promise<SearchParams> }) {
  return (
    <>
      <PageHeader
        title="Documents"
        description="Synthetic administrative documents. Classified and extracted automatically; a person approves every one."
      />
      <Suspense fallback={<TableSkeleton rows={6} />}>
        <DocumentsContent searchParams={searchParams} />
      </Suspense>
    </>
  );
}

async function DocumentsContent({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const user = await getCurrentUser();
  if (!canWrite(user.role)) {
    return <Alert>Document intake is handled by operations staff and administrators.</Alert>;
  }
  const params = await searchParams;
  const requested = firstParam(params.status);
  const status = requested === "all" ? "all" : DOCUMENT_STATUSES.includes(requested as never) ? requested! : "needs_review";
  const docs = await apiFetch<IntakeDocumentSummary[]>("/documents", {
    query: { status: status === "all" ? undefined : status, limit: 100 },
  });

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="space-y-4">
        <nav aria-label="Document status" className="flex flex-wrap gap-1">
          {TABS.map((t) => (
            <Link
              key={t.status}
              href={hrefWith("/documents", { status: t.status === "needs_review" ? undefined : t.status })}
              aria-current={t.status === status ? "page" : undefined}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                t.status === status ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {t.label}
            </Link>
          ))}
        </nav>

        {docs.length === 0 ? (
          <EmptyState title="No documents here" hint="Upload one with the form, or switch tabs." />
        ) : (
          <div className={tableClass.wrapper}>
            <table className={tableClass.table}>
              <thead>
                <tr>
                  <th scope="col" className={tableClass.th}>Received (UTC)</th>
                  <th scope="col" className={tableClass.th}>Document</th>
                  <th scope="col" className={tableClass.th}>Type</th>
                  <th scope="col" className={tableClass.th}>Patient match</th>
                  <th scope="col" className={tableClass.th}>Indicator</th>
                  <th scope="col" className={tableClass.th}>Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {docs.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50">
                    <td className={tableClass.td}>{formatDateTimeUtc(d.created_at)}</td>
                    <td className={tableClass.td}>
                      <Link href={`/documents/${d.id}`} className="font-medium text-teal-700 hover:underline">
                        {d.filename}
                      </Link>
                      {d.llm_calls > 0 ? (
                        <span className="ml-2 text-xs text-slate-400">{d.llm_calls} model call{d.llm_calls > 1 ? "s" : ""}</span>
                      ) : null}
                    </td>
                    <td className={tableClass.td}>{humanize(d.doc_type)}</td>
                    <td className={tableClass.td}>{d.match_method}</td>
                    <td className={tableClass.td}><ConfidenceBadge level={d.confidence} /></td>
                    <td className={tableClass.td}><DocumentStatusBadge status={d.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Card title="Add a document" subtitle="Paste plain text. Synthetic data only - never real patient documents.">
        <UploadForm />
      </Card>
    </div>
  );
}
