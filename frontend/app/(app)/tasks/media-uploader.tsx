"use client";

/**
 * Reusable photo/video uploader. Posts each selected file sequentially to
 * the backend's /api/v1/media, shows per-file progress + errors, and refreshes
 * the route after every successful upload.
 */
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { readLocaleCookie } from "@/lib/i18n/locale-cookie";

export type UploadedMedia = {
  id: string;
  url: string;
  thumbnailUrl: string | null;
  kind: "photo" | "video";
};

// Mirror the backend's limits (lib/media.ts) for a fast client-side check.
const MAX_IMAGE_BYTES = 15 * 1024 * 1024;
const MAX_VIDEO_BYTES = 100 * 1024 * 1024;

type Progress = { index: number; total: number; name: string };

export function MediaUploader({
  taskId,
  role,
  onUploaded,
}: {
  taskId: string;
  role: "instruction" | "proof";
  /** Called after each successful upload with the new media record. */
  onUploaded?: (media: UploadedMedia) => void;
}) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [errors, setErrors] = useState<string[]>([]);

  async function uploadOne(file: File): Promise<UploadedMedia> {
    const isVideo = file.type.startsWith("video/");
    const limit = isVideo ? MAX_VIDEO_BYTES : MAX_IMAGE_BYTES;
    if (file.size > limit) {
      throw new Error(isVideo ? "too large (max 100MB)" : "too large (max 15MB)");
    }

    const form = new FormData();
    form.append("file", file);
    form.append("taskId", taskId);
    form.append("role", role);

    // Ask for the screen's language, as lib/api/client.ts does.
    const locale = readLocaleCookie();
    const res = await fetch("/api/v1/media", {
      method: "POST",
      body: form,
      credentials: "include",
      headers: locale ? { "Accept-Language": locale } : undefined,
    });
    if (!res.ok) {
      let message = `upload failed (${res.status})`;
      try {
        // The backend's error envelope: { error: slug, message: text }.
        const data = (await res.json()) as { error?: string; message?: string };
        if (data.message || data.error) message = data.message ?? data.error ?? message;
      } catch {
        // non-JSON error body; keep the status message
      }
      throw new Error(message);
    }
    return (await res.json()) as UploadedMedia;
  }

  async function handleFiles(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);
    setErrors([]);

    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      setProgress({ index: i + 1, total: files.length, name: file.name });
      try {
        const media = await uploadOne(file);
        onUploaded?.(media);
        router.refresh();
      } catch (err) {
        const message = err instanceof Error ? err.message : "upload failed";
        setErrors((prev) => [...prev, `${file.name}: ${message}`]);
      }
    }

    setProgress(null);
    if (inputRef.current) inputRef.current.value = "";
  }

  const busy = progress != null;

  return (
    <div>
      <input
        ref={inputRef}
        type="file"
        accept="image/*,video/*"
        capture="environment"
        multiple
        className="hidden"
        onChange={(e) => void handleFiles(e.target.files)}
      />

      <button
        type="button"
        disabled={busy}
        onClick={() => inputRef.current?.click()}
        className="flex w-full items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-gray-300 bg-white px-4 py-4 text-sm font-medium text-gray-600 shadow-sm hover:border-brand-400 hover:text-brand-600 disabled:opacity-60"
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          className="h-5 w-5"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M6.8 7.5h.9l1-1.7c.2-.3.5-.5.9-.5h4.8c.4 0 .7.2.9.5l1 1.7h.9A2.3 2.3 0 0 1 19.5 9.8v6.4a2.3 2.3 0 0 1-2.3 2.3H6.8a2.3 2.3 0 0 1-2.3-2.3V9.8a2.3 2.3 0 0 1 2.3-2.3Z"
          />
          <circle cx="12" cy="12.8" r="3" />
        </svg>
        {progress
          ? `Uploading ${progress.index} of ${progress.total}…`
          : "Add photo / video"}
      </button>

      {progress ? (
        <p className="mt-2 animate-pulse truncate text-xs text-gray-500">
          {progress.name}
        </p>
      ) : null}

      {errors.length ? (
        <ul
          role="alert"
          className="mt-2 space-y-1 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {errors.map((e, i) => (
            <li key={i} className="break-words">
              {e}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
