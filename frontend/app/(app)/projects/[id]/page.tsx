import { notFound } from "next/navigation";

import { requireUser } from "@/lib/authz";
import { getProjectBoard } from "@/lib/projects";
import { getAssignees } from "@/lib/teams";

import { MemberProjectBoard } from "./member-board";
import { ProjectDetail } from "./project-detail";

export default async function ProjectDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  await requireUser();
  const { id } = await params;

  // One call: the backend decides between the owner's view and a member's.
  const board = await getProjectBoard(id);
  if (!board) notFound();

  if (board.isOwner) {
    const assignees = await getAssignees();
    return (
      <ProjectDetail
        project={board.project}
        tasks={board.tasks}
        members={board.members}
        assignees={assignees}
        candidates={board.candidates.map((c) => ({ id: c.id, title: c.title }))}
        dependencies={board.dependencies}
      />
    );
  }

  // Member view: read-only board with check-off on their own tasks.
  return (
    <MemberProjectBoard
      project={board.project}
      tasks={board.tasks}
      myCopies={board.myCopies}
      dependencies={board.dependencies}
    />
  );
}
