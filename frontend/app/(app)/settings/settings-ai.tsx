"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";

import type { AiKeySource } from "@/lib/ai-config";

import { clearAnthropicKeyAction, setAnthropicKeyAction } from "./actions";

type Props = {
  status: { source: AiKeySource; model: string; canStoreInApp: boolean };
};

const inputCls =
  "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

const codeCls = "rounded bg-gray-100 px-1";
const warnCodeCls = "rounded bg-amber-100 px-1";

export function AiKeySettings({ status }: Props) {
  const t = useTranslations("stax.settings.ai");
  const router = useRouter();
  const [key, setKey] = useState("");
  const [model, setModel] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [pending, startTransition] = useTransition();

  const envManaged = status.source === "env";
  const savedInApp = status.source === "app";

  function onSave() {
    if (pending || key.trim() === "") return;
    setError(null);
    setSaved(false);
    startTransition(async () => {
      const res = await setAnthropicKeyAction(key.trim(), model.trim() || undefined);
      if (res.ok) {
        setKey("");
        setModel("");
        setSaved(true);
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  function onRemove() {
    if (pending) return;
    if (!window.confirm(t("removeConfirm"))) {
      return;
    }
    setError(null);
    startTransition(async () => {
      const res = await clearAnthropicKeyAction();
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="mb-1 text-base font-semibold text-gray-900">{t("title")}</h2>

      {/* Status line */}
      <p className="mb-3 text-sm text-gray-600">
        {envManaged || savedInApp
          ? t.rich(envManaged ? "envManaged" : "savedInApp", {
              model: status.model,
              on: (chunks) => <span className="font-medium text-green-700">{chunks}</span>,
              code: (chunks) => <code className={codeCls}>{chunks}</code>,
            })
          : t.rich("offStatus", {
              off: (chunks) => <span className="font-medium text-gray-500">{chunks}</span>,
            })}
      </p>

      {envManaged ? (
        <p className="text-xs text-gray-500">
          {t.rich("envNote", { code: (chunks) => <code className={codeCls}>{chunks}</code> })}
        </p>
      ) : !status.canStoreInApp ? (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {t.rich("needsEncryption", {
            code: (chunks) => <code className={warnCodeCls}>{chunks}</code>,
          })}
        </p>
      ) : (
        <div className="space-y-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-gray-500">
              {t("keyLabel")}
            </label>
            <input
              type="password"
              value={key}
              onChange={(e) => setKey(e.target.value)}
              placeholder={savedInApp ? t("keyReplacePlaceholder") : "sk-ant-..."}
              autoComplete="off"
              className={inputCls}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-gray-500">
              {t.rich("modelLabel", {
                muted: (chunks) => <span className="text-gray-500">{chunks}</span>,
              })}
            </label>
            <input
              type="text"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder={status.model}
              className={inputCls}
            />
          </div>

          {error ? (
            <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </p>
          ) : null}
          {saved ? (
            <p className="rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-800">
              {t("saved")}
            </p>
          ) : null}

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onSave}
              disabled={pending || key.trim() === ""}
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
            >
              {pending ? t("saving") : savedInApp ? t("replaceKey") : t("saveKey")}
            </button>
            {savedInApp ? (
              <button
                type="button"
                onClick={onRemove}
                disabled={pending}
                className="text-sm font-medium text-red-600 hover:text-red-700 disabled:opacity-60"
              >
                {t("removeKey")}
              </button>
            ) : null}
          </div>
          <p className="text-xs text-gray-500">
            {t("storedNote")}
          </p>
        </div>
      )}
    </div>
  );
}
