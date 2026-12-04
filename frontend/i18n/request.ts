// SPDX-License-Identifier: Apache-2.0
/**
 * next-intl request config: the locale and messages for each server render.
 * There is no locale in the URL; see `i18n/config.ts` for how it is chosen.
 * Taken from Sane's core/frontend/i18n/request.ts, without the backend's
 * override layer (`/api/v1/i18n/messages`, Sane's translation_overrides
 * table): the screens read the files only for now. The API's error messages
 * already take those overrides, through sane-core's catalog.
 */

import { cookies, headers } from "next/headers";
import { getRequestConfig } from "next-intl/server";

import en from "@/messages/en.json";
import es from "@/messages/es.json";
import fr from "@/messages/fr.json";

import { LOCALE_COOKIE, languageOf, resolveLocale, type Language } from "./config";
import { buildMessages, type Messages } from "./messages";

const FILES: Record<Language, Messages> = { en, es, fr };

export default getRequestConfig(async () => {
  const locale = resolveLocale({
    cookie: (await cookies()).get(LOCALE_COOKIE)?.value,
    acceptLanguage: (await headers()).get("accept-language"),
  });
  return {
    locale,
    messages: buildMessages(FILES, languageOf(locale)),
    // A fixed zone keeps server and browser markup the same; screens that
    // show a time pass the viewer's own zone (see lib/i18n/format.ts).
    timeZone: "UTC",
  };
});
