"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import type { TagDTO } from "@/lib/task-types";

const STATUS_PILLS = [
  { value: "open", label: "Open" },
  { value: "backlog", label: "Backlog" },
  { value: "in_progress", label: "In progress" },
  { value: "done", label: "Done" },
  { value: "all", label: "All" },
] as const;

const SORT_OPTIONS = [
  { value: "score", label: "Smart order" },
  { value: "due", label: "Due date" },
  { value: "created", label: "Newest" },
  { value: "value", label: "Value" },
] as const;

const selectCls =
  "shrink-0 rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-xs font-medium text-gray-700 outline-none focus:border-brand-500";

export function FilterBar({
  categories,
  tags,
}: {
  categories: string[];
  tags: TagDTO[];
}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const setParams = useCallback(
    (updates: Record<string, string | null>) => {
      const params = new URLSearchParams(searchParams.toString());
      for (const [key, value] of Object.entries(updates)) {
        if (value === null || value === "") params.delete(key);
        else params.set(key, value);
      }
      const qs = params.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [pathname, router, searchParams]
  );

  const status = searchParams.get("status") ?? "open";
  const priority = searchParams.get("priority") ?? "";
  const category = searchParams.get("category") ?? "";
  const tag = searchParams.get("tag") ?? "";
  const sort = searchParams.get("sort") ?? "score";
  const needs = searchParams.get("needs") === "1";

  // Debounced search input
  const [q, setQ] = useState(searchParams.get("q") ?? "");
  useEffect(() => {
    const current = searchParams.get("q") ?? "";
    const next = q.trim();
    if (next === current) return;
    const t = setTimeout(() => setParams({ q: next || null }), 300);
    return () => clearTimeout(t);
  }, [q, searchParams, setParams]);

  return (
    <div className="space-y-2">
      <div className="-mx-1 flex items-center gap-1.5 overflow-x-auto px-1 pb-0.5">
        {STATUS_PILLS.map((pill) => (
          <button
            key={pill.value}
            type="button"
            onClick={() =>
              setParams({ status: pill.value === "open" ? null : pill.value })
            }
            className={
              status === pill.value
                ? "shrink-0 whitespace-nowrap rounded-full bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm"
                : "shrink-0 whitespace-nowrap rounded-full border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50"
            }
          >
            {pill.label}
          </button>
        ))}
        <button
          type="button"
          onClick={() => setParams({ needs: needs ? null : "1" })}
          aria-pressed={needs}
          className={
            needs
              ? "shrink-0 whitespace-nowrap rounded-full border border-brand-600 bg-brand-50 px-3 py-1.5 text-xs font-semibold text-brand-700"
              : "shrink-0 whitespace-nowrap rounded-full border border-dashed border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-500 hover:bg-gray-50"
          }
        >
          Needs assignment
        </button>
      </div>

      <div className="-mx-1 flex items-center gap-1.5 overflow-x-auto px-1 pb-0.5">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search…"
          aria-label="Search tasks"
          className="w-36 shrink-0 rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-xs outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
        />
        <select
          value={priority}
          onChange={(e) => setParams({ priority: e.target.value || null })}
          aria-label="Filter by priority"
          className={selectCls}
        >
          <option value="">Any priority</option>
          <option value="p1">P1 — urgent</option>
          <option value="p2">P2 — normal</option>
          <option value="p3">P3 — low</option>
        </select>
        <select
          value={category}
          onChange={(e) => setParams({ category: e.target.value || null })}
          aria-label="Filter by category"
          className={selectCls}
        >
          <option value="">Any category</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select
          value={tag}
          onChange={(e) => setParams({ tag: e.target.value || null })}
          aria-label="Filter by tag"
          className={selectCls}
        >
          <option value="">Any tag</option>
          {tags.map((t) => (
            <option key={t.id} value={t.name}>
              #{t.name}
            </option>
          ))}
        </select>
        <select
          value={sort}
          onChange={(e) =>
            setParams({ sort: e.target.value === "score" ? null : e.target.value })
          }
          aria-label="Sort tasks"
          className={selectCls}
        >
          {SORT_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
