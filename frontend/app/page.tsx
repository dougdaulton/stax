import Link from "next/link";
import { redirect } from "next/navigation";

import { getCurrentUser } from "@/lib/authz";

export default async function Home() {
  const user = await getCurrentUser();
  if (user) redirect(user.role === "admin" ? "/tasks" : "/jobs");

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 p-8">
      <h1 className="text-4xl font-bold tracking-tight text-brand-700">Stax</h1>
      <p className="max-w-sm text-center text-gray-600">
        Household work, assigned, tracked, and paid.
      </p>
      <Link
        href="/login"
        className="rounded-lg bg-brand-600 px-6 py-3 font-medium text-white shadow hover:bg-brand-700"
      >
        Sign in
      </Link>
    </main>
  );
}
