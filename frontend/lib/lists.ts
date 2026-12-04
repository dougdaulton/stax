/**
 * List helpers — idempotent "find or create" for the two list kinds every
 * account needs, done by the backend (POST /api/v1/lists/...). Both return the
 * list id.
 */
import { serverApi } from "@/lib/api/server";

/**
 * The signed-in admin's master list, created ("Master List") if missing. The
 * argument is kept for callers; the backend uses the session's person.
 */
// eslint-disable-next-line @typescript-eslint/no-unused-vars -- kept for callers
export async function ensureMasterList(_ownerUserId: string): Promise<string> {
  const { id } = await serverApi<{ id: string }>("/api/v1/lists/master", {
    method: "POST",
  });
  return id;
}

/**
 * A person's personal list, created (default name "My Jobs") if missing. The
 * name is only used at creation time. Admins may ensure anyone's; everyone
 * else only their own.
 */
export async function ensurePersonalList(
  userId: string,
  name?: string
): Promise<string> {
  const { id } = await serverApi<{ id: string }>("/api/v1/lists/personal", {
    method: "POST",
    body: { userId, name: name ?? null },
  });
  return id;
}
