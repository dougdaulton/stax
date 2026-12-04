/**
 * Server-safe media display grid. Photos show their thumbnail and link to
 * the full-size original; videos render inline players spanning the row.
 * (Plain <img> on purpose — media is served by an auth-gated dynamic route,
 * so next/image optimization does not apply.)
 */

export type MediaGalleryItem = {
  id: string;
  url: string;
  thumbnailUrl: string | null;
  kind: "photo" | "video";
  caption?: string | null;
};

export function MediaGallery({
  items,
  emptyLabel,
}: {
  items: MediaGalleryItem[];
  emptyLabel?: string;
}) {
  if (items.length === 0) {
    if (!emptyLabel) return null;
    return (
      <p className="rounded-2xl border border-dashed border-gray-200 px-4 py-6 text-center text-sm text-gray-500">
        {emptyLabel}
      </p>
    );
  }

  return (
    <ul className="grid grid-cols-3 gap-2 sm:grid-cols-4">
      {items.map((item) => (
        <li
          key={item.id}
          className={item.kind === "video" ? "col-span-3 sm:col-span-4" : undefined}
        >
          {item.kind === "photo" ? (
            <a
              href={item.url}
              target="_blank"
              rel="noreferrer"
              className="block overflow-hidden rounded-lg border border-gray-200"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={item.thumbnailUrl ?? item.url}
                alt={item.caption ?? "Task photo"}
                loading="lazy"
                className="aspect-square w-full object-cover"
              />
            </a>
          ) : (
            <video
              controls
              preload="metadata"
              src={item.url}
              className="max-h-64 w-full rounded-lg border border-gray-200 bg-black"
            />
          )}
          {item.caption ? (
            <p className="mt-1 truncate text-xs text-gray-500">{item.caption}</p>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
