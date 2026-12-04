import type { ReactNode } from "react";

/**
 * Shared status/label pill. One token set so badges look identical across
 * tasks, projects, work days, and dependency states. (Distinct from badge.tsx,
 * which is the nav count-dot.)
 */
export type BadgeTone =
  | "neutral"
  | "muted"
  | "brand"
  | "green"
  | "amber"
  | "red"
  | "danger-strong";

const TONES: Record<BadgeTone, string> = {
  neutral: "bg-gray-100 text-gray-700",
  muted: "bg-gray-100 text-gray-600",
  brand: "bg-brand-50 text-brand-700",
  green: "bg-green-50 text-green-700",
  amber: "bg-amber-50 text-amber-700",
  red: "bg-red-50 text-red-700",
  // Bounded-intensity treatment for the "late-3" urgency tier (see
  // lib/urgency.ts) — a slightly stronger border-backed variant of `red`,
  // deliberately not escalated further per the anti-guilt-shame design rule.
  "danger-strong": "border border-red-400 bg-red-50 text-red-700",
};

export function Badge({
  tone = "neutral",
  className = "",
  children,
}: {
  tone?: BadgeTone;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-block rounded-full px-2 py-0.5 text-xs font-semibold ${TONES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}
