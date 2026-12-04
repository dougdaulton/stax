"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { LANGUAGES, MACHINE_TRANSLATED_LANGUAGES, languageOf } from "@/i18n/config";
import { readLocaleCookie, syncLocaleCookie } from "@/lib/i18n/locale-cookie";

/**
 * The language Stax uses in this browser, kept in the `sane_locale` cookie
 * (Sane's name for it). "" follows the browser. Stax's users don't have a
 * stored language yet, so the choice lives in the cookie only.
 */
export function LanguagePicker() {
  const t = useTranslations("stax.language");
  const locale = useLocale();
  const router = useRouter();
  const [choice, setChoice] = useState("");
  useEffect(() => {
    setChoice(readLocaleCookie() ?? "");
  }, []);

  // Each language named in itself ("Español"), which needs no strings.
  const nameOf = (code: string) => {
    try {
      return new Intl.DisplayNames([code], { type: "language" }).of(code) ?? code;
    } catch {
      return code;
    }
  };

  function pick(value: string) {
    setChoice(value);
    if (syncLocaleCookie(value || null)) router.refresh();
  }

  const machine = MACHINE_TRANSLATED_LANGUAGES.includes(languageOf(locale));
  return (
    <div className="space-y-1">
      <select
        aria-label={t("label")}
        value={choice}
        onChange={(e) => pick(e.target.value)}
        className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-700"
      >
        <option value="">{t("browserDefault")}</option>
        {LANGUAGES.map((code) => (
          <option key={code} value={code}>
            {nameOf(code)}
          </option>
        ))}
      </select>
      {machine ? <p className="text-xs text-gray-500">{t("machineTranslated")}</p> : null}
    </div>
  );
}
