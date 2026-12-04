"use client";

/**
 * Owner's review queue for pending pool claims. One card per claim:
 * who's asking, their message, the requested jobs with values, and
 * Approve / Decline (decline reveals an optional reply first).
 */
import { format, parseISO } from "date-fns";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { ClaimDTO } from "@/lib/pool";
import { formatCents } from "@/lib/task-types";

import { approveClaim, declineClaim } from "./actions";

function ClaimCard({ claim }: { claim: ClaimDTO }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [declining, setDeclining] = useState(false);
  const [reply, setReply] = useState("");
  const [error, setError] = useState<string | null>(null);

  function onApprove() {
    setError(null);
    startTransition(async () => {
      const res = await approveClaim(claim.id);
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  function onConfirmDecline() {
    setError(null);
    startTransition(async () => {
      const res = await declineClaim(claim.id, reply.trim() || undefined);
      if (res.ok) router.refresh();
      else setError(res.error);
    });
  }

  const n = claim.tasks.length;

  return (
    <div
      className={`rounded-2xl border border-gray-200 bg-white p-4 shadow-sm transition-opacity ${
        pending ? "opacity-50" : ""
      }`}
    >
      <div className="flex items-baseline justify-between gap-2">
        <p className="truncate text-sm font-semibold text-gray-900">
          {claim.claimerName ?? "Someone"} wants {n} job{n === 1 ? "" : "s"}
        </p>
        <span className="shrink-0 text-xs text-gray-500">
          {format(parseISO(claim.createdAt), "EEE MMM d")}
        </span>
      </div>

      {claim.message ? (
        <p className="mt-2 border-l-2 border-gray-200 pl-2.5 text-sm italic text-gray-600">
          &ldquo;{claim.message}&rdquo;
        </p>
      ) : null}

      <ul className="mt-3 space-y-1">
        {claim.tasks.map((t) => (
          <li
            key={t.id}
            className="flex items-baseline justify-between gap-2 text-sm"
          >
            <span className="min-w-0 truncate text-gray-700">{t.title}</span>
            {t.valueCents != null ? (
              <span className="shrink-0 font-semibold text-green-700">
                {formatCents(t.valueCents)}
              </span>
            ) : null}
          </li>
        ))}
      </ul>
      {claim.totalCents > 0 ? (
        <p className="mt-2 flex items-baseline justify-between border-t border-gray-100 pt-2 text-sm">
          <span className="font-medium text-gray-500">Total</span>
          <span className="font-bold text-green-700">
            {formatCents(claim.totalCents)}
          </span>
        </p>
      ) : null}

      {error ? (
        <p role="alert" className="mt-2 text-xs font-medium text-red-600">
          {error}
        </p>
      ) : null}

      {!declining ? (
        <div className="mt-3 flex gap-2">
          <button
            type="button"
            disabled={pending}
            onClick={onApprove}
            className="flex-1 rounded-xl bg-brand-600 px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
          >
            {pending ? "Approving…" : "Approve"}
          </button>
          <button
            type="button"
            disabled={pending}
            onClick={() => setDeclining(true)}
            className="flex-1 rounded-xl border border-gray-300 bg-white px-4 py-3 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-60"
          >
            Decline
          </button>
        </div>
      ) : (
        <div className="mt-3">
          <input
            type="text"
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            maxLength={500}
            placeholder="Optional reply — e.g. saving these for the weekend"
            className="w-full rounded-xl border border-gray-200 px-3 py-2.5 text-sm text-gray-900 placeholder:text-gray-500 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
          />
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              disabled={pending}
              onClick={() => setDeclining(false)}
              className="rounded-xl border border-gray-300 bg-white px-4 py-3 text-sm font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-60"
            >
              Back
            </button>
            <button
              type="button"
              disabled={pending}
              onClick={onConfirmDecline}
              className="flex-1 rounded-xl border border-red-200 bg-white px-4 py-3 text-sm font-semibold text-red-600 hover:bg-red-50 disabled:opacity-60"
            >
              {pending ? "Declining…" : "Confirm decline"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function ClaimsPanel({ claims }: { claims: ClaimDTO[] }) {
  if (claims.length === 0) return null;

  return (
    <section className="mt-5">
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">
        Requests ({claims.length})
      </h2>
      <div className="space-y-3">
        {claims.map((c) => (
          <ClaimCard key={c.id} claim={c} />
        ))}
      </div>
    </section>
  );
}
