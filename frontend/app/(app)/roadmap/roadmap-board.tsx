"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Badge, type BadgeTone } from "@/components/badge-ui";
import type { RoadmapItemDTO, RoadmapStatus } from "@/lib/roadmap";

import { proposeRoadmapItem, setRoadmapStatus, voteRoadmapItem } from "./actions";

const STATUSES: RoadmapStatus[] = ["proposed", "planned", "building", "shipped", "declined"];

const STATUS_TONE: Record<RoadmapStatus, BadgeTone> = {
  proposed: "neutral",
  planned: "brand",
  building: "amber",
  shipped: "green",
  declined: "muted",
};

const inputCls =
  "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

export function RoadmapBoard({
  items,
  isAdmin,
}: {
  items: RoadmapItemDTO[];
  isAdmin: boolean;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");

  function run(fn: () => Promise<{ ok: boolean; error?: string }>, after?: () => void) {
    setError(null);
    startTransition(async () => {
      const res = await fn();
      if (!res.ok) {
        setError(res.error ?? "Something went wrong");
        return;
      }
      after?.();
      router.refresh();
    });
  }

  function vote(item: RoadmapItemDTO, dir: 1 | -1) {
    // Tapping your current vote again takes it back.
    run(() => voteRoadmapItem(item.id, item.myVote === dir ? 0 : dir));
  }

  function propose(e: React.FormEvent) {
    e.preventDefault();
    if (title.trim() === "") return;
    run(
      () => proposeRoadmapItem(title.trim(), description.trim()),
      () => {
        setTitle("");
        setDescription("");
      }
    );
  }

  return (
    <div className="space-y-4">
      <form
        onSubmit={propose}
        className="space-y-2 rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
      >
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Suggest a feature…"
          maxLength={120}
          className={inputCls}
          disabled={pending}
        />
        {title.trim() !== "" ? (
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Why it would help (optional)"
            maxLength={2000}
            rows={2}
            className={inputCls}
            disabled={pending}
          />
        ) : null}
        <button
          type="submit"
          disabled={pending || title.trim() === ""}
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
        >
          {pending ? "Saving…" : "Suggest"}
        </button>
      </form>

      {error ? (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      ) : null}

      {items.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-gray-200 bg-white px-4 py-10 text-center text-sm text-gray-500">
          No ideas yet — suggest the first one above.
        </p>
      ) : (
        <ul className="space-y-2">
          {items.map((item) => (
            <li
              key={item.id}
              className="flex gap-3 rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
            >
              <div className="flex shrink-0 flex-col items-center gap-0.5">
                <button
                  type="button"
                  aria-label="Vote up"
                  aria-pressed={item.myVote === 1}
                  disabled={pending}
                  onClick={() => vote(item, 1)}
                  className={`rounded-md px-2 py-0.5 text-sm ${
                    item.myVote === 1 ? "bg-brand-50 text-brand-700" : "text-gray-500 hover:bg-gray-100"
                  }`}
                >
                  ▲
                </button>
                <span className="text-sm font-semibold text-gray-900">{item.score}</span>
                <button
                  type="button"
                  aria-label="Vote down"
                  aria-pressed={item.myVote === -1}
                  disabled={pending}
                  onClick={() => vote(item, -1)}
                  className={`rounded-md px-2 py-0.5 text-sm ${
                    item.myVote === -1 ? "bg-red-50 text-red-700" : "text-gray-500 hover:bg-gray-100"
                  }`}
                >
                  ▼
                </button>
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-2">
                  <h3 className="text-sm font-semibold text-gray-900">{item.title}</h3>
                  {isAdmin ? (
                    <select
                      value={item.status}
                      disabled={pending}
                      onChange={(e) =>
                        run(() => setRoadmapStatus(item.id, e.target.value as RoadmapStatus))
                      }
                      aria-label="Status"
                      className="shrink-0 rounded-md border border-gray-200 px-1.5 py-0.5 text-xs capitalize"
                    >
                      {STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <Badge tone={STATUS_TONE[item.status]} className="shrink-0 capitalize">
                      {item.status}
                    </Badge>
                  )}
                </div>
                {item.description ? (
                  <p className="mt-1 text-sm text-gray-600">{item.description}</p>
                ) : null}
                <p className="mt-1 text-xs text-gray-500">
                  {item.up} up · {item.down} down
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
