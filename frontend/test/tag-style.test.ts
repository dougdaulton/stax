import { describe, expect, it } from "vitest";

import { contrast, tagChipStyle, tagTextColor } from "../lib/tag-style";

function rgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function tint(hex: string): [number, number, number] {
  const a = 0x26 / 0xff;
  return rgb(hex).map((c) => c * a + 255 * (1 - a)) as [number, number, number];
}

describe("tag chip colors", () => {
  // The demo's tag colors plus a few hard ones: pale yellow, white, black.
  const colors = [
    "#16a34a", "#ca8a04", "#0891b2", "#d97706", "#2563eb", "#db2777",
    "#ffff00", "#ffffff", "#000000",
  ];

  it.each(colors)("reads at WCAG AA on its own tint: %s", (hex) => {
    expect(contrast(rgb(tagTextColor(hex)), tint(hex))).toBeGreaterThanOrEqual(4.5);
  });

  it("keeps a color that already passes", () => {
    expect(tagTextColor("#000000")).toBe("#000000");
  });

  it("falls back to gray for a color it can't read", () => {
    expect(tagChipStyle("not-a-color").color).toBe("#374151");
  });
});
