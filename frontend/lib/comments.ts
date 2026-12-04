/**
 * Server-only comment reads + read markers. The backend decides who may see a
 * task's thread (admins, the assignee, the creator, members of the team whose
 * list it is on).
 */
import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";
import type { MediaKind } from "@/lib/media";

export type CommentMediaDTO = {
  id: string;
  url: string;
  thumbnailUrl: string | null;
  kind: MediaKind;
};

export type CommentDTO = {
  id: string;
  taskId: string;
  authorId: string;
  authorName: string;
  body: string;
  media: CommentMediaDTO[];
  readAt: string | null; // ISO
  createdAt: string; // ISO
  mine: boolean;
};

/**
 * All comments for a task, oldest first, with attached media resolved.
 * Returns [] when the caller may not access the task. ``user`` must be the
 * signed-in person (the backend reads the session).
 */
export async function getComments(
  _user: { id: string; role: string },
  taskId: string
): Promise<CommentDTO[]> {
  try {
    return await serverApi<CommentDTO[]>(
      `/api/v1/comments?taskId=${encodeURIComponent(taskId)}`
    );
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return [];
    throw err;
  }
}

/**
 * Mark the OTHER party's unread comments on this task as read.
 * No-op when the caller may not access the task.
 */
export async function markCommentsRead(
  _user: { id: string; role: string },
  taskId: string
): Promise<void> {
  await serverApi("/api/v1/comments/read", { method: "POST", body: { taskId } });
}
