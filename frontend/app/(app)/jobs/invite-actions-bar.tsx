"use client";

/**
 * Invitee response controls for a work-day card on /jobs:
 * Accept / Can't make it / Suggest another day (reveals a date input +
 * optional note). Responses can be changed until the owner reschedules
 * or cancels.
 */
import { format, parseISO } from "date-fns";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { WorkDayInviteStatus } from "@/lib/workdays";

import { respondToWorkDay } from "../workdays/actions";

function todayStr(): string {
  return format(new Date(), "yyyy-MM-dd");
}

export function InviteActionsBar({
  workBlockId,
  myStatus,
  myCounterDate,
}: {
  workBlockId: string;
  myStatus: WorkDayInviteStatus;
  myCounterDate: string | null;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [showCounter, setShowCounter] = useState(false);
  const [counterDate, setCounterDate] = useState(myCounterDate ?? "");
  const [counterNote, setCounterNote] = useState("");

  function respond(
    response: "accepted" | "declined" | "countered",
    date?: string,
    note?: string
  ) {
    setError(null);
    startTransition(async () => {
      const res = await respondToWorkDay(workBlockId, response, date, note);
      if (res.ok) {
        setShowCounter(false);
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div className="mt-3">
      {myStatus === "accepted" ? (
        <p className="mb-2 text-xs font-semibold text-green-700">
          ✅ You&apos;re in. Change your mind below.
        </p>
      ) : myStatus === "declined" ? (
        <p className="mb-2 text-xs font-semibold text-red-600">
          ❌ You said you can&apos;t make it.
        </p>
      ) : myStatus === "countered" && myCounterDate ? (
        <p className="mb-2 text-xs font-semibold text-amber-700">
          🔄 You suggested {format(parseISO(myCounterDate), "EEE MMM d")}.
        </p>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={pending || myStatus === "accepted"}
          onClick={() => respond("accepted")}
          className="flex-1 rounded-xl bg-brand-600 px-4 py-3 text-sm font-semibold text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? "Saving…" : "Accept"}
        </button>
        <button
          type="button"
          disabled={pending || myStatus === "declined"}
          onClick={() => respond("declined")}
          className="flex-1 rounded-xl border border-gray-300 bg-white px-4 py-3 text-sm font-semibold text-gray-700 transition-colors hover:border-red-300 hover:text-red-600 disabled:opacity-60"
        >
          Can&apos;t make it
        </button>
        <button
          type="button"
          disabled={pending}
          onClick={() => setShowCounter((s) => !s)}
          aria-expanded={showCounter}
          className="flex-1 rounded-xl border border-gray-300 bg-white px-4 py-3 text-sm font-semibold text-gray-700 transition-colors hover:border-amber-400 hover:text-amber-700 disabled:opacity-60"
        >
          Suggest another day
        </button>
      </div>

      {showCounter ? (
        <div className="mt-2 space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-3">
          <input
            type="date"
            value={counterDate}
            min={todayStr()}
            onChange={(e) => setCounterDate(e.target.value)}
            className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none"
          />
          <input
            type="text"
            value={counterNote}
            maxLength={2000}
            placeholder="Optional note — e.g. 'Can't Sat, free all Sunday'"
            onChange={(e) => setCounterNote(e.target.value)}
            className="w-full rounded-xl border border-gray-300 bg-white px-3 py-2.5 text-sm focus:border-brand-600 focus:outline-none"
          />
          <button
            type="button"
            disabled={pending || !counterDate}
            onClick={() => respond("countered", counterDate, counterNote)}
            className="w-full rounded-xl bg-amber-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-700 disabled:opacity-60"
          >
            {pending ? "Sending…" : "Send"}
          </button>
        </div>
      ) : null}

      {error ? (
        <p role="alert" className="mt-2 text-xs font-medium text-red-600">
          {error}
        </p>
      ) : null}
    </div>
  );
}
