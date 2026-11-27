import { logout } from "@/app/actions/auth";
import { getCurrentUser } from "@/lib/dal";
import { ROLE_LABEL } from "@/lib/roles";

/** Reads the session (runtime data), so it must render inside <Suspense>. */
export async function UserMenu({ tone = "dark" }: { tone?: "dark" | "light" }) {
  const user = await getCurrentUser();
  const dark = tone === "dark";
  return (
    <div className="flex items-center justify-between gap-3">
      <div className="min-w-0">
        <p className={`truncate text-sm font-medium ${dark ? "text-white" : "text-slate-900"}`}>{user.full_name}</p>
        <p className={`truncate text-xs ${dark ? "text-slate-400" : "text-slate-500"}`}>{ROLE_LABEL[user.role]}</p>
      </div>
      <form action={logout}>
        <button
          type="submit"
          className={`rounded-md px-2 py-1 text-xs font-medium ${dark ? "text-slate-300 hover:bg-slate-800 hover:text-white" : "text-slate-600 hover:bg-slate-100"}`}
        >
          Sign out
        </button>
      </form>
    </div>
  );
}
