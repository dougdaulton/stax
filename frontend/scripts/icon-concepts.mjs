// One-off: renders 4 icon concepts to design/icon-concepts/*.png
import sharp from "sharp";
import { mkdir } from "node:fs/promises";

const S = 512;
const R = 115; // squircle-ish corner radius

const defs = `
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2b7fff"/>
      <stop offset="1" stop-color="#1253b8"/>
    </linearGradient>
    <linearGradient id="bgDeep" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#1668e3"/>
      <stop offset="1" stop-color="#123a78"/>
    </linearGradient>
  </defs>`;

const base = (fill) =>
  `<rect x="0" y="0" width="${S}" height="${S}" rx="${R}" fill="${fill}"/>`;

// 1 — The Stack: three offset rounded slabs, light→lighter ascending
const stack = `<svg width="${S}" height="${S}" viewBox="0 0 ${S} ${S}" xmlns="http://www.w3.org/2000/svg">
${defs}${base("url(#bg)")}
  <g>
    <rect x="116" y="312" width="280" height="64" rx="22" fill="#0f3f8f" opacity="0.85"/>
    <rect x="100" y="236" width="312" height="64" rx="22" fill="#9cc4ff"/>
    <rect x="84"  y="160" width="344" height="64" rx="22" fill="#ffffff"/>
  </g>
</svg>`;

// 2 — S monogram built from two stacked slabs forming an S
const monogram = `<svg width="${S}" height="${S}" viewBox="0 0 ${S} ${S}" xmlns="http://www.w3.org/2000/svg">
${defs}${base("url(#bgDeep)")}
  <text x="50%" y="54%" text-anchor="middle" dominant-baseline="middle"
        font-family="Avenir Next, Helvetica Neue, Arial, sans-serif"
        font-weight="800" font-size="340" fill="#ffffff">S</text>
  <rect x="120" y="392" width="272" height="34" rx="17" fill="#9cc4ff"/>
</svg>`;

// 3 — Layers: three stacked diamonds (isometric layers)
const layers = `<svg width="${S}" height="${S}" viewBox="0 0 ${S} ${S}" xmlns="http://www.w3.org/2000/svg">
${defs}${base("url(#bg)")}
  <g stroke-linejoin="round">
    <path d="M256 296 L408 376 L256 456 L104 376 Z" fill="#0f3f8f" opacity="0.9"/>
    <path d="M256 196 L408 276 L256 356 L104 276 Z" fill="#9cc4ff"/>
    <path d="M256 96  L408 176 L256 256 L104 176 Z" fill="#ffffff"/>
  </g>
</svg>`;

// 4 — Check stack: stack where the top slab is a check
const checkstack = `<svg width="${S}" height="${S}" viewBox="0 0 ${S} ${S}" xmlns="http://www.w3.org/2000/svg">
${defs}${base("url(#bgDeep)")}
  <rect x="116" y="336" width="280" height="56" rx="20" fill="#0f3f8f" opacity="0.85"/>
  <rect x="100" y="264" width="312" height="56" rx="20" fill="#9cc4ff"/>
  <path d="M132 196 l66 66 a18 18 0 0 0 26 0 l156 -156"
        fill="none" stroke="#ffffff" stroke-width="56" stroke-linecap="round"/>
</svg>`;

await mkdir("design/icon-concepts", { recursive: true });
const concepts = { stack, monogram, layers, checkstack };
for (const [name, svg] of Object.entries(concepts)) {
  await sharp(Buffer.from(svg)).png().toFile(`design/icon-concepts/${name}.png`);
  console.log(`✓ ${name}.png`);
}
