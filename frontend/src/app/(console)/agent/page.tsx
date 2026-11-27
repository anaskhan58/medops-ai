import type { Metadata } from "next";

import { AgentConsole } from "@/app/(console)/agent/agent-console";
import { Card, PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Operations agent" };

export default function AgentPage() {
  return (
    <>
      <PageHeader
        title="Operations agent"
        description="One place to ask: a supervisor routes your request to the scheduling, analytics or knowledge agent. Bookings always wait for your confirmation."
      />
      <Card className="max-w-3xl">
        <AgentConsole />
      </Card>
    </>
  );
}
