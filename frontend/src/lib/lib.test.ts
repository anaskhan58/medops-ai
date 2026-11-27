import { describe, expect, it } from "vitest";

import { ApiError, detailToMessage, nullIfMissing } from "@/lib/api/errors";
import { defaultBookingDate, isIsoDate, isWeekend, startOfDayUtc } from "@/lib/dates";
import {
  formatDateTimeUtc,
  formatDayUtc,
  formatHours,
  formatLongDate,
  formatPercent,
  formatTimeUtc,
  humanize,
} from "@/lib/format";
import { firstParam, hrefWith, pageFromParam, safeNextPath } from "@/lib/navigation";
import { canWrite, isAdmin } from "@/lib/roles";

describe("format (always UTC)", () => {
  it("formats times and days in UTC regardless of the machine's timezone", () => {
    expect(formatTimeUtc("2026-12-18T09:05:00Z")).toBe("09:05");
    expect(formatDayUtc("2026-12-18T23:30:00Z")).toBe("Fri 18 Dec");
    expect(formatDayUtc("2026-11-30")).toBe("Mon 30 Nov");
    expect(formatDateTimeUtc("2026-12-18T09:00:00Z")).toBe("Fri 18 Dec, 09:00");
    expect(formatLongDate("1988-04-12")).toBe("12 Apr 1988");
  });

  it("rounds once, from the exact ratio the API sends", () => {
    // 22 no-shows / 201 visits = 10.945...% -> 10.9%. A pre-rounded 0.1095 would
    // have suggested 11.0% (double rounding) - the API now returns exact ratios.
    expect(formatPercent(22 / 201)).toBe("10.9%");
    expect(formatPercent(1 / 4)).toBe("25.0%");
  });

  it("shows missing rates as a dash, not 0%", () => {
    expect(formatPercent(0)).toBe("0.0%");
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
  });

  it("formats hours without hiding half hours", () => {
    expect(formatHours(390)).toBe("6.5h"); // was shown as "7h" next to 16.3% - inconsistent
    expect(formatHours(2400)).toBe("40h");
    expect(formatHours(0)).toBe("0h");
  });

  it("humanizes enum values", () => {
    expect(humanize("follow_up")).toBe("Follow up");
    expect(humanize("no_show")).toBe("No show");
  });
});

describe("dates", () => {
  it("validates ISO dates", () => {
    expect(isIsoDate("2026-12-18")).toBe(true);
    expect(isIsoDate("2026-13-40")).toBe(false);
    expect(isIsoDate("18/12/2026")).toBe(false);
    expect(isIsoDate(undefined)).toBe(false);
  });

  it("moves weekend booking defaults to Monday", () => {
    expect(defaultBookingDate(new Date("2026-11-27T15:00:00Z"))).toBe("2026-11-27"); // Friday
    expect(defaultBookingDate(new Date("2026-11-28T10:00:00Z"))).toBe("2026-11-30"); // Saturday
    expect(defaultBookingDate(new Date("2026-11-29T23:59:00Z"))).toBe("2026-11-30"); // Sunday
  });

  it("knows weekends and builds tz-aware day starts", () => {
    expect(isWeekend("2026-11-28")).toBe(true);
    expect(isWeekend("2026-11-30")).toBe(false);
    expect(startOfDayUtc("2026-11-30")).toBe("2026-11-30T00:00:00Z");
  });
});

describe("navigation", () => {
  it("builds clean hrefs, dropping empty values", () => {
    expect(hrefWith("/patients", { q: "silva", page: 2, created: undefined, x: "" })).toBe(
      "/patients?q=silva&page=2",
    );
    expect(hrefWith("/patients", {})).toBe("/patients");
    expect(hrefWith("/p", { q: "a&b=c" })).toBe("/p?q=a%26b%3Dc");
  });

  it("parses page numbers defensively", () => {
    expect(pageFromParam("3")).toBe(3);
    expect(pageFromParam(["4", "9"])).toBe(4);
    for (const bad of [undefined, "0", "-1", "2.5", "abc"]) expect(pageFromParam(bad)).toBe(1);
    expect(firstParam(["a", "b"])).toBe("a");
  });

  it("blocks open redirects after login", () => {
    expect(safeNextPath("/appointments?status=scheduled")).toBe("/appointments?status=scheduled");
    for (const evil of ["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)", "", null, 42]) {
      expect(safeNextPath(evil)).toBe("/");
    }
    expect(safeNextPath("/login?next=/")).toBe("/"); // no redirect loops back to login
  });
});

describe("API errors", () => {
  it("passes through string details (domain errors)", () => {
    expect(detailToMessage("provider already has an appointment in this time range")).toBe(
      "provider already has an appointment in this time range",
    );
  });

  it("flattens FastAPI 422 validation lists", () => {
    const detail = [
      { loc: ["body", "email"], msg: "value is not a valid email address" },
      { loc: ["query", "limit"], msg: "Input should be less than or equal to 100" },
    ];
    expect(detailToMessage(detail)).toBe(
      "email: value is not a valid email address; limit: Input should be less than or equal to 100",
    );
  });

  it("falls back for unknown shapes", () => {
    expect(detailToMessage(undefined)).toBe("Unexpected error from the API");
    expect(detailToMessage({ weird: true })).toBe("Unexpected error from the API");
  });

  it("nullIfMissing swallows only 404/422", async () => {
    await expect(nullIfMissing(Promise.reject(new ApiError(404, "nope")))).resolves.toBeNull();
    await expect(nullIfMissing(Promise.reject(new ApiError(422, "bad id")))).resolves.toBeNull();
    await expect(nullIfMissing(Promise.reject(new ApiError(503, "down")))).rejects.toThrow("down");
    await expect(nullIfMissing(Promise.resolve(7))).resolves.toBe(7);
  });
});

describe("roles (UI hints only; the API enforces)", () => {
  it("mirrors backend write permissions", () => {
    expect(canWrite("admin")).toBe(true);
    expect(canWrite("staff")).toBe(true);
    expect(canWrite("provider")).toBe(false);
    expect(isAdmin("staff")).toBe(false);
  });
});
