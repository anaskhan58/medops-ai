import Link from "next/link";
import { Suspense, type ReactNode } from "react";

import { NavLinkList, NavLinks } from "@/components/nav-links";
import { Skeleton } from "@/components/ui";
import { UserMenu } from "@/components/user-menu";

/**
 * Authenticated console shell. The frame (sidebar, banner) is static and part of
 * the prerendered shell; only the user menu reads the session, inside Suspense.
 */
export default function ConsoleLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 shrink-0 flex-col bg-slate-900 md:flex">
        <div className="border-b border-slate-800 px-5 py-5">
          <Link href="/" className="text-lg font-semibold text-white">
            MedOps <span className="text-teal-400">AI</span>
          </Link>
          <p className="mt-0.5 text-xs text-slate-400">Operations console</p>
        </div>
        <Suspense fallback={<NavLinkList />}>
          <NavLinks />
        </Suspense>
        <div className="mt-auto border-t border-slate-800 p-4">
          <Suspense fallback={<Skeleton className="h-9 bg-slate-800" />}>
            <UserMenu />
          </Suspense>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="space-y-3 border-b border-slate-200 bg-white px-4 py-3 md:hidden">
          <Suspense fallback={<Skeleton className="h-9" />}>
            <UserMenu tone="light" />
          </Suspense>
          <Suspense fallback={<NavLinkList orientation="horizontal" />}>
            <NavLinks orientation="horizontal" />
          </Suspense>
        </header>
        <p className="border-b border-amber-200 bg-amber-50 px-4 py-1.5 text-xs text-amber-900 md:px-8">
          Synthetic demo data · administrative operations only · no diagnosis or treatment advice
        </p>
        <main className="flex-1 px-4 py-6 md:px-8">{children}</main>
      </div>
    </div>
  );
}
