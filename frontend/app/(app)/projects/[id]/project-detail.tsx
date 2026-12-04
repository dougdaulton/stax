"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { Badge } from "@/components/badge-ui";
import type { DepEdge } from "@/lib/dependencies";
import type { ProjectDTO, ProjectMemberDTO } from "@/lib/projects";
import type { AssigneeOptions } from "@/lib/teams";
import type { TaskDTO, TaskStatus } from "@/lib/task-types";

import { TaskCardBody } from "../../tasks/task-card";
import {
  addProjectMemberAction,
  addTaskToProjectAction,
  removeProjectMemberAction,
  removeTaskFromProjectAction,
  renameProjectAction,
  setProjectStatusAction,
} from "../actions";
import { TaskDeps } from "./task-deps";

type Candidate = { id: string; title: string };

const STATUSES: ProjectDTO["status"][] = ["active", "done", "archived"];
const DONE_STATUSES: TaskStatus[] = ["done", "verified", "paid"];

export function ProjectDetail({
  project,
  tasks,
  candidates,
  members,
  assignees,
  dependencies,
}: {
  project: ProjectDTO;
  tasks: TaskDTO[];
  candidates: Candidate[];
  members: ProjectMemberDTO[];
  assignees: AssigneeOptions;
  dependencies: DepEdge[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [editingName, setEditingName] = useState(false);
  const [name, setName] = useState(project.name);
  const [adding, setAdding] = useState(false);
  const [pickId, setPickId] = useState("");
  const [memberPick, setMemberPick] = useState("");
  const [error, setError] = useState<string | null>(null);

  const memberUserIds = new Set(
    members.filter((m) => m.kind === "user").map((m) => m.refId)
  );
  const memberTeamIds = new Set(
    members.filter((m) => m.kind === "team").map((m) => m.refId)
  );
  const addablePeople = assignees.users.filter((u) => !memberUserIds.has(u.id));
  const addableTeams = assignees.teams.filter((t) => !memberTeamIds.has(t.id));
  const isWorkday = project.type === "workday";

  function addMember() {
    if (memberPick === "") return;
    const sep = memberPick.indexOf(":");
    const kind = memberPick.slice(0, sep);
    const refId = memberPick.slice(sep + 1);
    run(() =>
      addProjectMemberAction(
        project.id,
        kind === "team" ? { teamId: refId } : { userId: refId }
      )
    );
    setMemberPick("");
  }

  function run(fn: () => Promise<{ ok: boolean; error?: string }>) {
    setError(null);
    startTransition(async () => {
      const res = await fn();
      if (!res.ok) setError(res.error ?? "Something went wrong");
      else router.refresh();
    });
  }

  function saveName() {
    const trimmed = name.trim();
    if (trimmed === "" || trimmed === project.name) {
      setEditingName(false);
      setName(project.name);
      return;
    }
    run(() => renameProjectAction(project.id, trimmed));
    setEditingName(false);
  }

  // ----- Dependencies: per-task "waits for" + Ready/Blocked split -----
  const titleById = new Map(tasks.map((t) => [t.id, t.title]));
  const statusById = new Map(tasks.map((t) => [t.id, t.status]));
  const depsByTask = new Map<string, string[]>();
  for (const e of dependencies) {
    const list = depsByTask.get(e.taskId) ?? [];
    list.push(e.dependsOnTaskId);
    depsByTask.set(e.taskId, list);
  }
  function depsFor(taskId: string) {
    return (depsByTask.get(taskId) ?? []).map((id) => ({
      id,
      title: titleById.get(id) ?? "Unknown",
      done: DONE_STATUSES.includes(statusById.get(id) ?? "backlog"),
    }));
  }
  function unmetCount(taskId: string) {
    return depsFor(taskId).filter((d) => !d.done).length;
  }
  function candidatesFor(taskId: string) {
    const existing = new Set(depsByTask.get(taskId) ?? []);
    return tasks
      .filter((t) => t.id !== taskId && !existing.has(t.id))
      .map((t) => ({ id: t.id, title: t.title }));
  }
  const readyTasks = tasks.filter((t) => unmetCount(t.id) === 0);
  const blockedTasks = tasks.filter((t) => unmetCount(t.id) > 0);

  function renderTaskRow(task: TaskDTO) {
    const blocked = unmetCount(task.id);
    return (
      <li
        key={task.id}
        className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm"
      >
        <div className="flex items-start gap-2.5">
          <Link
            href={`/tasks/${task.id}`}
            className="flex min-w-0 flex-1 items-start gap-2.5"
          >
            <TaskCardBody task={task} />
          </Link>
          <div className="flex shrink-0 flex-col items-end gap-1">
            {blocked > 0 ? <Badge tone="amber">Blocked by {blocked}</Badge> : null}
            <button
              type="button"
              onClick={() =>
                run(() => removeTaskFromProjectAction(project.id, task.id))
              }
              disabled={pending}
              className="rounded-lg px-2 py-1 text-xs font-medium text-gray-500 hover:bg-gray-100 hover:text-red-600 disabled:opacity-50"
              title="Remove from project"
            >
              Remove
            </button>
          </div>
        </div>
        <TaskDeps
          projectId={project.id}
          taskId={task.id}
          dependsOn={depsFor(task.id)}
          candidates={candidatesFor(task.id)}
        />
      </li>
    );
  }

  return (
    <main className="w-full">
      <Link
        href="/projects"
        className="mb-3 inline-block text-sm text-brand-600 hover:text-brand-700"
      >
        ← Projects
      </Link>

      <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="text-xl leading-none">
              {project.type === "workday" ? "📅" : "📁"}
            </span>
            {!isWorkday && editingName ? (
              <input
                autoFocus
                value={name}
                onChange={(e) => setName(e.target.value)}
                onBlur={saveName}
                onKeyDown={(e) => {
                  if (e.key === "Enter") saveName();
                  if (e.key === "Escape") {
                    setEditingName(false);
                    setName(project.name);
                  }
                }}
                className="min-w-0 flex-1 rounded-lg border border-gray-300 px-2 py-1 text-lg font-bold focus:border-brand-500 focus:outline-none"
                disabled={pending}
              />
            ) : (
              <h1
                className={
                  isWorkday
                    ? "truncate text-xl font-bold tracking-tight text-gray-900"
                    : "cursor-pointer truncate text-xl font-bold tracking-tight text-gray-900 hover:text-brand-700"
                }
                onClick={isWorkday ? undefined : () => setEditingName(true)}
                title={isWorkday ? undefined : "Click to rename"}
              >
                {project.name}
              </h1>
            )}
          </div>
          <p className="mt-0.5 text-sm text-gray-500">
            {project.type === "workday" ? "Work Day" : "Project"} ·{" "}
            {tasks.length} {tasks.length === 1 ? "task" : "tasks"}
          </p>
        </div>

        {isWorkday ? (
          <Link
            href="/workdays"
            className="shrink-0 rounded-lg border border-brand-200 bg-brand-50 px-3 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-100"
          >
            Manage on Work Days →
          </Link>
        ) : (
          <select
            value={project.status}
            onChange={(e) =>
              run(() =>
                setProjectStatusAction(
                  project.id,
                  e.target.value as ProjectDTO["status"]
                )
              )
            }
            className="rounded-lg border border-gray-300 px-2 py-1.5 text-sm capitalize focus:border-brand-500 focus:outline-none"
            disabled={pending}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        )}
      </header>

      {error ? (
        <p className="mb-3 text-sm text-red-600">{error}</p>
      ) : null}

      {isWorkday ? (
        <div className="mb-6 rounded-xl border border-brand-200 bg-brand-50 p-3 text-sm text-brand-800">
          This is a Work Day — crew invites, scheduling, and accept/decline
          responses are managed on the{" "}
          <Link href="/workdays" className="font-semibold underline">
            Work Days
          </Link>{" "}
          page. Below you can adjust which jobs are stacked into it.
        </div>
      ) : (
      <section className="mb-6 space-y-2">
        <h2 className="text-sm font-semibold text-gray-700">People</h2>
        <p className="text-xs text-gray-500">
          Anyone added here can see this project and act on tasks assigned to
          them.
        </p>
        {members.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {members.map((m) => (
              <span
                key={m.id}
                className="inline-flex items-center gap-1.5 rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-700"
              >
                {m.kind === "team" ? "👥 " : ""}
                {m.name ?? "Unknown"}
                <button
                  type="button"
                  onClick={() =>
                    run(() => removeProjectMemberAction(project.id, m.id))
                  }
                  disabled={pending}
                  className="text-gray-500 hover:text-red-600 disabled:opacity-50"
                  title="Remove"
                  aria-label={`Remove ${m.name ?? "member"}`}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        ) : (
          <p className="text-xs text-gray-500">No one added yet.</p>
        )}
        {addablePeople.length > 0 || addableTeams.length > 0 ? (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <select
              value={memberPick}
              onChange={(e) => setMemberPick(e.target.value)}
              className="min-w-0 flex-1 rounded-lg border border-gray-300 px-2 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
              disabled={pending}
            >
              <option value="">Add a person or team…</option>
              {addablePeople.length > 0 ? (
                <optgroup label="People">
                  {addablePeople.map((u) => (
                    <option key={u.id} value={`user:${u.id}`}>
                      {u.name ?? u.email ?? "Unnamed"}
                    </option>
                  ))}
                </optgroup>
              ) : null}
              {addableTeams.length > 0 ? (
                <optgroup label="Teams">
                  {addableTeams.map((t) => (
                    <option key={t.id} value={`team:${t.id}`}>
                      {t.name} ({t.memberCount})
                    </option>
                  ))}
                </optgroup>
              ) : null}
            </select>
            <button
              type="button"
              onClick={addMember}
              disabled={pending || memberPick === ""}
              className="rounded-lg bg-brand-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              Add
            </button>
          </div>
        ) : null}
      </section>
      )}

      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-gray-700">Tasks</h2>
          {candidates.length > 0 ? (
            <button
              type="button"
              onClick={() => setAdding((v) => !v)}
              className="text-sm font-medium text-brand-600 hover:text-brand-700"
            >
              {adding ? "Cancel" : "+ Add task"}
            </button>
          ) : null}
        </div>

        {adding ? (
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-gray-200 bg-gray-50 p-3">
            <select
              value={pickId}
              onChange={(e) => setPickId(e.target.value)}
              className="min-w-0 flex-1 rounded-lg border border-gray-300 px-2 py-2 text-sm focus:border-brand-500 focus:outline-none"
              disabled={pending}
            >
              <option value="">Choose a task…</option>
              {candidates.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={pending || pickId === ""}
              onClick={() => {
                run(() => addTaskToProjectAction(project.id, pickId));
                setPickId("");
                setAdding(false);
              }}
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              Add
            </button>
          </div>
        ) : null}

        {tasks.length === 0 ? (
          <div className="rounded-2xl border border-gray-200 bg-white p-8 text-center shadow-sm">
            <p className="text-sm font-medium text-gray-600">
              No tasks in this project yet
            </p>
            {candidates.length === 0 ? (
              <p className="mt-2 text-xs text-gray-500">
                Create tasks on the{" "}
                <Link href="/tasks" className="text-brand-600">
                  Tasks
                </Link>{" "}
                page first.
              </p>
            ) : null}
          </div>
        ) : blockedTasks.length === 0 ? (
          <ul className="space-y-2">{readyTasks.map(renderTaskRow)}</ul>
        ) : (
          <div className="space-y-4">
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                Ready now ({readyTasks.length})
              </h3>
              {readyTasks.length === 0 ? (
                <p className="text-xs text-gray-500">
                  Nothing ready — everything&apos;s waiting on something.
                </p>
              ) : (
                <ul className="space-y-2">{readyTasks.map(renderTaskRow)}</ul>
              )}
            </div>
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                Blocked ({blockedTasks.length})
              </h3>
              <ul className="space-y-2">{blockedTasks.map(renderTaskRow)}</ul>
            </div>
          </div>
        )}
      </section>
    </main>
  );
}
