"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding)
    .replace(/-/g, "+")
    .replace(/_/g, "/");
  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(new ArrayBuffer(rawData.length));
  for (let i = 0; i < rawData.length; i += 1) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

function isIos(): boolean {
  return /iPad|iPhone|iPod/.test(navigator.userAgent);
}

function isStandalone(): boolean {
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

type PushState =
  | "loading" // determining capability/subscription
  | "unsupported" // no SW / no PushManager (e.g. dev build)
  | "ios-install" // iOS Safari but not installed to Home Screen
  | "denied" // permission previously denied
  | "subscribed"
  | "unsubscribed"
  | "no-key"; // server has no VAPID keys configured

export function PushManager() {
  const t = useTranslations("stax.push");
  const [state, setState] = useState<PushState>("loading");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function detect() {
      if (isIos() && !isStandalone()) {
        setState("ios-install");
        return;
      }
      if (
        !("serviceWorker" in navigator) ||
        !("PushManager" in window) ||
        !("Notification" in window)
      ) {
        setState("unsupported");
        return;
      }
      try {
        const reg = await navigator.serviceWorker.getRegistration();
        if (cancelled) return;
        if (!reg) {
          // Serwist is disabled in dev, so no registration exists.
          setState("unsupported");
          return;
        }
        const sub = await reg.pushManager.getSubscription();
        if (cancelled) return;
        if (sub) {
          setState("subscribed");
        } else if (Notification.permission === "denied") {
          setState("denied");
        } else {
          setState("unsubscribed");
        }
      } catch {
        if (!cancelled) setState("unsupported");
      }
    }

    void detect();
    return () => {
      cancelled = true;
    };
  }, []);

  const enable = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/v1/push/subscribe");
      const { publicKey } = (await res.json()) as { publicKey: string | null };
      if (!publicKey) {
        setState("no-key");
        return;
      }

      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        setState("denied");
        return;
      }

      const reg = await navigator.serviceWorker.getRegistration();
      if (!reg) {
        setState("unsupported");
        return;
      }

      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(publicKey),
      });

      const save = await fetch("/api/v1/push/subscribe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subscription: sub.toJSON() }),
      });
      if (!save.ok) throw new Error("Failed to save subscription");

      setState("subscribed");
    } catch {
      setError(t("enableFailed"));
    } finally {
      setBusy(false);
    }
  }, [t]);

  const disable = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const reg = await navigator.serviceWorker.getRegistration();
      const sub = await reg?.pushManager.getSubscription();
      if (sub) {
        const endpoint = sub.endpoint;
        await sub.unsubscribe();
        await fetch("/api/v1/push/subscribe", {
          method: "DELETE",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ endpoint }),
        });
      }
      setState("unsubscribed");
    } catch {
      setError(t("disableFailed"));
    } finally {
      setBusy(false);
    }
  }, [t]);

  if (state === "loading") {
    return <p className="text-sm text-gray-500">{t("checking")}</p>;
  }

  if (state === "ios-install") {
    return (
      <p className="text-sm text-gray-500">
        {t.rich("iosInstall", {
          b: (chunks) => <span className="font-medium">{chunks}</span>,
        })}
      </p>
    );
  }

  if (state === "unsupported") {
    return (
      <p className="text-sm text-gray-500">
        {t("unsupported")}
      </p>
    );
  }

  if (state === "no-key") {
    return (
      <p className="text-sm text-gray-500">
        {t("noKey")}
      </p>
    );
  }

  if (state === "denied") {
    return (
      <p className="text-sm text-gray-500">
        {t("denied")}
      </p>
    );
  }

  return (
    <div className="space-y-2">
      {state === "subscribed" ? (
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-2 text-sm font-medium text-gray-900">
            <span className="h-2 w-2 rounded-full bg-green-500" />
            {t("on")}
          </span>
          <button
            type="button"
            onClick={() => void disable()}
            disabled={busy}
            className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-50"
          >
            {busy ? t("turningOff") : t("turnOff")}
          </button>
        </div>
      ) : (
        <div className="flex items-center justify-between">
          <span className="text-sm text-gray-500">
            {t("pitch")}
          </span>
          <button
            type="button"
            onClick={() => void enable()}
            disabled={busy}
            className="rounded-lg bg-brand-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
          >
            {busy ? t("enabling") : t("enable")}
          </button>
        </div>
      )}
      {error ? <p className="text-xs text-red-600">{error}</p> : null}
    </div>
  );
}
