// SPDX-License-Identifier: Apache-2.0
/**
 * Building one language's messages: its string file with English underneath
 * for anything it lacks. Taken from Sane's core/frontend/i18n/messages.ts.
 *
 * Keys are dotted and start with their owner (`stax.nav.tasks`), the same
 * way the backend's `.po` files name theirs.
 */

import { DEFAULT_LOCALE, type Language } from "./config";

export type Messages = { [key: string]: string | Messages };

/** Metadata kept in a message file (e.g. machine-translated), not a string. */
export const META_KEY = "_meta";

function isTree(value: unknown): value is Messages {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** A copy of `base` with `extra` laid over it, leaf by leaf. */
export function mergeMessages(base: Messages, extra: Messages): Messages {
  const out: Messages = { ...base };
  for (const [key, value] of Object.entries(extra)) {
    if (key === META_KEY) continue;
    const current = out[key];
    if (isTree(value)) {
      out[key] = mergeMessages(isTree(current) ? current : {}, value);
    } else if (typeof value === "string" && !isTree(current)) {
      // A string never replaces a whole branch: `stax.nav` stays a tree.
      out[key] = value;
    }
  }
  return out;
}

/** Whether a message file says it is an unchecked machine translation. */
export function isMachineTranslated(file: Messages): boolean {
  const meta = file[META_KEY];
  return isTree(meta) && meta.machine_translated === "true";
}

/** One language's file over English. */
export function buildMessages(files: Record<Language, Messages>, language: Language): Messages {
  const english = mergeMessages({}, files[DEFAULT_LOCALE]);
  return language === DEFAULT_LOCALE ? english : mergeMessages(english, files[language]);
}
