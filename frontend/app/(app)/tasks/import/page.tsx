import { requireOwner } from "@/lib/authz";

import { ImportForm } from "./import-form";

export default async function ImportPage() {
  await requireOwner();

  return (
    <main className="w-full">
      <header className="mb-4">
        <h1 className="text-xl font-bold tracking-tight text-gray-900">
          Import a list
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          Paste a raw list — one task per line. Quick-add tokens (@category,
          !p1, $value, #tag, due:, every:) work on every line.
        </p>
      </header>

      <ImportForm />
    </main>
  );
}
