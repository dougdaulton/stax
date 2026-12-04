import { PushManager } from "@/components/push-manager";
import { getAiKeyStatus } from "@/lib/ai-config";
import { signOut } from "@/lib/actions";
import { requireUser } from "@/lib/authz";

import { AiKeySettings } from "./settings-ai";

export default async function SettingsPage() {
  const user = await requireUser();
  const aiStatus = user.role === "admin" ? await getAiKeyStatus() : null;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
        <h1 className="mb-3 text-base font-semibold text-gray-900">Settings</h1>
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between">
            <dt className="text-gray-500">Name</dt>
            <dd className="font-medium text-gray-900">{user.name ?? "—"}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">Email</dt>
            <dd className="font-medium text-gray-900">{user.email ?? "—"}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">Role</dt>
            <dd className="font-medium capitalize text-gray-900">{user.role}</dd>
          </div>
        </dl>
        <p className="mt-4 text-xs text-gray-500">
          Profile editing, payment handles, and notification preferences land in
          Phase 3–4. Use the view switcher in the nav to change layouts.
        </p>
      </div>

      {aiStatus ? <AiKeySettings status={aiStatus} /> : null}

      <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-semibold text-gray-900">
          Notifications
        </h2>
        <PushManager />
      </div>

      <form action={signOut}>
        <button
          type="submit"
          className="w-full rounded-2xl border border-gray-200 bg-white px-5 py-3 text-sm font-medium text-gray-600 shadow-sm hover:bg-gray-50"
        >
          Sign out
        </button>
      </form>
    </div>
  );
}
