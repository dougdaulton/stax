import Link from "next/link";
import { redirect } from "next/navigation";

import { requireUser } from "@/lib/authz";
import { getAllTags, getCategories, getMasterTasks } from "@/lib/task-queries";
import type { Priority, TaskFilters, TaskStatus } from "@/lib/task-types";

import { FilterBar } from "./filter-bar";
import { QuickAddBar } from "./quick-add-bar";
import { TaskList } from "./task-list";

type SearchParams = Record<string, string | string[] | undefined>;

function first(v: string | string[] | undefined): string | undefined {
  return Array.isArray(v) ? v[0] : v;
}

const STATUS_VALUES = [
  "open",
  "all",
  "backlog",
  "assigned",
  "in_progress",
  "done",
  "verified",
  "paid",
] as const;

function parseStatus(v: string | undefined): TaskStatus | "open" | "all" {
  return v !== undefined && (STATUS_VALUES as readonly string[]).includes(v)
    ? (v as TaskStatus | "open" | "all")
    : "open";
}

function parsePriority(v: string | undefined): Priority | undefined {
  return v === "p1" || v === "p2" || v === "p3" ? v : undefined;
}

function parseSort(v: string | undefined): NonNullable<TaskFilters["sort"]> {
  return v === "due" || v === "created" || v === "value" ? v : "score";
}

export default async function TasksPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const user = await requireUser();
  if (user.role !== "admin") redirect("/dashboard");

  const sp = await searchParams;

  const filters: TaskFilters = {
    status: parseStatus(first(sp.status)),
    sort: parseSort(first(sp.sort)),
  };
  const priority = parsePriority(first(sp.priority));
  if (priority) filters.priority = priority;
  const category = first(sp.category);
  if (category) filters.category = category;
  const tag = first(sp.tag);
  if (tag) filters.tag = tag;
  const q = first(sp.q)?.trim();
  if (q) filters.search = q;
  if (first(sp.needs) === "1") filters.needsAssignment = true;

  const [tasks, categories, tags] = await Promise.all([
    getMasterTasks(user, filters),
    getCategories(user),
    getAllTags(),
  ]);

  const firstName = user.name?.trim().split(/\s+/)[0] ?? "there";

  return (
    <main className="w-full">
      <header className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-gray-900">
            Tasks
          </h1>
          <p className="mt-0.5 text-sm text-gray-500">
            Welcome to Stax, {firstName}.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link
            href="/team"
            className="shrink-0 rounded-full border border-brand-200 bg-brand-50 px-3 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-100"
          >
            Invite
          </Link>
          <span className="hidden whitespace-nowrap text-sm text-gray-500 sm:inline">
            {tasks.length} {tasks.length === 1 ? "task" : "tasks"}
          </span>
        </div>
      </header>

      <div className="space-y-4">
        <div>
          <QuickAddBar />
          <Link
            href="/tasks/import"
            className="mt-1 inline-block text-sm text-brand-600 hover:text-brand-700"
          >
            Import list
          </Link>
        </div>
        <FilterBar categories={categories} tags={tags} />

        {tasks.length === 0 ? (
          <div className="rounded-2xl border border-gray-200 bg-white p-8 text-center shadow-sm">
            <p className="text-sm font-medium text-gray-600">
              Nothing here — add your first task above
            </p>
            <p className="mt-2 text-xs text-gray-500">
              Try:{" "}
              <span className="font-mono">
                Clean gutters @yard !p1 $40 #fall-prep due:sat
              </span>
            </p>
          </div>
        ) : (
          <TaskList tasks={tasks} />
        )}
      </div>
    </main>
  );
}
