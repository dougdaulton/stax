"use client";

/**
 * App badge: keeps the OS icon badge (installed PWA) and in-app nav dots
 * in sync with /api/v1/badge. Refreshes on mount, tab focus, visibility
 * change, and every 60s while visible.
 */
import { useCallback, useEffect, useState } from "react";

export type BadgeCounts = { count: number; newJobs: number; unread: number };

type NavigatorWithBadge = Navigator & {
  setAppBadge?: (count?: number) => Promise<void>;
  clearAppBadge?: () => Promise<void>;
};

function applyOsBadge(count: number) {
  const nav = navigator as NavigatorWithBadge;
  try {
    if (count > 0) void nav.setAppBadge?.(count);
    else void nav.clearAppBadge?.();
  } catch {
    // Badging unsupported (or not installed) — nav dots still work.
  }
}

export function useBadgeCounts(): BadgeCounts {
  const [counts, setCounts] = useState<BadgeCounts>({
    count: 0,
    newJobs: 0,
    unread: 0,
  });

  const refresh = useCallback(async () => {
    try {
      const res = await fetch("/api/v1/badge", { cache: "no-store" });
      if (!res.ok) return;
      const data = (await res.json()) as BadgeCounts;
      setCounts(data);
      applyOsBadge(data.count);
    } catch {
      // offline — keep last known counts
    }
  }, []);

  useEffect(() => {
    void refresh();
    const onVisible = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    window.addEventListener("focus", onVisible);
    document.addEventListener("visibilitychange", onVisible);
    const interval = setInterval(() => {
      if (document.visibilityState === "visible") void refresh();
    }, 60_000);
    return () => {
      window.removeEventListener("focus", onVisible);
      document.removeEventListener("visibilitychange", onVisible);
      clearInterval(interval);
    };
  }, [refresh]);

  return counts;
}

export function CountDot({ n }: { n: number }) {
  if (n <= 0) return null;
  return (
    <span className="ml-auto inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-red-500 px-1.5 text-[11px] font-bold leading-none text-white">
      {n > 99 ? "99+" : n}
    </span>
  );
}
