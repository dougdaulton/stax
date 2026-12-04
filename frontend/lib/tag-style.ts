import type { CSSProperties } from "react";

/**
 * Colors a tag chip from the tag's own color: a 15% tint behind, and the
 * color itself as text, darkened just enough to meet WCAG AA (4.5:1) on that
 * tint. Tag colors are picked by people, so the darkening is computed rather
 * than hard-coded per color. Chips sit on white cards.
 */
const AA = 4.5;
const TINT = 0x26 / 0xff;

type RGB = [number, number, number];

function parseHex(hex: string): RGB | null {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance([r, g, b]: RGB): number {
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrast(a: RGB, b: RGB): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

function toHex(rgb: RGB): string {
  return `#${rgb.map((c) => Math.round(c).toString(16).padStart(2, "0")).join("")}`;
}

/** The darkest-needed shade of `hex` that reads at AA on its own tint. */
export function tagTextColor(hex: string): string {
  const base = parseHex(hex);
  if (!base) return "#374151";
  const bg = base.map((c) => c * TINT + 255 * (1 - TINT)) as RGB;
  for (let k = 0; k <= 1; k += 0.05) {
    const text = base.map((c) => c * (1 - k)) as RGB;
    if (contrast(text, bg) >= AA) return toHex(text);
  }
  return "#000000";
}

export function tagChipStyle(hex: string): CSSProperties {
  return { backgroundColor: `${hex}26`, color: tagTextColor(hex) };
}
