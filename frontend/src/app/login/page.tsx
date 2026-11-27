import type { Metadata } from "next";
import { Suspense } from "react";

import { LoginForm } from "@/app/login/login-form";
import { Skeleton } from "@/components/ui";
import { firstParam, safeNextPath, type SearchParams } from "@/lib/navigation";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage({ searchParams }: { searchParams: Promise<SearchParams> }) {
  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-8 text-center">
          <p className="text-2xl font-semibold tracking-tight">
            MedOps <span className="text-teal-700">AI</span>
          </p>
          <p className="mt-1 text-sm text-slate-500">Healthcare operations console</p>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <h1 className="mb-5 text-lg font-semibold">Sign in</h1>
          <Suspense fallback={<Skeleton className="h-56" />}>
            <LoginFormWithParams searchParams={searchParams} />
          </Suspense>
        </div>
        <p className="mt-6 text-center text-xs text-slate-500">
          Synthetic demo data only. Not for clinical use.
        </p>
      </div>
    </main>
  );
}

/** searchParams are request-time data, so they are read inside the Suspense boundary. */
async function LoginFormWithParams({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  return (
    <LoginForm
      next={safeNextPath(firstParam(params.next))}
      expired={firstParam(params.reason) === "expired"}
    />
  );
}
