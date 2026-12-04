"use client";

import { useTranslations } from "next-intl";
import { VIEW_MODES } from "@/lib/i18n/keys";
import { useViewMode } from "./view-mode";

export function ViewSwitcher() {
  const t = useTranslations("stax.viewMode");
  const { mode, setMode } = useViewMode();

  return (
    <div
      role="radiogroup"
      aria-label={t("label")}
      className="inline-flex rounded-lg border border-gray-200 bg-gray-100 p-0.5 text-xs"
    >
      {VIEW_MODES.map((value) => (
        <button
          key={value}
          role="radio"
          aria-checked={mode === value}
          onClick={() => setMode(value)}
          className={
            mode === value
              ? "rounded-md bg-white px-2.5 py-1 font-semibold text-brand-700 shadow-sm"
              : "rounded-md px-2.5 py-1 font-medium text-gray-600 hover:text-gray-800"
          }
        >
          {t(value)}
        </button>
      ))}
    </div>
  );
}
