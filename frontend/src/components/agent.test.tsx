import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AgentReply } from "@/components/agent-turn";
import type { AgentResponse } from "@/lib/api/types";

const base: AgentResponse = {
  run_id: "00000000-0000-0000-0000-000000000001",
  intent: "book",
  route_source: "rules",
  status: "needs_clarification",
  reply: "2 patients match 'Maya'. Which one?",
  proposal: null,
  options: [
    { label: "Maya Okafor · MRN-AG000001", message: "Book Maya ... (patient MRN-AG000001)" },
    { label: "Maya Silva · MRN-AG000003", message: "Book Maya ... (patient MRN-AG000003)" },
  ],
  table: null,
  sources: [],
  trace: [
    { node: "guard", detail: "administrative request - continue", duration_ms: 0 },
    { node: "route", detail: "book (by rules)", duration_ms: 1 },
    { node: "scheduling", detail: "patient='Maya'", duration_ms: 12 },
  ],
  llm_calls: 0,
  latency_ms: 15,
};

describe("AgentReply", () => {
  it("sends the chosen follow-up message when an option is clicked", () => {
    const onOption = vi.fn();
    render(<AgentReply response={base} onOption={onOption} renderProposal={() => null} />);
    fireEvent.click(screen.getByText("Maya Silva · MRN-AG000003"));
    expect(onOption).toHaveBeenCalledWith("Book Maya ... (patient MRN-AG000003)");
  });

  it("shows which agent answered and the trace with model-call count", () => {
    render(<AgentReply response={base} onOption={() => {}} renderProposal={() => null} />);
    expect(screen.getByText("Scheduling agent · booking")).toBeTruthy();
    expect(screen.getByText(/rules routing · 0 model calls · 15 ms/)).toBeTruthy();
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toContain(
      "route (1 ms): book (by rules)",
    );
  });

  it("delegates pending proposals to the injected confirmation UI", () => {
    const proposal = {
      id: "p1",
      kind: "book_appointment",
      summary: "Book Maya Okafor (MRN-AG000001) with Dr. Anika Rao",
      status: "pending" as const,
      expires_at: "2026-12-07T10:15:00Z",
      appointment_id: null,
      error: null,
    };
    render(
      <AgentReply
        response={{ ...base, status: "needs_confirmation", options: [], proposal }}
        onOption={() => {}}
        renderProposal={(p) => <p>confirm-ui for {p.id}</p>}
      />,
    );
    expect(screen.getByText("confirm-ui for p1")).toBeTruthy();
  });

  it("renders analytics tables and disables options while busy", () => {
    render(
      <AgentReply
        response={{
          ...base,
          intent: "analytics",
          status: "answered",
          table: { columns: ["Metric", "Value"], rows: [["No-show rate", "10.9%"]] },
        }}
        onOption={() => {}}
        renderProposal={() => null}
        disabled
      />,
    );
    expect(screen.getByText("10.9%")).toBeTruthy();
    expect((screen.getByText("Maya Okafor · MRN-AG000001") as HTMLButtonElement).disabled).toBe(true);
  });
});
