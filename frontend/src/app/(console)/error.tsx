"use client"; // Error boundaries must be Client Components

import { ErrorPanel } from "@/components/error-panel";

/** Errors in console *pages*: rendered inside the console layout (sidebar stays). */
export default function ConsoleError(props: { error: unknown; retry: () => void }) {
  return <ErrorPanel {...props} />;
}
