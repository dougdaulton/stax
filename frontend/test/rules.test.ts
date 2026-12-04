// The screens keep a few task rules in TypeScript for live feedback while
// typing. These pin them to the same cases as the backend's domain/rules.py.
import { describe, expect, it } from "vitest";
import { computeQuadrant, requiresDelayConsequence } from "../lib/matrix";
import { parseQuickAdd } from "../lib/quickadd";

describe("matrix", () => {
  it("Eisenhower counts a late task as urgent; Triage only counts the flag", () => {
    const late = { priority: "p1", urgent: false, urgencyTier: "late-1" } as const;
    expect(computeQuadrant({ prioritizationModel: "eisenhower", ...late })).toBe("do-now");
    expect(computeQuadrant({ prioritizationModel: "triage", ...late })).toBe("schedule");
  });

  it("puts unimportant, non-urgent work in drop", () => {
    expect(
      computeQuadrant({
        prioritizationModel: "eisenhower",
        priority: "p3",
        urgent: false,
        urgencyTier: "on-track",
      })
    ).toBe("drop");
  });

  it("asks for the cost of delay only for urgent Triage tasks", () => {
    expect(requiresDelayConsequence("triage", true)).toBe(true);
    expect(requiresDelayConsequence("triage", false)).toBe(false);
    expect(requiresDelayConsequence("eisenhower", true)).toBe(false);
  });
});

describe("quick add", () => {
  // Wednesday 15 July 2026, as in the backend tests.
  const now = new Date(2026, 6, 15, 10);

  it("reads every token and keeps the rest as the title", () => {
    const r = parseQuickAdd("Mow lawn @Yard !p1 $20 #weekend #weekend due:sat every:week", now);
    expect(r).toEqual({
      title: "Mow lawn",
      category: "yard",
      priority: "p1",
      valueCents: 2000,
      tags: ["weekend"],
      dueDate: "2026-07-18",
      recurrence: "weekly",
    });
  });

  it("leaves tokens it can't read in the title", () => {
    const r = parseQuickAdd("Fix fence due:someday every:year", now);
    expect(r.title).toBe("Fix fence due:someday every:year");
    expect(r.dueDate).toBeNull();
    expect(r.recurrence).toBeNull();
  });

  it("rolls a past month/day into next year", () => {
    expect(parseQuickAdd("Taxes due:1/15", now).dueDate).toBe("2027-01-15");
  });
});
