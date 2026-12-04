"use client";

/**
 * Chat-style comment thread for a task. Marks the other party's comments
 * read on mount, and lets the caller post text + media attachments.
 */
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import { formatDistanceToNow } from "date-fns";

import { addComment, markRead } from "@/app/(app)/tasks/comment-actions";
import type { CommentDTO } from "@/lib/comments";

import { MediaGallery } from "./media-gallery";
import { MediaUploader, type UploadedMedia } from "./media-uploader";

export function CommentThread({
  taskId,
  comments,
  canPost,
  isOwner = false,
}: {
  taskId: string;
  comments: CommentDTO[];
  canPost: boolean;
  /** Owners attach "instruction" media; everyone else attaches "proof". */
  isOwner?: boolean;
}) {
  const router = useRouter();
  const [body, setBody] = useState("");
  const [attachments, setAttachments] = useState<UploadedMedia[]>([]);
  const [showAttach, setShowAttach] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  const hasUnread = comments.some((c) => !c.mine && !c.readAt);
  useEffect(() => {
    if (hasUnread) void markRead(taskId);
  }, [taskId, hasUnread]);

  function send() {
    const text = body.trim();
    if (!text || pending) return;
    setError(null);
    startTransition(async () => {
      const res = await addComment(
        taskId,
        text,
        attachments.map((a) => a.id)
      );
      if (res.ok) {
        setBody("");
        setAttachments([]);
        setShowAttach(false);
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="text-sm font-semibold text-gray-900">Comments</h2>

      {comments.length === 0 ? (
        <p className="mt-3 text-sm text-gray-500">No comments yet.</p>
      ) : (
        <ul className="mt-3 space-y-3">
          {comments.map((c) => (
            <li
              key={c.id}
              className={c.mine ? "flex justify-end" : "flex justify-start"}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 ${
                  c.mine ? "bg-brand-50" : "bg-gray-100"
                }`}
              >
                <div className="flex items-baseline gap-2 text-xs text-gray-500">
                  <span className="font-medium text-gray-700">
                    {c.mine ? "You" : c.authorName}
                  </span>
                  <time dateTime={c.createdAt}>
                    {formatDistanceToNow(new Date(c.createdAt), {
                      addSuffix: true,
                    })}
                  </time>
                </div>
                <p className="mt-1 whitespace-pre-wrap break-words text-sm text-gray-900">
                  {c.body}
                </p>
                {c.media.length ? (
                  <div className="mt-2">
                    <MediaGallery items={c.media} />
                  </div>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}

      {canPost ? (
        <div className="mt-4 border-t border-gray-100 pt-4">
          <textarea
            value={body}
            onChange={(e) => setBody(e.target.value)}
            rows={3}
            maxLength={2000}
            placeholder="Write a comment…"
            className="w-full resize-y rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-900 placeholder:text-gray-500 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
          />

          {attachments.length ? (
            <ul className="mt-2 flex flex-wrap gap-2">
              {attachments.map((a) => (
                <li
                  key={a.id}
                  className="relative h-16 w-16 overflow-hidden rounded-lg border border-gray-200 bg-gray-50"
                >
                  {a.kind === "photo" && a.thumbnailUrl ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={a.thumbnailUrl}
                      alt="Attachment"
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <span className="flex h-full w-full items-center justify-center text-[10px] font-medium uppercase text-gray-500">
                      {a.kind}
                    </span>
                  )}
                  <button
                    type="button"
                    aria-label="Remove attachment"
                    onClick={() =>
                      setAttachments((prev) =>
                        prev.filter((x) => x.id !== a.id)
                      )
                    }
                    className="absolute right-0.5 top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-gray-900/70 text-xs leading-none text-white"
                  >
                    &times;
                  </button>
                </li>
              ))}
            </ul>
          ) : null}

          {showAttach ? (
            <div className="mt-2">
              <MediaUploader
                taskId={taskId}
                role={isOwner ? "instruction" : "proof"}
                onUploaded={(media) =>
                  setAttachments((prev) =>
                    prev.some((x) => x.id === media.id)
                      ? prev
                      : [...prev, media]
                  )
                }
              />
            </div>
          ) : null}

          <div className="mt-2 flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowAttach((v) => !v)}
              className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 shadow-sm hover:bg-gray-50"
            >
              {showAttach ? "Hide attach" : "Attach"}
            </button>
            <button
              type="button"
              disabled={pending || body.trim().length === 0}
              onClick={send}
              className="flex-1 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
            >
              {pending ? "Sending…" : "Send"}
            </button>
          </div>

          {error ? (
            <p
              role="alert"
              className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
            >
              {error}
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
