/**
 * Manual per-task color labels. A small fixed, print-safe palette — a task's
 * color is independent of priority/category/status. Stored as a palette key on
 * `tasks.color` (nullable = no color). Class strings are literals so Tailwind's
 * JIT picks them up.
 */
import type { TaskColor } from "@/lib/task-types";

export const TASK_COLORS: TaskColor[] = [
  "red",
  "orange",
  "amber",
  "green",
  "teal",
  "blue",
  "purple",
  "pink",
  "gray",
];

type ColorMeta = {
  label: string;
  /** Small solid swatch / dot. */
  swatch: string;
  /** Left-edge accent on a card (border-l color). */
  stripe: string;
};

export const TASK_COLOR_META: Record<TaskColor, ColorMeta> = {
  red: { label: "Red", swatch: "bg-red-500", stripe: "border-l-red-400" },
  orange: { label: "Orange", swatch: "bg-orange-500", stripe: "border-l-orange-400" },
  amber: { label: "Amber", swatch: "bg-amber-500", stripe: "border-l-amber-400" },
  green: { label: "Green", swatch: "bg-green-500", stripe: "border-l-green-400" },
  teal: { label: "Teal", swatch: "bg-teal-500", stripe: "border-l-teal-400" },
  blue: { label: "Blue", swatch: "bg-blue-500", stripe: "border-l-blue-400" },
  purple: { label: "Purple", swatch: "bg-purple-500", stripe: "border-l-purple-400" },
  pink: { label: "Pink", swatch: "bg-pink-500", stripe: "border-l-pink-400" },
  gray: { label: "Gray", swatch: "bg-gray-400", stripe: "border-l-gray-300" },
};

/** Narrow an arbitrary string to a known palette key (or null). */
export function asTaskColor(value: string | null | undefined): TaskColor | null {
  return value && (TASK_COLORS as string[]).includes(value)
    ? (value as TaskColor)
    : null;
}
