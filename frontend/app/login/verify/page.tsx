import { redirect } from "next/navigation";

import { getCurrentUser } from "@/lib/authz";

// The emailed sign-in link lands here. Mail filters open links before people
// do, so opening this page must not use up the one-time token: only the button
// (a POST) does.
export default async function VerifyPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  if (await getCurrentUser()) redirect("/dashboard");
  const { token } = await searchParams;
  if (!token) redirect("/login?error=Verification");

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <h1 className="mb-8 text-center text-3xl font-bold tracking-tight text-brand-700">
          Stax
        </h1>
        <div className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
          <h2 className="mb-2 text-lg font-semibold text-gray-900">Finish signing in</h2>
          <p className="mb-5 text-sm leading-relaxed text-gray-600">
            Press the button to sign in. The link works once.
          </p>
          <form action="/api/v1/auth/magic-link/consume" method="post">
            <input type="hidden" name="token" value={token} />
            <button
              type="submit"
              className="w-full rounded-lg bg-brand-600 px-4 py-2.5 font-medium text-white shadow-sm hover:bg-brand-700 active:bg-brand-900"
            >
              Sign in to Stax
            </button>
          </form>
        </div>
      </div>
    </main>
  );
}
