import Link from "next/link";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { EmailSignIn, GoogleSignIn } from "@/components/sign-in";
import { serverApi } from "@/lib/api/server";
import { getCurrentUser, signInProviders } from "@/lib/authz";

type InvitePreview = {
  status: "pending" | "accepted" | "expired" | "invalid";
  name: string | null;
  email: string | null;
  inviterName: string | null;
};

/**
 * Where an invite link lands. Signing in from here first holds the invite's
 * token for an hour (components/sign-in.tsx), so the person is let in even if
 * they sign in with a different address (or Google account) than the one on
 * the invite.
 */
export default async function InvitePage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;

  if (await getCurrentUser()) redirect("/dashboard");
  const invite = await serverApi<InvitePreview>(
    `/api/v1/invite-links/${encodeURIComponent(token)}`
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
          <h2 className="mb-1 text-lg font-semibold text-gray-900">
            {invite.name ? t("invite.titleNamed", { name: invite.name }) : t("invite.title")}
          </h2>
          <p className="mb-5 text-sm leading-relaxed text-gray-600">
            {t.rich("invite.body", {
              inviter: inviterFirstName,
              strong: (chunks) => <strong>{chunks}</strong>,
            })}
          </p>

          {emailSignInEnabled ? (
            <EmailSignIn
              invite={token}
              defaultEmail={invite.email ?? ""}
              label={t("invite.emailLabel")}
              sentBody={t("invite.checkEmailBody")}
            />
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

          {googleSignInEnabled ? <GoogleSignIn invite={token} /> : null}
        </div>
      </div>
    </main>
  );
}
