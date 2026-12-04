// Generates the Stax app icons (the "Stack" mark) into public/icons/.
// Run: node scripts/make-icons.mjs
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import sharp from "sharp";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const outDir = path.join(root, "public", "icons");

// The Stack: three offset slabs — deep blue base, light blue, white on top —
// on a brand-blue gradient. `rounded` controls baked-in corners (iOS rounds
// its own, so apple-touch-icon ships square/full-bleed).
function stackSvg(rounded) {
  const rx = rounded ? 115 : 0;
  return Buffer.from(`<svg width="512" height="512" viewBox="0 0 512 512" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2b7fff"/>
      <stop offset="1" stop-color="#1253b8"/>
    </linearGradient>
  </defs>
  <rect x="0" y="0" width="512" height="512" rx="${rx}" fill="url(#bg)"/>
  <g>
    <rect x="116" y="312" width="280" height="64" rx="22" fill="#0f3f8f" opacity="0.85"/>
    <rect x="100" y="236" width="312" height="64" rx="22" fill="#9cc4ff"/>
    <rect x="84"  y="160" width="344" height="64" rx="22" fill="#ffffff"/>
  </g>
</svg>`);
}

await mkdir(outDir, { recursive: true });

const jobs = [
  // PWA icons (manifest reuses these as maskable; slabs sit inside the safe zone)
  { file: "icon-192.png", size: 192, rounded: true },
  { file: "icon-512.png", size: 512, rounded: true },
  // iOS home-screen icon: square full-bleed (iOS applies its own mask)
  { file: "apple-touch-icon.png", size: 180, rounded: false },
  // Small favicon
  { file: "favicon-32.png", size: 32, rounded: true },
];

for (const j of jobs) {
  const out = path.join(outDir, j.file);
  await sharp(stackSvg(j.rounded)).resize(j.size, j.size).png().toFile(out);
  console.log(`wrote ${path.relative(root, out)} (${j.size}x${j.size})`);
}
