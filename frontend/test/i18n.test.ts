import { afterEach, describe, expect, it, vi } from "vitest";

import en from "@/messages/en.json";
import es from "@/messages/es.json";
import fr from "@/messages/fr.json";
import {
  LANGUAGES,
  MACHINE_TRANSLATED_LANGUAGES,
  languageOf,
  negotiateLocale,
  resolveLocale,
  supportedLocale,
} from "@/i18n/config";
import { META_KEY, buildMessages, isMachineTranslated, mergeMessages, type Messages } from "@/i18n/messages";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { api } from "@/lib/api/client";
import {
  INVITE_ERRORS,
  LOGIN_ERRORS,
  NAV_LABELS,
  ROLES,
  VIEW_MODES,
} from "@/lib/i18n/keys";
import { readLocaleCookie, syncLocaleCookie } from "@/lib/i18n/locale-cookie";

const FILES = { en, es, fr } as unknown as Record<(typeof LANGUAGES)[number], Messages>;

afterEach(() => {
  vi.unstubAllGlobals();
});

function leaves(tree: Messages, prefix = ""): Map<string, string> {
  const out = new Map<string, string>();
  for (const [key, value] of Object.entries(tree)) {
    if (key === META_KEY) continue;
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") out.set(path, value);
    else for (const [k, v] of leaves(value, path)) out.set(k, v);
  }
  return out;
}

/** The ICU arguments a message uses: `{name}`, `{n, plural, ...}`, `{n, number}`. */
function argumentsOf(text: string): string[] {
  return [...new Set([...text.matchAll(/\{\s*([A-Za-z_]\w*)\s*[,}]/g)].map((m) => m[1]))].sort();
}

/** The rich-text tags a message uses: `<b>`, `<link>`. */
function tagsOf(text: string): string[] {
  return [...new Set([...text.matchAll(/<([a-z]+)>/g)].map((m) => m[1]))].sort();
}

describe("locale choice", () => {
  it("canonicalises supported tags and refuses others", () => {
    expect(supportedLocale("es_mx")).toBe("es-MX");
    expect(supportedLocale(" FR ")).toBe("fr");
    expect(supportedLocale("de")).toBeNull();
    expect(supportedLocale(null)).toBeNull();
  });

  it("names the language whose strings a locale uses", () => {
    expect(languageOf("fr-CA")).toBe("fr");
    expect(languageOf("de")).toBe("en");
  });

  it("prefers the user's cookie, then the browser, then English", () => {
    expect(negotiateLocale("de-DE, es-MX;q=0.9")).toBe("es-MX");
    expect(resolveLocale({ cookie: "fr", acceptLanguage: "es" })).toBe("fr");
    expect(resolveLocale({ cookie: "de", acceptLanguage: "es" })).toBe("es");
    expect(resolveLocale({})).toBe("en");
  });
});

describe("message merging", () => {
  it("builds a language over English, skipping the file's metadata", () => {
    const files = {
      en: { stax: { a: "A", b: "B" } },
      es: { stax: { a: "A-es" }, [META_KEY]: { machine_translated: "true" } },
      fr: { stax: {} },
    } as Record<(typeof LANGUAGES)[number], Messages>;
    expect(buildMessages(files, "es")).toEqual({ stax: { a: "A-es", b: "B" } });
    expect(buildMessages(files, "en")).toEqual({ stax: { a: "A", b: "B" } });
  });

  it("never lets a string replace a branch", () => {
    const base: Messages = { stax: { a: { b: "B" } } };
    expect(mergeMessages(base, { stax: { a: "flat" } })).toEqual(base);
  });
});

describe("the message files", () => {
  const english = leaves(FILES.en);

  it("all live under the stax namespace", () => {
    for (const language of LANGUAGES) {
      expect(Object.keys(FILES[language]).filter((k) => k !== META_KEY)).toEqual(["stax"]);
    }
  });

  it.each(["es", "fr"] as const)("%s has exactly English's keys, arguments and tags", (language) => {
    const own = leaves(FILES[language]);
    expect([...own.keys()].sort()).toEqual([...english.keys()].sort());
    for (const [key, text] of english) {
      expect(argumentsOf(own.get(key) ?? ""), key).toEqual(argumentsOf(text));
      expect(tagsOf(own.get(key) ?? ""), key).toEqual(tagsOf(text));
    }
  });

  it("mark exactly the machine-translated languages", () => {
    for (const language of LANGUAGES) {
      expect(isMachineTranslated(FILES[language]), language).toBe(
        MACHINE_TRANSLATED_LANGUAGES.includes(language),
      );
    }
  });

  it("have a string for every id the screens build a key from", () => {
    const needed = [
      ...NAV_LABELS.map((id) => `nav.${id}`),
      ...VIEW_MODES.map((mode) => `viewMode.${mode}`),
      ...ROLES.map((role) => `role.${role}`),
      ...[...LOGIN_ERRORS, "other"].map((code) => `login.error.${code}`),
      ...[...INVITE_ERRORS, "other"].map((code) => `invite.error.${code}`),
    ];
    const missing = needed.filter((key) => !english.has(`stax.${key}`));
    expect(missing).toEqual([]);
  });

  it("have English text for every key the code asks for", () => {
    const missing: string[] = [];
    for (const [file, source] of sourceFiles()) {
      const namespaces = [
        ...source.matchAll(/(?:useTranslations|getTranslations)\(\s*"([\w.]+)"\s*\)/g),
      ].map((m) => m[1]);
      for (const m of source.matchAll(/\bt(?:\.rich)?\(\s*"([\w.]+)"/g)) {
        if (!namespaces.some((ns) => english.has(`${ns}.${m[1]}`))) missing.push(`${file}: ${m[1]}`);
      }
    }
    expect(missing).toEqual([]);
  });
});

const ROOT = fileURLToPath(new URL("..", import.meta.url));

/** Every .ts/.tsx file under app/, components/ and lib/. */
function sourceFiles(): Map<string, string> {
  const out = new Map<string, string>();
  const walk = (dir: string) => {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path);
      else if (/\.tsx?$/.test(name)) out.set(path.slice(ROOT.length), readFileSync(path, "utf8"));
    }
  };
  for (const dir of ["app", "components", "lib"]) walk(join(ROOT, dir));
  return out;
}

describe("the locale cookie", () => {
  it("reads a supported locale from a cookie string", () => {
    expect(readLocaleCookie("a=1; sane_locale=es-mx; b=2")).toBe("es-MX");
    expect(readLocaleCookie("sane_locale=de")).toBeNull();
    expect(readLocaleCookie()).toBeNull();
  });

  it("sets and clears the cookie, reporting a change", () => {
    const doc = { cookie: "" };
    vi.stubGlobal("document", doc);
    vi.stubGlobal("window", { location: { protocol: "https:" } });
    expect(syncLocaleCookie("fr")).toBe(true);
    expect(doc.cookie).toContain("sane_locale=fr");
    doc.cookie = "sane_locale=fr";
    expect(syncLocaleCookie("fr")).toBe(false);
    expect(syncLocaleCookie(null)).toBe(true);
    expect(doc.cookie).toContain("Max-Age=0");
  });

  it("is sent as Accept-Language by the API client", async () => {
    vi.stubGlobal("document", { cookie: "sane_locale=es" });
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ok: true })));
    vi.stubGlobal("fetch", fetchMock);
    await api("/api/v1/tasks");
    const init = (fetchMock.mock.calls[0] as unknown[])[1] as RequestInit;
    expect((init.headers as Record<string, string>)["Accept-Language"]).toBe("es");
  });
});
