"use client";

import { useViewMode, type ViewMode } from "./view-mode";

const OPTIONS: { value: ViewMode; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "phone", label: "Phone" },
  { value: "tablet", label: "iPad" },
  { value: "desktop", label: "Desktop" },
];

export function ViewSwitcher() {
  const { mode, setMode } = useViewMode();

  return (
    <div
      role="radiogroup"
      aria-label="View mode"
      className="inline-flex rounded-lg border border-gray-200 bg-gray-100 p-0.5 text-xs"
    >
      {OPTIONS.map((o) => (
        <button
          key={o.value}
          role="radio"
          aria-checked={mode === o.value}
          onClick={() => setMode(o.value)}
          className={
            mode === o.value
              ? "rounded-md bg-white px-2.5 py-1 font-semibold text-brand-700 shadow-sm"
              : "rounded-md px-2.5 py-1 font-medium text-gray-500 hover:text-gray-800"
          }
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
