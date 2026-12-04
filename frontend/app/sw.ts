import { defaultCache } from "@serwist/next/worker";
import type { PrecacheEntry, SerwistGlobalConfig } from "serwist";
import { Serwist } from "serwist";

/**
 * Minimal service-worker typings.
 *
 * The project tsconfig uses the "dom" lib (this file is compiled as part of
 * the app), and adding "webworker" globally conflicts with "dom". So the few
 * worker-only interfaces this file needs are declared locally, and `self` is
 * shadowed with a service-worker-shaped type that carries Serwist's
 * `__SW_MANIFEST` global (via SerwistGlobalConfig augmentation).
 */
interface ExtendableEventLike extends Event {
  waitUntil(promise: Promise<unknown>): void;
}

interface PushEventLike extends ExtendableEventLike {
  readonly data: { json(): unknown; text(): string } | null;
}

interface NotificationLike {
  readonly data?: { url?: string };
  close(): void;
}

interface NotificationEventLike extends ExtendableEventLike {
  readonly notification: NotificationLike;
}

interface WindowClientLike {
  readonly url: string;
  focus(): Promise<WindowClientLike>;
  navigate(url: string): Promise<WindowClientLike | null>;
}

interface ClientsLike {
  matchAll(options?: {
    type?: "window";
    includeUncontrolled?: boolean;
  }): Promise<WindowClientLike[]>;
  openWindow(url: string): Promise<WindowClientLike | null>;
}

interface ServiceWorkerGlobalScopeLike extends SerwistGlobalConfig {
  __SW_MANIFEST: (PrecacheEntry | string)[] | undefined;
  readonly registration: ServiceWorkerRegistration;
  readonly clients: ClientsLike;
  readonly location: Location;
  readonly navigator: {
    setAppBadge?: (count?: number) => Promise<void>;
    clearAppBadge?: () => Promise<void>;
  };
  addEventListener(
    type: "push",
    listener: (event: PushEventLike) => void
  ): void;
  addEventListener(
    type: "notificationclick",
    listener: (event: NotificationEventLike) => void
  ): void;
}

declare const self: ServiceWorkerGlobalScopeLike;

const serwist = new Serwist({
  precacheEntries: self.__SW_MANIFEST,
  skipWaiting: true,
  clientsClaim: true,
  navigationPreload: true,
  runtimeCaching: defaultCache,
});

serwist.addEventListeners();

// ---------- Web Push ----------

type PushPayload = {
  title?: string;
  body?: string;
  url?: string;
  tag?: string;
  badge?: number;
};

self.addEventListener("push", (event) => {
  let payload: PushPayload = {};
  try {
    payload = (event.data?.json() ?? {}) as PushPayload;
  } catch {
    payload = { body: event.data?.text() };
  }

  const title = payload.title ?? "Stax";

  // Update the app icon badge (installed PWA) when a count is included.
  if (typeof payload.badge === "number") {
    try {
      if (payload.badge > 0) void self.navigator.setAppBadge?.(payload.badge);
      else void self.navigator.clearAppBadge?.();
    } catch {
      // Badging unsupported — notification still shows.
    }
  }

  event.waitUntil(
    self.registration.showNotification(title, {
      body: payload.body ?? "",
      tag: payload.tag,
      icon: "/icons/icon-192.png",
      badge: "/icons/icon-192.png",
      data: { url: payload.url },
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data?.url || "/dashboard";
  const target = new URL(url, self.location.origin).href;

  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then(async (clients) => {
        for (const client of clients) {
          if (client.url === target) return client.focus();
        }
        const client = clients[0];
        if (client) {
          const focused = await client.focus();
          return focused.navigate(target);
        }
        return self.clients.openWindow(target);
      })
  );
});
