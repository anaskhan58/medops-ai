"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/appointments", label: "Appointments" },
  { href: "/appointments/new", label: "Book appointment" },
  { href: "/patients", label: "Patients" },
  { href: "/assistant", label: "Assistant" },
  { href: "/agent", label: "Agent" },
  { href: "/documents", label: "Documents" },
  { href: "/tasks", label: "Tasks" },
];

/** The most specific matching link wins, so /appointments/new doesn't also light up /appointments. */
export function activeHref(pathname: string): string | undefined {
  return LINKS.map((l) => l.href)
    .filter((href) => (href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`)))
    .sort((a, b) => b.length - a.length)[0];
}

type Orientation = "vertical" | "horizontal";

/**
 * The pathname is runtime data on dynamic routes (/documents/[id]), so the layout renders
 * this inside <Suspense> with <NavLinkList /> (no highlight) as the prerendered fallback.
 */
export function NavLinks({ orientation = "vertical" }: { orientation?: Orientation }) {
  return <NavLinkList orientation={orientation} active={activeHref(usePathname())} />;
}

export function NavLinkList({ orientation = "vertical", active }: { orientation?: Orientation; active?: string }) {
  const vertical = orientation === "vertical";

  return (
    <nav aria-label="Main" className={vertical ? "flex flex-col gap-1 p-3" : "flex gap-1 overflow-x-auto"}>
      {LINKS.map((link) => {
        const isActive = link.href === active;
        const base = vertical
          ? "rounded-md px-3 py-2 text-sm font-medium"
          : "whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium";
        const tone = vertical
          ? isActive
            ? "bg-slate-800 text-white"
            : "text-slate-300 hover:bg-slate-800/60 hover:text-white"
          : isActive
            ? "bg-slate-900 text-white"
            : "text-slate-600 hover:bg-slate-100";
        return (
          <Link key={link.href} href={link.href} className={`${base} ${tone}`} aria-current={isActive ? "page" : undefined}>
            {link.label}
          </Link>
        );
      })}
    </nav>
  );
}
