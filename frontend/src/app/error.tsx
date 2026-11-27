"use client"; // Error boundaries must be Client Components

import { ErrorPanel } from "@/components/error-panel";

/**
 * Root error boundary. A segment's error.tsx does not catch errors thrown by that
 * segment's own layout, so failures in the console layout (e.g. the user menu
 * calling an unreachable API) bubble up to here instead of the framework's bare page.
 */
export default function RootError(props: { error: unknown; retry: () => void }) {
  return (
    <main className="flex min-h-screen items-center justify-center px-4">
      <ErrorPanel {...props} />
    </main>
  );
}
