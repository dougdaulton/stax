"use client";

import { useState } from "react";

import { api, ApiError } from "@/lib/api/client";

type InviteResult = {
  acceptUrl: string;
  smsBody: string;
  invite: { name: string | null; email: string | null; emailSent: boolean };
};

const PAYMENT_METHODS = ["venmo", "paypal", "cashapp", "zelle", "cash"] as const;

export function InviteForm() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<InviteResult | null>(null);
  const [copied, setCopied] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    setCopied(false);

    const form = event.currentTarget;
    const fd = new FormData(form);
    const payload = {
      name: String(fd.get("name") ?? ""),
      email: String(fd.get("email") ?? ""),
      phone: String(fd.get("phone") ?? ""),
      paymentMethod: fd.get("paymentMethod")
        ? String(fd.get("paymentMethod"))
        : undefined,
      paymentHandle: String(fd.get("paymentHandle") ?? ""),
    };

    try {
      setResult(
        await api<InviteResult>("/api/v1/invites", { method: "POST", body: payload })
      );
      form.reset();
    } catch (err) {
      // The backend's message (e.g. "Provide at least an email or a phone number").
      setError(
        err instanceof ApiError ? err.message : "Network error — please try again."
      );
    } finally {
      setPending(false);
    }
  }

  async function copyLink() {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(result.acceptUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard unavailable (e.g. http) — user can long-press the link.
    }
  }

  const inputCls =
    "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="mb-3 text-base font-semibold text-gray-900">
        Invite someone
      </h2>

      {result ? (
        <div className="mb-4 rounded-lg border border-brand-100 bg-brand-50 p-3">
          <p className="mb-2 text-sm font-medium text-brand-900">
            Invite created{result.invite.emailSent ? " and emailed" : ""}.
            Share this link:
          </p>
          <p className="mb-3 break-all rounded bg-white px-2 py-1.5 text-xs text-gray-700">
            {result.acceptUrl}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={copyLink}
              className="flex-1 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50"
            >
              {copied ? "Copied!" : "Copy link"}
            </button>
            <a
              href={`sms:?&body=${encodeURIComponent(result.smsBody)}`}
              className="flex-1 rounded-lg bg-brand-600 px-3 py-2 text-center text-sm font-medium text-white hover:bg-brand-700"
            >
              Text it
            </a>
          </div>
        </div>
      ) : null}

      {error ? (
        <p
          role="alert"
          className="mb-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      ) : null}

      <form onSubmit={onSubmit} className="space-y-3">
        <input name="name" required placeholder="Name" className={inputCls} />
        <input
          name="email"
          type="email"
          placeholder="Email (optional)"
          className={inputCls}
        />
        <input
          name="phone"
          type="tel"
          placeholder="Phone (optional)"
          className={inputCls}
        />
        <div className="flex gap-2">
          <select
            name="paymentMethod"
            defaultValue=""
            className={`${inputCls} flex-1`}
          >
            <option value="">Pay via…</option>
            {PAYMENT_METHODS.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
          <input
            name="paymentHandle"
            placeholder="@handle"
            className={`${inputCls} flex-1`}
          />
        </div>
        <p className="text-xs text-gray-500">
          Email or phone is required — email sends the invite automatically.
        </p>
        <button
          type="submit"
          disabled={pending}
          className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? "Creating invite…" : "Create invite"}
        </button>
      </form>
    </div>
  );
}
