"use client";

import Link from "next/link";
import { useState, useTransition } from "react";

import type { RecurrenceRule } from "@/lib/recurrence";
import { formatCents, type TaskKind } from "@/lib/task-types";

import { importTasks, previewImport, type ImportRow } from "./actions";

const KINDS: TaskKind[] = ["work", "chore", "opportunity", "project", "pool"];

const PLACEHOLDER = [
  "fix the gate latch",
  "mulch front beds $30 @yard",
  "- buy filters #errands",
  "1. clean gutters !p1 due:sat",
  "[ ] take out trash every:week",
].join("\n");

type DraftRow = {
  key: number;
  title: string;
  category: string | null;
  priority: "p1" | "p2" | "p3";
  valueCents: number | null;
  tags: string[];
  dueDate: string | null;
  recurrence: RecurrenceRule | null;
  kind: TaskKind;
};

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
      {children}
    </span>
  );
}

export function ImportForm() {
  const [text, setText] = useState("");
  const [rows, setRows] = useState<DraftRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [imported, setImported] = useState<number | null>(null);
  const [pending, startTransition] = useTransition();

  // Parsing (list markers, quick-add tokens, due:sat) happens on the server so
  // relative dates use the household's today, not this browser's.
  function onPreview() {
    if (pending) return;
    setError(null);
    startTransition(async () => {
      const res = await previewImport(text);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      const parsed = res.data ?? [];
      if (parsed.length === 0) {
        setError("Nothing to import — paste at least one non-empty line.");
        return;
      }
      setRows(parsed.map((d, key) => ({ key, ...d, kind: "work" })));
    });
  }

  function updateRow(key: number, patch: Partial<DraftRow>) {
    setRows((prev) =>
      prev ? prev.map((r) => (r.key === key ? { ...r, ...patch } : r)) : prev
    );
  }

  function removeRow(key: number) {
    setRows((prev) => (prev ? prev.filter((r) => r.key !== key) : prev));
  }

  function reset() {
    setText("");
    setRows(null);
    setError(null);
    setImported(null);
  }

  function onCommit() {
    if (!rows || rows.length === 0 || pending) return;
    setError(null);
    const payload: ImportRow[] = rows.map((r) => ({
      title: r.title.trim(),
      category: r.category,
      priority: r.priority,
      valueCents: r.valueCents,
      tags: r.tags,
      dueDate: r.dueDate,
      recurrence: r.recurrence,
      kind: r.kind,
    }));
    startTransition(async () => {
      const res = await importTasks(payload);
      if (res.ok) {
        setImported(res.data?.created ?? payload.length);
      } else {
        setError(res.error);
      }
    });
  }

  // ----- Success state -----
  if (imported !== null) {
    return (
      <div className="rounded-2xl border border-gray-200 bg-white p-8 text-center shadow-sm">
        <p className="text-sm font-medium text-gray-900">
          Imported {imported} {imported === 1 ? "task" : "tasks"}
        </p>
        <div className="mt-4 flex items-center justify-center gap-4">
          <Link
            href="/tasks"
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700"
          >
            View tasks
          </Link>
          <button
            type="button"
            onClick={reset}
            className="text-sm font-medium text-brand-600 hover:text-brand-700"
          >
            Import more
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* ----- Paste box ----- */}
      {rows === null ? (
        <div className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={10}
            placeholder={PLACEHOLDER}
            aria-label="Paste a list of tasks, one per line"
            className="w-full resize-y rounded-lg border border-gray-300 bg-white px-3 py-2.5 font-mono text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
          />
          <div className="mt-3 flex items-center justify-between">
            <p className="text-xs text-gray-500">
              One task per line. Bullets, numbering, and checkboxes are
              stripped automatically.
            </p>
            <button
              type="button"
              onClick={onPreview}
              disabled={pending || text.trim() === ""}
              className="shrink-0 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
            >
              {pending ? "Reading…" : "Preview"}
            </button>
          </div>
        </div>
      ) : (
        <>
          {/* ----- Preview rows ----- */}
          <div className="rounded-2xl border border-gray-200 bg-white shadow-sm">
            <ul className="divide-y divide-gray-100">
              {rows.map((row) => (
                <li
                  key={row.key}
                  className="flex flex-col gap-2 p-3 sm:flex-row sm:items-center sm:gap-3"
                >
                  <input
                    type="text"
                    value={row.title}
                    onChange={(e) =>
                      updateRow(row.key, { title: e.target.value })
                    }
                    aria-label="Task title"
                    className="w-full flex-1 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                  />

                  {(row.category ||
                    row.priority !== "p2" ||
                    row.valueCents != null ||
                    row.dueDate ||
                    row.recurrence ||
                    row.tags.length > 0) && (
                    <div className="flex flex-wrap items-center gap-1.5">
                      {row.category && <Chip>@{row.category}</Chip>}
                      {row.priority !== "p2" && <Chip>!{row.priority}</Chip>}
                      {row.valueCents != null && (
                        <Chip>{formatCents(row.valueCents)}</Chip>
                      )}
                      {row.dueDate && <Chip>due {row.dueDate}</Chip>}
                      {row.recurrence && <Chip>every {row.recurrence}</Chip>}
                      {row.tags.map((t) => (
                        <Chip key={t}>#{t}</Chip>
                      ))}
                    </div>
                  )}

                  <div className="flex items-center gap-2">
                    <select
                      value={row.kind}
                      onChange={(e) =>
                        updateRow(row.key, {
                          kind: e.target.value as TaskKind,
                        })
                      }
                      aria-label="Task kind"
                      className="rounded-lg border border-gray-300 bg-white px-2 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                    >
                      {KINDS.map((k) => (
                        <option key={k} value={k}>
                          {k}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => removeRow(row.key)}
                      aria-label={`Remove "${row.title}"`}
                      className="rounded-lg px-2 py-1 text-lg leading-none text-gray-500 hover:bg-gray-100 hover:text-gray-600"
                    >
                      &times;
                    </button>
                  </div>
                </li>
              ))}
            </ul>
            {rows.length === 0 && (
              <p className="p-6 text-center text-sm text-gray-500">
                All rows removed — go back and paste again.
              </p>
            )}
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onCommit}
              disabled={pending || rows.length === 0 || rows.some((r) => r.title.trim() === "")}
              className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
            >
              {pending
                ? "Importing…"
                : `Add ${rows.length} ${rows.length === 1 ? "task" : "tasks"}`}
            </button>
            <button
              type="button"
              onClick={() => setRows(null)}
              disabled={pending}
              className="text-sm font-medium text-gray-500 hover:text-gray-700 disabled:opacity-60"
            >
              Back to paste
            </button>
          </div>
        </>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      )}

      <Link
        href="/tasks"
        className="inline-block text-sm text-brand-600 hover:text-brand-700"
      >
        &larr; Back to tasks
      </Link>
    </div>
  );
}
