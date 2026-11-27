import type { Metadata } from "next";
import { Suspense } from "react";

import { AskPanel } from "@/app/(console)/assistant/ask-panel";
import { ReindexButton } from "@/app/(console)/assistant/reindex-button";
import { Card, PageHeader, Skeleton } from "@/components/ui";
import { apiFetch } from "@/lib/api/client";
import type { KnowledgeDocument } from "@/lib/api/types";
import { getCurrentUser } from "@/lib/dal";
import { formatDateTimeUtc } from "@/lib/format";
import { isAdmin } from "@/lib/roles";

export const metadata: Metadata = { title: "Admin assistant" };

export default function AssistantPage() {
  return (
    <>
      <PageHeader
        title="Admin assistant"
        description="Answers come only from the clinic's administrative documents, with sources. It refuses medical questions."
      />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1fr_20rem]">
        <Card>
          <AskPanel />
        </Card>
        <Card title="Knowledge base" subtitle="Synthetic policy documents">
          <Suspense fallback={<Skeleton className="h-64" />}>
            <KnowledgeBase />
          </Suspense>
        </Card>
      </div>
    </>
  );
}

async function KnowledgeBase() {
  const [docs, user] = await Promise.all([
    apiFetch<KnowledgeDocument[]>("/knowledge/documents"),
    getCurrentUser(),
  ]);
  const chunks = docs.reduce((sum, d) => sum + d.chunk_count, 0);

  return (
    <div className="space-y-4">
      {docs.length === 0 ? (
        <p className="text-sm text-slate-500">
          Nothing indexed yet. An administrator can index the documents below, or run{" "}
          <code className="font-mono text-xs">scripts/ingest_knowledge.py</code>.
        </p>
      ) : (
        <>
          <ul className="divide-y divide-slate-100 text-sm">
            {docs.map((d) => (
              <li key={d.id} className="flex items-baseline justify-between gap-3 py-2">
                <span className="text-slate-700">{d.title}</span>
                <span className="shrink-0 text-xs tabular-nums text-slate-400">{d.chunk_count} chunks</span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-slate-500">
            {docs.length} documents · {chunks} chunks · embeddings{" "}
            <code className="font-mono">{docs[0].embedding_model}</code> · updated{" "}
            {formatDateTimeUtc(docs.map((d) => d.updated_at).sort().at(-1)!)} UTC
          </p>
        </>
      )}
      {isAdmin(user.role) ? <ReindexButton /> : null}
    </div>
  );
}
