import Link from "next/link";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { serverApi } from "@/lib/api/server";
import { getCurrentUser, signInProviders } from "@/lib/authz";
import { INVITE_ERRORS } from "@/lib/i18n/keys";

type InvitePreview = {
  status: "pending" | "accepted" | "expired" | "invalid";
  name: string | null;
  email: string | null;
  inviterName: string | null;
};

/**
 * Where an invite link lands. The sign-in forms post to the backend with the
 * invite token, so the person is admitted even if they sign in with a
 * different address (or Google account) than the one on the invite.
 */
export default async function InvitePage({
  params,
  searchParams,
}: {
  params: Promise<{ token: string }>;
  searchParams: Promise<{ verify?: string; error?: string }>;
}) {
  const { token } = await params;
  const { verify, error } = await searchParams;

  if (await getCurrentUser()) redirect("/dashboard");
  const invite = await serverApi<InvitePreview>(
    `/api/v1/auth/invite/${encodeURIComponent(token)}`
  );
  const providers = await signInProviders();
  const emailSignInEnabled = providers.email;
  const googleSignInEnabled = providers.google;

  const invalid = invite.status !== "pending";
  const t = await getTranslations("stax");

  if (invalid) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
        <div className="w-full max-w-sm rounded-2xl border border-gray-200 bg-white p-6 text-center shadow-sm">
          <h1 className="mb-2 text-lg font-semibold text-gray-900">
            {t("invite.invalid.title")}
          </h1>
          <p className="mb-6 text-sm leading-relaxed text-gray-600">
            {t("invite.invalid.body")}
          </p>
          <Link
            href="/"
            className="text-sm font-medium text-brand-600 hover:text-brand-700"
          >
            {t("invite.invalid.home")}
          </Link>
        </div>
      </main>
    );
  }

  const inviterFirstName = invite.inviterName ?? t("invite.theOwner");

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <h1 className="mb-8 text-center text-3xl font-bold tracking-tight text-brand-700">
          {t("app.name")}
        </h1>

        <div className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
          {verify ? (
            <div className="text-center">
              <h2 className="mb-2 text-lg font-semibold text-gray-900">
                {t("common.checkEmail")}
              </h2>
              <p className="text-sm leading-relaxed text-gray-600">
                {t("invite.checkEmailBody")}
              </p>
            </div>
          ) : (
            <>
              <h2 className="mb-1 text-lg font-semibold text-gray-900">
                {invite.name
                  ? t("invite.titleNamed", { name: invite.name })
                  : t("invite.title")}
              </h2>
              <p className="mb-5 text-sm leading-relaxed text-gray-600">
                {t.rich("invite.body", {
                  inviter: inviterFirstName,
                  strong: (chunks) => <strong>{chunks}</strong>,
                })}
              </p>

              {error ? (
                <p
                  role="alert"
                  className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
                >
                  {t(
                    `invite.error.${
                      (INVITE_ERRORS as readonly string[]).includes(error) ? error : "other"
                    }`
                  )}
                </p>
              ) : null}

              {emailSignInEnabled ? (
                <form action="/api/v1/auth/magic-link" method="post" className="space-y-3">
                  <input type="hidden" name="invite" value={token} />
                  <label
                    htmlFor="email"
                    className="block text-sm font-medium text-gray-700"
                  >
                    {t("invite.emailLabel")}
                  </label>
                  <input
                    id="email"
                    name="email"
                    type="email"
                    required
                    defaultValue={invite.email ?? ""}
                    autoComplete="email"
                    inputMode="email"
                    placeholder={t("common.emailPlaceholder")}
                    className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-base outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                  />
                  <button
                    type="submit"
                    className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white shadow-sm hover:bg-brand-700 active:bg-brand-900"
                  >
                    {t("common.emailMeALink")}
                  </button>
                </form>
              ) : null}

              {emailSignInEnabled && googleSignInEnabled ? (
                <div className="my-5 flex items-center gap-3">
                  <div className="h-px flex-1 bg-gray-200" />
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">
                    {t("common.or")}
                  </span>
                  <div className="h-px flex-1 bg-gray-200" />
                </div>
              ) : null}

              {googleSignInEnabled ? (
                <form action="/api/v1/auth/google/login" method="get">
                  <input type="hidden" name="invite" value={token} />
                  <input type="hidden" name="next" value="/dashboard" />
                  <button
                    type="submit"
                    className="w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 font-medium text-gray-700 shadow-sm hover:bg-gray-50"
                  >
                    {t("common.continueWithGoogle")}
                  </button>
                </form>
              ) : null}
            </>
          )}
        </div>
      </div>
    </main>
  );
}
