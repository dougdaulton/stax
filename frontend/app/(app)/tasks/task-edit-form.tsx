"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { deleteTask, updateTask } from "@/app/(app)/tasks/actions";
import { requiresDelayConsequence } from "@/lib/matrix";
import { isRecurrenceRule, RECURRENCE_RULES, recurrenceLabel } from "@/lib/recurrence";
import type {
  Priority,
  PrioritizationModel,
  TaskDTO,
  TaskFormData,
  TaskKind,
} from "@/lib/task-types";

const WEEKDAY_CHIPS = ["S", "M", "T", "W", "T", "F", "S"];

const KINDS: { value: TaskKind; label: string }[] = [
  { value: "work", label: "Work — assign it out" },
  { value: "pool", label: "Pool — open for claims" },
  { value: "opportunity", label: "Opportunity — paid development" },
  { value: "chore", label: "Chore — family recurring" },
  { value: "project", label: "Project — internal" },
];

const inputCls =
  "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";
const labelCls = "mb-1 block text-xs font-medium text-gray-600";

export function TaskEditForm({
  task,
  categories,
}: {
  task: TaskDTO;
  categories: string[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  // Controlled (rather than defaultChecked/defaultValue) because the
  // Triage-mode delay-consequence field's visibility depends on both of
  // these live, and its text must survive toggling the model back and forth
  // without being destroyed.
  const [urgent, setUrgent] = useState(task.urgent);
  const [prioritizationModel, setPrioritizationModel] =
    useState<PrioritizationModel>(task.prioritizationModel);
  const [delayConsequence, setDelayConsequence] = useState(
    task.delayConsequence ?? ""
  );

  const delayConsequenceRequired = requiresDelayConsequence(
    prioritizationModel,
    urgent
  );

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSaved(false);

    const fd = new FormData(event.currentTarget);

    const title = String(fd.get("title") ?? "").trim();
    if (!title) {
      setError("Title is required.");
      return;
    }

    const trimmedDelayConsequence = delayConsequence.trim();
    if (delayConsequenceRequired && !trimmedDelayConsequence) {
      setError(
        "Explain the downstream consequences of delay before marking this urgent under the Triage Matrix."
      );
      return;
    }

    const priorityRaw = String(fd.get("priority") ?? "p2");
    const priority: Priority =
      priorityRaw === "p1" || priorityRaw === "p3" ? priorityRaw : "p2";

    const kindRaw = String(fd.get("kind") ?? "work");
    const kind: TaskKind = (KINDS.some((k) => k.value === kindRaw)
      ? kindRaw
      : "work") as TaskKind;

    const valueRaw = String(fd.get("value") ?? "").trim();
    let valueCents: number | null = null;
    if (valueRaw !== "") {
      const dollars = Number(valueRaw);
      if (!Number.isFinite(dollars) || dollars < 0) {
        setError("Value must be a positive dollar amount.");
        return;
      }
      valueCents = Math.round(dollars * 100);
    }

    const recurrenceRaw = String(fd.get("recurrenceRule") ?? "");
    const notes = String(fd.get("notes") ?? "").trim();
    const category = String(fd.get("category") ?? "").trim();
    const dueDate = String(fd.get("dueDate") ?? "").trim();

    const tags = String(fd.get("tags") ?? "")
      .split(",")
      .map((t) => t.trim().replace(/^#/, "").toLowerCase())
      .filter(Boolean);

    const daysOfWeek = fd
      .getAll("daysOfWeek")
      .map((v) => Number(v))
      .filter((n) => Number.isInteger(n) && n >= 0 && n <= 6);

    const data: TaskFormData = {
      title,
      notes: notes || null,
      category: category || null,
      kind,
      priority,
      valueCents,
      dueDate: dueDate || null,
      recurrenceRule: isRecurrenceRule(recurrenceRaw) ? recurrenceRaw : null,
      daysOfWeek: daysOfWeek.length ? daysOfWeek : null,
      urgent,
      prioritizationModel,
      delayConsequence: trimmedDelayConsequence || null,
      photoRequired: fd.get("photoRequired") === "on",
      tags,
    };

    startTransition(async () => {
      const res = await updateTask(task.id, data);
      if (res.ok) {
        setSaved(true);
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <form
      onSubmit={onSubmit}
      className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm"
    >
      <h2 className="mb-4 text-base font-semibold text-gray-900">Edit task</h2>

      <div className="space-y-4">
        <div>
          <label htmlFor="task-title" className={labelCls}>
            Title
          </label>
          <input
            id="task-title"
            name="title"
            required
            defaultValue={task.title}
            className={inputCls}
          />
        </div>

        <div>
          <label htmlFor="task-notes" className={labelCls}>
            Notes
          </label>
          <textarea
            id="task-notes"
            name="notes"
            rows={3}
            defaultValue={task.notes ?? ""}
            className={inputCls}
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="task-category" className={labelCls}>
              Category
            </label>
            <input
              id="task-category"
              name="category"
              list="task-category-options"
              defaultValue={task.category ?? ""}
              placeholder="e.g. yard"
              className={inputCls}
            />
            <datalist id="task-category-options">
              {categories.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
          </div>
          <div>
            <label htmlFor="task-kind" className={labelCls}>
              Type
            </label>
            <select
              id="task-kind"
              name="kind"
              defaultValue={task.kind}
              className={inputCls}
            >
              {KINDS.map((k) => (
                <option key={k.value} value={k.value}>
                  {k.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="task-priority" className={labelCls}>
              Priority
            </label>
            <select
              id="task-priority"
              name="priority"
              defaultValue={task.priority}
              className={inputCls}
            >
              <option value="p1">P1 — urgent</option>
              <option value="p2">P2 — normal</option>
              <option value="p3">P3 — low</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="task-value" className={labelCls}>
              Value ($)
            </label>
            <input
              id="task-value"
              name="value"
              type="number"
              min="0"
              step="0.01"
              inputMode="decimal"
              placeholder="0.00"
              defaultValue={
                task.valueCents != null ? String(task.valueCents / 100) : ""
              }
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="task-due" className={labelCls}>
              Due date
            </label>
            <input
              id="task-due"
              name="dueDate"
              type="date"
              defaultValue={task.dueDate ?? ""}
              className={inputCls}
            />
          </div>
        </div>

        <div>
          <label htmlFor="task-recurrence" className={labelCls}>
            Repeats
          </label>
          <select
            id="task-recurrence"
            name="recurrenceRule"
            defaultValue={task.recurrenceRule ?? ""}
            className={inputCls}
          >
            <option value="">None</option>
            {RECURRENCE_RULES.map((rule) => (
              <option key={rule} value={rule}>
                {recurrenceLabel(rule)}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className={labelCls}>Scheduled days (optional)</label>
          <div className="flex flex-wrap gap-1.5">
            {WEEKDAY_CHIPS.map((letter, day) => (
              <label key={day} className="cursor-pointer">
                <input
                  type="checkbox"
                  name="daysOfWeek"
                  value={day}
                  defaultChecked={task.daysOfWeek?.includes(day) ?? false}
                  className="peer sr-only"
                />
                <span className="flex size-8 items-center justify-center rounded-full border border-gray-300 text-xs font-semibold text-gray-600 peer-checked:border-brand-600 peer-checked:bg-brand-600 peer-checked:text-white">
                  {letter}
                </span>
              </label>
            ))}
          </div>
          <p className="mt-1 text-xs text-gray-500">
            Additive alongside Repeats above — shown as a strip on the card.
          </p>
        </div>

        <div>
          <label htmlFor="task-tags" className={labelCls}>
            Tags (comma-separated)
          </label>
          <input
            id="task-tags"
            name="tags"
            defaultValue={task.tags.map((t) => t.name).join(", ")}
            placeholder="fall-prep, urgent"
            className={inputCls}
          />
        </div>

        <label className="flex items-center gap-2 text-sm text-gray-700">
          <input
            type="checkbox"
            name="photoRequired"
            defaultChecked={task.photoRequired}
            className="size-4 rounded border-gray-300 accent-brand-600"
          />
          Photo required to complete
        </label>

        <label className="flex items-center gap-2 text-sm text-gray-700">
          <input
            type="checkbox"
            name="urgent"
            checked={urgent}
            onChange={(e) => setUrgent(e.target.checked)}
            className="size-4 rounded border-gray-300 accent-red-600"
          />
          Urgent — needs attention now, independent of due date
        </label>

        <div>
          <label className={labelCls}>Prioritization model</label>
          <div className="inline-flex rounded-lg border border-gray-300 p-0.5">
            <button
              type="button"
              onClick={() => setPrioritizationModel("eisenhower")}
              className={
                prioritizationModel === "eisenhower"
                  ? "rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white"
                  : "rounded-md px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100"
              }
            >
              Eisenhower Matrix
            </button>
            <button
              type="button"
              onClick={() => setPrioritizationModel("triage")}
              className={
                prioritizationModel === "triage"
                  ? "rounded-md bg-brand-600 px-3 py-1.5 text-sm font-medium text-white"
                  : "rounded-md px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100"
              }
            >
              Triage Matrix
            </button>
          </div>
          <p className="mt-1 text-xs text-gray-500">
            Eisenhower: Important × Urgent, for time-bound work. Triage:
            Important × Cost-of-delay, for undated backlog work.
          </p>
        </div>

        {prioritizationModel === "triage" && urgent ? (
          <div>
            <label htmlFor="task-delay-consequence" className={labelCls}>
              Downstream consequences of delay
              {delayConsequenceRequired ? (
                <span className="text-red-600"> *</span>
              ) : null}
            </label>
            <textarea
              id="task-delay-consequence"
              rows={3}
              value={delayConsequence}
              onChange={(e) => setDelayConsequence(e.target.value)}
              placeholder="What happens if this doesn't get done soon?"
              className={inputCls}
            />
            {delayConsequenceRequired && !delayConsequence.trim() ? (
              <p className="mt-1 text-xs text-red-600">Required</p>
            ) : null}
          </div>
        ) : null}
      </div>

      {error ? (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      ) : null}

      <div className="mt-4 flex items-center gap-3">
        <button
          type="submit"
          disabled={pending}
          className="flex-1 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? "Saving…" : "Save changes"}
        </button>
        {saved && !pending ? (
          <span className="text-sm font-medium text-green-700">Saved</span>
        ) : null}
      </div>
    </form>
  );
}

export function DeleteTaskButton({ taskId }: { taskId: string }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function onDelete() {
    if (!window.confirm("Delete this task? This cannot be undone.")) return;
    setError(null);
    startTransition(async () => {
      const res = await deleteTask(taskId);
      if (res.ok) {
        router.push("/tasks");
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div>
      <button
        type="button"
        disabled={pending}
        onClick={onDelete}
        className="w-full rounded-lg border border-red-200 bg-white px-4 py-2 text-sm font-medium text-red-600 shadow-sm hover:bg-red-50 disabled:opacity-60"
      >
        {pending ? "Deleting…" : "Delete task"}
      </button>
      {error ? (
        <p
          role="alert"
          className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      ) : null}
    </div>
  );
}
