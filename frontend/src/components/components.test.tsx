import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { KpiCard, UpcomingBars, UtilizationList } from "@/components/dashboard";
import { activeHref } from "@/components/nav-links";
import { Pagination } from "@/components/pagination";
import { StatusBadge } from "@/components/status-badge";

describe("StatusBadge", () => {
  it("renders human labels", () => {
    render(<StatusBadge status="no_show" />);
    expect(screen.getByText("No-show")).toBeTruthy();
  });
});

describe("KpiCard", () => {
  it("shows label, value and detail", () => {
    render(<KpiCard label="No-show rate" value="11.0%" detail="last 30 days" />);
    expect(screen.getByText("No-show rate")).toBeTruthy();
    expect(screen.getByText("11.0%")).toBeTruthy();
    expect(screen.getByText("last 30 days")).toBeTruthy();
  });
});

describe("UpcomingBars", () => {
  it("scales bars relative to the busiest day", () => {
    render(
      <UpcomingBars
        days={[
          { date: "2026-11-30", scheduled: 20 },
          { date: "2026-12-01", scheduled: 5 },
          { date: "2026-12-05", scheduled: 0 },
        ]}
      />,
    );
    const widths = screen.getAllByTestId("bar").map((el) => (el as HTMLElement).style.width);
    expect(widths).toEqual(["100%", "25%", "0%"]);
    expect(screen.getByText("Mon 30 Nov")).toBeTruthy();
  });

  it("does not divide by zero when every day is empty", () => {
    render(<UpcomingBars days={[{ date: "2026-11-28", scheduled: 0 }]} />);
    expect((screen.getByTestId("bar") as HTMLElement).style.width).toBe("0%");
  });
});

describe("UtilizationList", () => {
  it("lists the busiest clinician first", () => {
    render(
      <UtilizationList
        rows={[
          { provider_id: "a", full_name: "Dr. Quiet", booked_minutes: 60, capacity_minutes: 2400, utilization: 0.025 },
          { provider_id: "b", full_name: "Dr. Busy", booked_minutes: 1200, capacity_minutes: 2400, utilization: 0.5 },
        ]}
      />,
    );
    const items = screen.getAllByRole("listitem");
    expect(within(items[0]).getByText("Dr. Busy")).toBeTruthy();
    expect(within(items[0]).getByText(/50\.0%/)).toBeTruthy();
  });
});

describe("Pagination", () => {
  it("keeps filters in links and disables the edges", () => {
    render(<Pagination path="/patients" params={{ q: "silva" }} page={1} pageSize={20} total={45} />);
    expect(screen.getByText("Showing 1–20 of 45")).toBeTruthy();
    const prev = screen.getByText("Previous").closest("a")!;
    const next = screen.getByText("Next").closest("a")!;
    expect(prev.getAttribute("aria-disabled")).toBe("true");
    expect(next.getAttribute("href")).toBe("/patients?q=silva&page=2");
  });

  it("handles the last page and empty results", () => {
    const { unmount } = render(<Pagination path="/p" params={{}} page={3} pageSize={20} total={45} />);
    expect(screen.getByText("Showing 41–45 of 45")).toBeTruthy();
    expect(screen.getByText("Next").closest("a")!.getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByText("Previous").closest("a")!.getAttribute("href")).toBe("/p?page=2");
    unmount();
    render(<Pagination path="/p" params={{}} page={1} pageSize={20} total={0} />);
    expect(screen.getByText("No results")).toBeTruthy();
  });
});

describe("nav activeHref", () => {
  it("picks the most specific matching link", () => {
    expect(activeHref("/")).toBe("/");
    expect(activeHref("/appointments")).toBe("/appointments");
    expect(activeHref("/appointments/new")).toBe("/appointments/new");
    expect(activeHref("/patients/new")).toBe("/patients");
    expect(activeHref("/unknown")).toBeUndefined();
  });
});
