/**
 * Job detail (Phase 3) — the worker's phone-first view of one assignment:
 * what to do (notes + instruction media), the action bar, proof uploads,
 * and the comment thread with the assigner.
 */
import Link from "next/link";
import { notFound } from "next/navigation";

import { MediaGallery } from "@/app/(app)/tasks/media-gallery";
import { MediaUploader } from "@/app/(app)/tasks/media-uploader";
import { CommentThread } from "@/app/(app)/tasks/comment-thread";
import {
  formatDueDate,
  isOverdue,
  PriorityDot,
  StatusBadge,
} from "@/app/(app)/tasks/task-card";
import { requireUser } from "@/lib/authz";
import { getComments } from "@/lib/comments";
import { getMediaForTask } from "@/lib/media";
import { formatCents } from "@/lib/task-types";
import { getMyJobById } from "@/lib/worker-queries";

import { JobActionsBar } from "../job-actions-bar";

export default async function JobDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const user = await requireUser();

  const { id } = await params;
  const task = await getMyJobById(user.id, id);
  if (!task) notFound();

  const [media, comments] = await Promise.all([
    getMediaForTask(user, task.id),
    getComments(user, task.id),
  ]);
  const instructionMedia = media.filter((m) => m.role === "instruction");
  const proofMedia = media.filter((m) => m.role === "proof");

  const overdue = isOverdue(task);
  const canUploadProof =
    task.status === "assigned" ||
    task.status === "in_progress" ||
    task.status === "done";

  return (
    <main className="w-full">
      <Link
        href="/jobs"
        className="mb-4 inline-block text-sm font-medium text-brand-600 hover:text-brand-700"
      >
        &larr; Back to my jobs
      </Link>

      <div className="space-y-4">
        {/* Header card */}
        <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <div className="flex items-start gap-2.5">
            <PriorityDot priority={task.priority} />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <h1 className="text-lg font-bold tracking-tight text-gray-900">
                  {task.title}
                </h1>
                {task.valueCents != null ? (
                  <span className="shrink-0 text-xl font-bold text-green-700">
                    {formatCents(task.valueCents)}
                  </span>
                ) : null}
              </div>

              <div className="mt-2 flex flex-wrap items-center gap-x-1.5 gap-y-1">
                <StatusBadge status={task.status} />
                {task.photoRequired ? (
                  <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700">
                    📷 Photo required
                  </span>
                ) : null}
              </div>

              {task.dueDate ? (
                <p className="mt-2 text-sm text-gray-600">
                  Due{" "}
                  <span
                    className={
                      overdue ? "font-semibold text-red-600" : undefined
                    }
                  >
                    {formatDueDate(task.dueDate)}
                    {overdue ? " (overdue)" : ""}
                  </span>
                </p>
              ) : null}

              {task.notes ? (
                <p className="mt-3 whitespace-pre-wrap text-sm text-gray-700">
                  {task.notes}
                </p>
              ) : null}
            </div>
          </div>
        </div>

        {/* Instruction media */}
        {instructionMedia.length > 0 ? (
          <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-semibold text-gray-900">
              What to do
            </h2>
            <MediaGallery items={instructionMedia} />
          </section>
        ) : null}

        {/* Actions */}
        <JobActionsBar
          taskId={task.id}
          status={task.status}
          photoRequired={task.photoRequired}
        />

        {/* Proof */}
        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
          <h2 className="mb-3 text-sm font-semibold text-gray-900">
            Proof of work
            {task.photoRequired ? (
              <span className="ml-2 text-xs font-medium text-amber-700">
                required before you can finish
              </span>
            ) : null}
          </h2>
          <MediaGallery
            items={proofMedia}
            emptyLabel="No proof photos yet."
          />
          {canUploadProof ? (
            <div className="mt-3">
              <MediaUploader taskId={task.id} role="proof" />
            </div>
          ) : null}
        </section>

        {/* Comments */}
        <CommentThread
          taskId={task.id}
          comments={comments}
          canPost
          isOwner={user.role === "admin"}
        />
      </div>
    </main>
  );
}
