import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { activeHref } from "@/components/nav-links";
import { ConfidenceBadge, DocumentStatusBadge, SourceBadge, TaskStatusBadge } from "@/components/workflow-badges";
import type { IntakeDocument } from "@/lib/api/types";
import { fieldLabel, prefill, taskOperations } from "@/lib/workflow";

describe("ConfidenceBadge", () => {
  it("labels the level and says it is not a probability", () => {
    render(<ConfidenceBadge level="medium" />);
    const badge = screen.getByText("medium confidence");
    expect(badge.getAttribute("title")).toMatch(/not a calibrated probability/);
  });

  it("renders unexpected levels without crashing", () => {
    render(<ConfidenceBadge level="weird" />);
    expect(screen.getByText("weird confidence")).toBeTruthy();
  });
});

describe("status and source badges", () => {
  it("use human labels", () => {
    render(
      <>
        <DocumentStatusBadge status="needs_review" />
        <TaskStatusBadge status="in_progress" />
        <SourceBadge source="llm" />
      </>,
    );
    expect(screen.getByText("Needs review")).toBeTruthy();
    expect(screen.getByText("In progress")).toBeTruthy();
    expect(screen.getByText("model")).toBeTruthy();
  });
});

describe("taskOperations", () => {
  it("offers start for open tasks and assign only when not mine", () => {
    expect(taskOperations("open", false).map((o) => o.op)).toEqual(["assign", "start", "done", "cancel"]);
    expect(taskOperations("in_progress", true).map((o) => o.op)).toEqual(["done", "cancel"]);
  });
});

describe("review prefill", () => {
  const doc = {
    fields: {
      date_of_birth: { value: null, raw: "03/02/1985", source: "rules", valid: false, note: "ambiguous" },
      mrn: { value: "MRN-00000001", raw: "mrn-00000001", source: "rules", valid: true, note: null },
    },
  } as unknown as IntakeDocument;

  it("shows the valid value, or what was written when invalid", () => {
    expect(prefill(doc, "mrn")).toBe("MRN-00000001");
    expect(prefill(doc, "date_of_birth")).toBe("03/02/1985");
    expect(prefill(doc, "new_email")).toBe("");
  });
});

describe("nav", () => {
  it("highlights Documents on a document detail page", () => {
    expect(activeHref("/documents/0b6c3c1e-0000-0000-0000-000000000000")).toBe("/documents");
    expect(activeHref("/tasks")).toBe("/tasks");
  });
});

describe("fieldLabel", () => {
  it("uses domain labels and humanises the rest", () => {
    expect(fieldLabel("mrn")).toBe("MRN");
    expect(fieldLabel("requested_specialty")).toBe("Requested specialty");
  });
});
