import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";

import { VerifyEmailLink } from "@/components/sign-in";
import { getCurrentUser } from "@/lib/authz";

// Sane's emailed sign-in link lands here. Mail filters open links before
// people do, so opening this page must not use up the one-time token: only the
// button does.
export default async function VerifyPage({
  searchParams,
}: {
  searchParams: Promise<{ token?: string }>;
}) {
  if (await getCurrentUser()) redirect("/dashboard");
  const { token } = await searchParams;
  if (!token) redirect("/login");
  const t = await getTranslations("stax");

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <h1 className="mb-8 text-center text-3xl font-bold tracking-tight text-brand-700">
          {t("app.name")}
        </h1>
        <div className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
          <h2 className="mb-2 text-lg font-semibold text-gray-900">{t("verify.title")}</h2>
          <p className="mb-5 text-sm leading-relaxed text-gray-600">{t("verify.body")}</p>
          <VerifyEmailLink token={token} />
        </div>
      </div>
    </main>
  );
}
