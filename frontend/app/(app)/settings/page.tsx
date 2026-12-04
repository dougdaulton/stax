import { getTranslations } from "next-intl/server";

import { LanguagePicker } from "@/components/language-picker";
import { PushManager } from "@/components/push-manager";
import { getAiKeyStatus } from "@/lib/ai-config";
import { signOut } from "@/lib/actions";
import { requireUser } from "@/lib/authz";

import { AiKeySettings } from "./settings-ai";

export default async function SettingsPage() {
  const user = await requireUser();
  const aiStatus = user.role === "admin" ? await getAiKeyStatus() : null;
  const t = await getTranslations("stax");

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
        <h1 className="mb-3 text-base font-semibold text-gray-900">{t("settings.title")}</h1>
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between">
            <dt className="text-gray-500">{t("settings.name")}</dt>
            <dd className="font-medium text-gray-900">{user.name ?? t("common.none")}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">{t("settings.email")}</dt>
            <dd className="font-medium text-gray-900">{user.email ?? t("common.none")}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500">{t("settings.role")}</dt>
            <dd className="font-medium text-gray-900">{t(`role.${user.role}`)}</dd>
          </div>
        </dl>
        <p className="mt-4 text-xs text-gray-500">{t("settings.note")}</p>
      </div>

      <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
        <h2 className="mb-1 text-base font-semibold text-gray-900">
          {t("settings.languageTitle")}
        </h2>
        <p className="mb-3 text-xs text-gray-500">{t("settings.languageNote")}</p>
        <LanguagePicker />
      </div>

      {aiStatus ? <AiKeySettings status={aiStatus} /> : null}

      <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-semibold text-gray-900">
          {t("settings.notifications")}
        </h2>
        <PushManager />
      </div>

      <form action={signOut}>
        <button
          type="submit"
          className="w-full rounded-2xl border border-gray-200 bg-white px-5 py-3 text-sm font-medium text-gray-600 shadow-sm hover:bg-gray-50"
        >
          {t("common.signOut")}
        </button>
      </form>
    </div>
  );
}
