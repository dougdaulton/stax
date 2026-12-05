"use client";

import { useState, type FormEvent, type MouseEvent } from "react";
import { useTranslations } from "next-intl";

import { api, ApiError } from "@/lib/api/client";
import type { SignInProblem } from "@/lib/i18n/keys";

/**
 * The sign-in buttons. They call Sane's sign-in routes from the browser
 * (through the same-origin /api proxy, so Sane's session cookie lands on this
 * site). On an invite page they first ask the backend to hold the invite's
 * token for an hour, so whoever signs in with it is let into the household,
 * whichever address or Google account they use.
 */

const AFTER_SIGN_IN = "/dashboard";

const PRIMARY =
  "w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white shadow-sm hover:bg-brand-700 active:bg-brand-900 disabled:opacity-60";

/** Keep an invite's token while its holder signs in (an hour). */
async function holdInvite(invite: string | undefined): Promise<void> {
  if (invite) {
    await api(`/api/v1/invite-links/${encodeURIComponent(invite)}/hold`, { method: "POST" });
  }
}

function problem(err: unknown): SignInProblem {
  return err instanceof ApiError && err.status === 429 ? "tooMany" : "failed";
}

function Problem({ code }: { code: SignInProblem | null }) {
  const t = useTranslations("stax");
  if (!code) return null;
  return (
    <p
      role="alert"
      className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
    >
      {t(`signIn.${code}`)}
    </p>
  );
}

/** Sane's emailed sign-in link: ask for one; the email opens /auth/verify. */
export function EmailSignIn({
  invite,
  defaultEmail = "",
  label,
  sentBody,
}: {
  invite?: string;
  defaultEmail?: string;
  label: string;
  sentBody: string;
}) {
  const t = useTranslations("stax");
  const [email, setEmail] = useState(defaultEmail);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<SignInProblem | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await holdInvite(invite);
      await api("/api/v1/auth/magic-link/request", {
        method: "POST",
        body: { email: email.trim(), next: AFTER_SIGN_IN },
      });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 422 ? "invalidEmail" : problem(err));
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <div className="text-center" role="status">
        <h2 className="mb-2 text-lg font-semibold text-gray-900">{t("common.checkEmail")}</h2>
        <p className="mb-4 text-sm leading-relaxed text-gray-600">{sentBody}</p>
        <button
          type="button"
          onClick={() => setSent(false)}
          className="text-sm font-medium text-brand-600 hover:text-brand-700"
        >
          {t("login.differentEmail")}
        </button>
      </div>
    );
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      <label htmlFor="email" className="block text-sm font-medium text-gray-700">
        {label}
      </label>
      <input
        id="email"
        name="email"
        type="email"
        required
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        autoComplete="email"
        inputMode="email"
        placeholder={t("common.emailPlaceholder")}
        className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-base outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
      />
      <button type="submit" disabled={busy} className={PRIMARY}>
        {t("common.emailMeALink")}
      </button>
      <Problem code={error} />
    </form>
  );
}

/** Google, through Sane: a link that leaves for Google and comes back signed in. */
export function GoogleSignIn({ invite }: { invite?: string }) {
  const t = useTranslations("stax");
  const [error, setError] = useState<SignInProblem | null>(null);
  const href = `/api/v1/auth/oauth/google/authorize?next=${encodeURIComponent(AFTER_SIGN_IN)}`;

  async function go(e: MouseEvent<HTMLAnchorElement>) {
    if (!invite) return; // a plain link
    e.preventDefault();
    setError(null);
    try {
      await holdInvite(invite);
      window.location.assign(href);
    } catch (err) {
      setError(problem(err));
    }
  }

  return (
    <div className="space-y-2">
      <a
        href={href}
        onClick={go}
        className="block w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 text-center font-medium text-gray-700 shadow-sm hover:bg-gray-50"
      >
        {t("common.continueWithGoogle")}
      </a>
      <Problem code={error} />
    </div>
  );
}

/**
 * The emailed link's page. Mail filters open links before people do, so
 * opening the page must not use up the one-time token: only the button does.
 */
export function VerifyEmailLink({ token }: { token: string }) {
  const t = useTranslations("stax");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<SignInProblem | null>(null);

  async function verify() {
    setBusy(true);
    setError(null);
    try {
      await api("/api/v1/auth/magic-link/verify", { method: "POST", body: { token } });
      window.location.assign(AFTER_SIGN_IN);
    } catch (err) {
      if (err instanceof ApiError && err.code === "account_deleted") {
        window.location.assign("/login?notice=account_deleted");
        return;
      }
      setError(
        err instanceof ApiError && err.code === "signup_not_allowed"
          ? "notAllowed"
          : err instanceof ApiError && [400, 401, 404, 410, 422].includes(err.status)
            ? "expired"
            : problem(err)
      );
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <button type="button" onClick={verify} disabled={busy} className={PRIMARY}>
        {t("verify.button")}
      </button>
      <Problem code={error} />
    </div>
  );
}
