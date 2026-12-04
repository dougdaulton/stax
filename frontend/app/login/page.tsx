import { redirect } from "next/navigation";

import { demoPersonas, getCurrentUser, signInProviders } from "@/lib/authz";

// Sign-in forms post straight to the Python backend (proxied under /api), so
// this page works without JavaScript. The backend redirects back here with
// ?verify=1 or ?error=<code>.

const ROLE_LABEL: Record<string, string> = {
  admin: "Admin",
  captain: "Captain",
  member: "Member",
};

function errorMessage(code: string): string {
  switch (code) {
    case "AccessDenied":
      return "You need an invite to join Stax. Ask the owner to send you one.";
    case "Verification":
      return "That sign-in link is invalid or has expired. Request a new one below.";
    case "OAuthCallback":
      return "Google sign-in didn't finish. Please try again.";
    case "RateLimited":
      return "Too many sign-in emails from here. Wait a few minutes and try again.";
    case "InvalidEmail":
      return "Please enter a valid email address.";
    case "DemoAuth":
      return "Use demo / demo to enter as the admin.";
    case "DemoNotReady":
      return "The demo is still loading its data — refresh in a moment.";
    default:
      return "Something went wrong signing you in. Please try again.";
  }
}

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ verify?: string; error?: string }>;
}) {
  if (await getCurrentUser()) redirect("/dashboard");

  const { verify, error } = await searchParams;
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
          Stax
        </h1>
        <p className="mb-8 text-center text-sm text-gray-500">
          Household work, assigned, tracked, and paid.
        </p>

        {isDemo ? (
          <div className="mb-4 rounded-2xl border border-brand-200 bg-white p-6 shadow-sm">
            <span className="mb-2 inline-block rounded-full bg-brand-50 px-2 py-0.5 text-xs font-semibold text-brand-700">
              Demo
            </span>
            <h2 className="mb-1 text-lg font-semibold text-gray-900">
              Explore the demo
            </h2>
            <p className="mb-4 text-sm text-gray-600">
              Everything here is fictional. Sign in as the admin, or jump
              straight in as any crew member.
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
                aria-label="Demo username"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-base outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              />
              <input
                name="password"
                type="password"
                defaultValue="demo"
                aria-label="Demo password"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-base outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              />
              <button
                type="submit"
                className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white shadow-sm hover:bg-brand-700 active:bg-brand-900"
              >
                Enter as admin (demo / demo)
              </button>
            </form>

            {personas.length > 0 ? (
              <>
                <div className="my-4 flex items-center gap-3">
                  <div className="h-px flex-1 bg-gray-200" />
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">
                    or enter as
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
                        <span>{p.name ?? "Unnamed"}</span>
                        <span className="text-xs text-gray-500">
                          {ROLE_LABEL[p.role] ?? p.role}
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
                Check your email
              </h2>
              <p className="mb-6 text-sm leading-relaxed text-gray-600">
                We sent you a sign-in link. It expires in 15 minutes — open it
                on this device to finish signing in.
              </p>
              <a
                href="/login"
                className="text-sm font-medium text-brand-600 hover:text-brand-700"
              >
                Use a different email
              </a>
            </div>
          ) : (
            <>
              <h2 className="mb-4 text-lg font-semibold text-gray-900">
                Sign in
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
                    Email address
                  </label>
                  <input
                    id="email"
                    name="email"
                    type="email"
                    required
                    autoComplete="email"
                    inputMode="email"
                    placeholder="you@example.com"
                    className="w-full rounded-lg border border-gray-300 px-3 py-2.5 text-base outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                  />
                  <button
                    type="submit"
                    className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white shadow-sm hover:bg-brand-700 active:bg-brand-900"
                  >
                    Email me a sign-in link
                  </button>
                </form>
              ) : null}

              {emailSignInEnabled && googleSignInEnabled ? (
                <div className="my-5 flex items-center gap-3">
                  <div className="h-px flex-1 bg-gray-200" />
                  <span className="text-xs font-medium uppercase tracking-wide text-gray-500">
                    or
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
                    Continue with Google
                  </button>
                </form>
              ) : null}

              {!emailSignInEnabled && !googleSignInEnabled ? (
                <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
                  No sign-in method is configured yet. The administrator needs
                  to set up Google OAuth or email sign-in.
                </p>
              ) : null}
            </>
          )}
        </div>

        <p className="mt-6 text-center text-xs text-gray-500">
          Stax is invite-only. Need access? Ask the owner for an invite.
        </p>
      </div>
    </main>
  );
}
