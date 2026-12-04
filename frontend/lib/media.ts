/**
 * Task media: shared types and limits, plus server-only reads.
 *
 * Files live with the backend (under its UPLOADS_DIR, same layout as before)
 * and are served only through the auth-gated /api/v1/media routes. Uploads go
 * straight from the browser to POST /api/v1/media (see media-uploader.tsx).
 */
import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";

// ---------- Validation constants (the backend enforces the same) ----------

/** Allowed image MIME types → canonical file extension. */
export const IMAGE_MIME_TO_EXT: Record<string, string> = {
  "image/jpeg": "jpg",
  "image/png": "png",
  "image/webp": "webp",
  "image/heic": "heic",
};

/** Allowed video MIME types → canonical file extension. */
export const VIDEO_MIME_TO_EXT: Record<string, string> = {
  "video/mp4": "mp4",
  "video/quicktime": "mov",
  "video/webm": "webm",
};

export const MAX_IMAGE_BYTES = 15 * 1024 * 1024; // 15MB
export const MAX_VIDEO_BYTES = 100 * 1024 * 1024; // 100MB

/** Extension → MIME, as the backend serves files. */
export const EXT_TO_MIME: Record<string, string> = {
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  webp: "image/webp",
  heic: "image/heic",
  mp4: "video/mp4",
  mov: "video/quicktime",
  webm: "video/webm",
};

export type MediaKind = "photo" | "video";
export type MediaRole = "instruction" | "proof";

export type SavedMedia = {
  id: string;
  url: string;
  thumbnailUrl: string | null;
  kind: MediaKind;
};

export type MediaDTO = {
  id: string;
  taskId: string;
  uploaderId: string;
  kind: MediaKind;
  role: MediaRole;
  url: string;
  thumbnailUrl: string | null;
  caption: string | null;
  sizeBytes: number | null;
  createdAt: string; // ISO
};

/** A media call that failed; `status` is the HTTP status the backend sent. */
export class MediaError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "MediaError";
    this.status = status;
  }
}

function taskMediaPath(taskId: string): string {
  return `/api/v1/media?taskId=${encodeURIComponent(taskId)}`;
}

// ---------- Server-only reads / writes ----------

/**
 * May the signed-in user access (view media / comment on) this task?
 * Admins, the assignee, the creator, and members of the team whose list it
 * is on. ``user`` must be the signed-in person (the backend reads the session).
 */
export async function canAccessTask(
  _user: { id: string; role: string },
  taskId: string
): Promise<boolean> {
  try {
    await serverApi(taskMediaPath(taskId));
    return true;
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return false;
    throw err;
  }
}

/**
 * All media rows for a task, oldest first. Returns [] when the caller is
 * not allowed to access the task.
 */
export async function getMediaForTask(
  _user: { id: string; role: string },
  taskId: string
): Promise<MediaDTO[]> {
  try {
    return await serverApi<MediaDTO[]>(taskMediaPath(taskId));
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return [];
    throw err;
  }
}

/**
 * Delete a media row + its files. Allowed for the uploader or any admin.
 * Throws MediaError(404) when missing, MediaError(403) when forbidden.
 */
export async function deleteMedia(
  _user: { id: string; role: string },
  mediaId: string
): Promise<void> {
  try {
    await serverApi(`/api/v1/media/${encodeURIComponent(mediaId)}`, { method: "DELETE" });
  } catch (err) {
    if (err instanceof ApiError) throw new MediaError(err.status, err.message);
    throw err;
  }
}
