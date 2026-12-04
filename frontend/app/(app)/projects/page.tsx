import Link from "next/link";

import { requireUser } from "@/lib/authz";
import {
  listProjects,
  listProjectsForMember,
  type ProjectDTO,
} from "@/lib/projects";

import { Badge, type BadgeTone } from "@/components/badge-ui";

import { NewProjectForm } from "./new-project-form";

const STATUS_TONE: Record<ProjectDTO["status"], BadgeTone> = {
  active: "brand",
  done: "green",
  archived: "muted",
};

function ProjectCard({ project }: { project: ProjectDTO }) {
  return (
    <Link
      href={`/projects/${project.id}`}
      className="flex items-center gap-3 rounded-2xl border border-gray-200 bg-white p-4 shadow-sm transition-colors hover:border-brand-500/50"
    >
      <span className="text-xl leading-none">
        {project.type === "workday" ? "📅" : "📁"}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2">
          <h3 className="truncate text-sm font-semibold text-gray-900">
            {project.name}
          </h3>
          <Badge tone={STATUS_TONE[project.status]} className="shrink-0 capitalize">
            {project.status}
          </Badge>
        </div>
        <p className="mt-1 text-xs text-gray-500">
          {project.type === "workday" ? "Work Day" : "Project"} ·{" "}
          {project.taskCount} {project.taskCount === 1 ? "task" : "tasks"}
        </p>
      </div>
    </Link>
  );
}

export default async function ProjectsPage() {
  const user = await requireUser();
  const isAdmin = user.role === "admin";

  const projects = isAdmin
    ? await listProjects(user.id)
    : await listProjectsForMember(user.id);
  const active = projects.filter((p) => p.status === "active");
  const done = projects.filter((p) => p.status === "done");
  const archived = projects.filter((p) => p.status === "archived");

  return (
    <main className="w-full">
      <header className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-gray-900">
            Projects
          </h1>
          <p className="mt-0.5 text-sm text-gray-500">
            {isAdmin
              ? "Group tasks into projects and work days."
              : "Projects you're part of."}
          </p>
        </div>
        <Link
          href="/checklist"
          className="shrink-0 rounded-full border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50"
        >
          🖨 Checklist
        </Link>
      </header>

      <div className="space-y-6">
        {isAdmin ? <NewProjectForm /> : null}

        {projects.length === 0 ? (
          <div className="rounded-2xl border border-gray-200 bg-white p-8 text-center shadow-sm">
            <p className="text-sm font-medium text-gray-600">
              {isAdmin
                ? "No projects yet — create one above"
                : "You're not part of any projects yet"}
            </p>
          </div>
        ) : (
          <div className="space-y-6">
            {active.length > 0 ? (
              <section className="space-y-2">
                {active.map((p) => (
                  <ProjectCard key={p.id} project={p} />
                ))}
              </section>
            ) : null}

            {done.length > 0 ? (
              <section className="space-y-2">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                  Done
                </h2>
                {done.map((p) => (
                  <ProjectCard key={p.id} project={p} />
                ))}
              </section>
            ) : null}

            {archived.length > 0 ? (
              <section className="space-y-2">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
                  Archived
                </h2>
                {archived.map((p) => (
                  <ProjectCard key={p.id} project={p} />
                ))}
              </section>
            ) : null}
          </div>
        )}
      </div>
    </main>
  );
}
