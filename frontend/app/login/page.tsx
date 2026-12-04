import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { demoPersonas, getCurrentUser, signInProviders } from "@/lib/authz";
import { LOGIN_ERRORS, ROLES } from "@/lib/i18n/keys";

// Sign-in forms post straight to the Python backend (proxied under /api), so
// this page works without JavaScript. The backend redirects back here with
// ?verify=1 or ?error=<code>.

const isRole = (role: string): role is (typeof ROLES)[number] =>
  (ROLES as readonly string[]).includes(role);

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ verify?: string; error?: string }>;
}) {
  if (await getCurrentUser()) redirect("/dashboard");

  const { verify, error } = await searchParams;
  const t = await getTranslations("stax");
  const errorMessage = (code: string) =>
    t(`login.error.${(LOGIN_ERRORS as readonly string[]).includes(code) ? code : "other"}`);
  const providers = await signInProviders();
  const isDemo = providers.demo;
  const emailSignInEnabled = providers.email;
  const googleSignInEnabled = providers.google;

  // In demo mode, offer one-click "enter as" for the seeded non-admin personas.
  const personas = isDemo ? await demoPersonas() : [];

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

            <form action="/api/v1/auth/demo" method="post" className="space-y-2">
              <input
                name="username"
                defaultValue="demo"
                aria-label={t("login.demo.username")}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-base outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              />
              <input
                name="password"
                type="password"
                defaultValue="demo"
                aria-label={t("login.demo.password")}
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-base outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              />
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
                    <form key={p.id} action="/api/v1/auth/demo" method="post">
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
          {verify ? (
            <div className="text-center">
              <h2 className="mb-2 text-lg font-semibold text-gray-900">
                {t("common.checkEmail")}
              </h2>
              <p className="mb-6 text-sm leading-relaxed text-gray-600">
                {t("login.checkEmailBody")}
              </p>
              <a
                href="/login"
                className="text-sm font-medium text-brand-600 hover:text-brand-700"
              >
                {t("login.differentEmail")}
              </a>
            </div>
          ) : (
            <>
              <h2 className="mb-4 text-lg font-semibold text-gray-900">
                {t("login.title")}
              </h2>

              {error ? (
                <p
                  role="alert"
                  className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
                >
                  {errorMessage(error)}
                </p>
              ) : null}

              {emailSignInEnabled ? (
                <form action="/api/v1/auth/magic-link" method="post" className="space-y-3">
                  <label
                    htmlFor="email"
                    className="block text-sm font-medium text-gray-700"
                  >
                    {t("login.emailLabel")}
                  </label>
                  <input
                    id="email"
                    name="email"
                    type="email"
                    required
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
                  <input type="hidden" name="next" value="/dashboard" />
                  <button
                    type="submit"
                    className="w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 font-medium text-gray-700 shadow-sm hover:bg-gray-50"
                  >
                    {t("common.continueWithGoogle")}
                  </button>
                </form>
              ) : null}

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
