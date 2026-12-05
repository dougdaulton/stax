import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { EmailSignIn, GoogleSignIn } from "@/components/sign-in";
import { signOut } from "@/lib/actions";
import { demoPersonas, signInProviders, signInState } from "@/lib/authz";
import { LOGIN_ERRORS, ROLES } from "@/lib/i18n/keys";

// Sane signs people in: the emailed link and Google (components/sign-in.tsx).
// Google comes back here with ?notice=<code> when it didn't work out, and a
// demo entry with ?error=<code>. Someone signed in who isn't in the household
// sees why here, with a way to sign out and try another account. The demo's
// buttons are plain form posts, so they work without JavaScript.

const isRole = (role: string): role is (typeof ROLES)[number] =>
  (ROLES as readonly string[]).includes(role);

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ notice?: string; error?: string }>;
}) {
  const { user, notAMember } = await signInState();
  if (user) redirect("/dashboard");

  const { notice, error: errorParam } = await searchParams;
  const t = await getTranslations("stax");
  const error = notAMember ? "not_a_member" : (errorParam ?? notice);
  const errorMessage = (code: string) =>
    t(`login.error.${(LOGIN_ERRORS as readonly string[]).includes(code) ? code : "other"}`);
  const providers = await signInProviders();
  const emailSignInEnabled = providers.email;
  const googleSignInEnabled = providers.google;

  // On a demo site, one-click "enter as" for the admin and the seeded people.
  const demoPeople = await demoPersonas();
  const isDemo = demoPeople !== null;
  const personas = demoPeople ?? [];

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <h1 className="mb-2 text-center text-3xl font-bold tracking-tight text-brand-700">
          {t("app.name")}
        </h1>
        <p className="mb-8 text-center text-sm text-gray-500">{t("login.tagline")}</p>

        {isDemo ? (
          <div className="mb-4 rounded-2xl border border-brand-200 bg-white p-6 shadow-sm">
            <span className="mb-2 inline-block rounded-full bg-brand-50 px-2 py-0.5 text-xs font-semibold text-brand-700">
              {t("login.demo.badge")}
            </span>
            <h2 className="mb-1 text-lg font-semibold text-gray-900">
              {t("login.demo.title")}
            </h2>
            <p className="mb-4 text-sm text-gray-600">
              {t("login.demo.intro")}
            </p>

            {error ? (
              <p
                role="alert"
                className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
              >
                {errorMessage(error)}
              </p>
            ) : null}

            <form action="/api/v1/demo/enter" method="post">
              <button
                type="submit"
                className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white shadow-sm hover:bg-brand-700 active:bg-brand-900"
              >
                {t("login.demo.enterAsAdmin")}
              </button>
            </form>

            {personas.length > 0 ? (
              <>
                <div className="my-4 flex items-center gap-3">
                  <div className="h-px flex-1 bg-gray-200" />
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">
                    {t("login.demo.orEnterAs")}
                  </span>
                  <div className="h-px flex-1 bg-gray-200" />
                </div>
                <div className="grid grid-cols-1 gap-1.5">
                  {personas.map((p) => (
                    <form key={p.id} action="/api/v1/demo/enter" method="post">
                      <input type="hidden" name="userId" value={p.id} />
                      <button
                        type="submit"
                        className="flex w-full items-center justify-between rounded-lg border border-gray-200 px-3 py-2 text-sm font-medium text-gray-700 hover:border-brand-300 hover:bg-brand-50"
                      >
                        <span>{p.name ?? t("login.demo.unnamed")}</span>
                        <span className="text-xs text-gray-500">
                          {isRole(p.role) ? t(`role.${p.role}`) : p.role}
                        </span>
                      </button>
                    </form>
                  ))}
                </div>
              </>
            ) : null}
          </div>
        ) : null}

        <div
          className={`rounded-2xl border border-gray-200 bg-white p-6 shadow-sm ${
            isDemo ? "hidden" : ""
          }`}
        >
          <h2 className="mb-4 text-lg font-semibold text-gray-900">{t("login.title")}</h2>

          {error ? (
            <p
              role="alert"
              className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
            >
              {errorMessage(error)}
            </p>
          ) : null}

          {notAMember ? (
            <form action={signOut}>
              <button
                type="submit"
                className="w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 font-medium text-gray-700 shadow-sm hover:bg-gray-50"
              >
                {t("login.useOtherAccount")}
              </button>
            </form>
          ) : (
            <>
              {emailSignInEnabled ? (
                <EmailSignIn label={t("login.emailLabel")} sentBody={t("login.checkEmailBody")} />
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

              {googleSignInEnabled ? <GoogleSignIn /> : null}

              {!emailSignInEnabled && !googleSignInEnabled ? (
                <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
                  {t("login.noMethod")}
                </p>
              ) : null}
            </>
          )}
        </div>

        <p className="mt-6 text-center text-xs text-gray-500">
          {t("login.inviteOnly")}
        </p>
      </div>
    </main>
  );
}
