import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AssistantAnswer } from "@/components/assistant-answer";
import type { AskResponse } from "@/lib/api/types";
import { splitCitations } from "@/lib/citations";

describe("splitCitations", () => {
  it("separates text and citation markers", () => {
    expect(splitCitations("Open at nine [1]. Fees [2][3].")).toEqual([
      { kind: "text", text: "Open at nine " },
      { kind: "cite", n: 1 },
      { kind: "text", text: ". Fees " },
      { kind: "cite", n: 2 },
      { kind: "cite", n: 3 },
      { kind: "text", text: "." },
    ]);
  });

  it("handles answers without citations", () => {
    expect(splitCitations("No sources.")).toEqual([{ kind: "text", text: "No sources." }]);
    expect(splitCitations("")).toEqual([]);
  });
});

const base: AskResponse = {
  query_id: "00000000-0000-0000-0000-000000000001",
  status: "answered",
  answer: "The clinic accepts debit cards [1].",
  grounded: true,
  sources: [
    {
      n: 1,
      document_slug: "billing-and-insurance",
      document_title: "Billing and Insurance",
      heading: "Billing and Insurance — Payment methods",
      snippet: "The clinic accepts debit cards, credit cards and bank transfer.",
      score: 0.81,
      cited: true,
    },
    {
      n: 2,
      document_slug: "facilities-and-contact",
      document_title: "Facilities",
      heading: "Facilities — Parking",
      snippet: "Park for free for up to 2 hours.",
      score: 0.66,
      cited: false,
    },
  ],
  model: "ollama:llama3.2",
  retrieval_top_score: 0.81,
  min_score: 0.65,
  latency_ms: 15200,
};

describe("AssistantAnswer", () => {
  it("links citations to their sources and marks which were cited", () => {
    render(<AssistantAnswer result={base} />);
    expect(screen.getByLabelText("Source 1").getAttribute("href")).toBe("#source-1");
    expect(document.getElementById("source-1")?.textContent).toContain("cited · similarity 0.81");
    expect(document.getElementById("source-2")?.textContent).not.toContain("cited");
    expect(screen.getByText(/Model ollama:llama3.2 · 15200 ms · best match 0.81 \(threshold 0.65\)/)).toBeTruthy();
  });

  it("warns when an answer has no citations", () => {
    render(<AssistantAnswer result={{ ...base, answer: "Debit cards.", grounded: false }} />);
    expect(screen.getByText(/No citations/)).toBeTruthy();
  });

  it("shows refusals as alerts without sources", () => {
    render(
      <AssistantAnswer
        result={{ ...base, status: "refused_emergency", answer: "Call emergency services.", sources: [], model: null, grounded: false }}
      />,
    );
    expect(screen.getByRole("alert").textContent).toContain("Emergency");
    expect(screen.getByText(/No model was called/)).toBeTruthy();
    expect(screen.queryByLabelText("Sources")).toBeNull();
  });
});
