import Link from "next/link";

import { buttonClass } from "@/components/ui";
import { hrefWith } from "@/lib/navigation";

export function Pagination({
  path,
  params,
  page,
  pageSize,
  total,
}: {
  path: string;
  params: Record<string, string | undefined>;
  page: number;
  pageSize: number;
  total: number;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const first = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const last = Math.min(total, page * pageSize);
  const disabled = "pointer-events-none opacity-40";

  return (
    <nav className="mt-4 flex items-center justify-between text-sm text-slate-600" aria-label="Pagination">
      <p>
        {total === 0 ? "No results" : `Showing ${first}–${last} of ${total}`}
      </p>
      <div className="flex gap-2">
        <Link
          href={hrefWith(path, { ...params, page: page - 1 > 1 ? page - 1 : undefined })}
          className={`${buttonClass.secondary} ${page <= 1 ? disabled : ""}`}
          aria-disabled={page <= 1}
        >
          Previous
        </Link>
        <Link
          href={hrefWith(path, { ...params, page: page + 1 })}
          className={`${buttonClass.secondary} ${page >= pages ? disabled : ""}`}
          aria-disabled={page >= pages}
        >
          Next
        </Link>
      </div>
    </nav>
  );
}
