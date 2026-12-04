/**
 * Family-circle data helpers (server-only). The Family circle is the
 * built-in team flagged `isFamily` — owner + spouse + kids. Chores are
 * kind="chore" tasks on the family team's list, visible only to the
 * circle. The backend's chore service owns the rules (who may see what,
 * ordering, allowance sums); these are thin reads over /api/v1/chores.
 */
import { serverApi } from "@/lib/api/server";
import type { TaskDTO } from "@/lib/task-types";

/** A chore row for the /chores page: TaskDTO + who completed it. */
export type ChoreDTO = TaskDTO & {
  completedByUserId: string | null;
  completedByName: string | null;
};

export type AllowanceTally = {
  userId: string;
  name: string | null;
  totalCents: number;
  last30Cents: number;
};

type FamilyInfo = {
  teamId: string;
  listId: string;
  members: { id: string; name: string | null }[];
  ownerIds: string[];
  isMember: boolean;
};

/** The Family team, its list, members and owners (created lazily). */
async function getFamily(): Promise<FamilyInfo> {
  return serverApi<FamilyInfo>("/api/v1/chores/family");
}

/** All admin user ids (the parents' account role). */
export async function getOwnerIds(): Promise<string[]> {
  return (await getFamily()).ownerIds;
}

/**
 * Find the built-in Family team, creating it (and its team list) lazily.
 */
export async function ensureFamilyTeam(): Promise<{
  teamId: string;
  listId: string;
}> {
  const { teamId, listId } = await getFamily();
  return { teamId, listId };
}

/** True if the user is an admin or a member of the family team. */
export async function isFamilyMember(
  userId: string,
  role?: string
): Promise<boolean> {
  if (role === "admin") return true;
  const res = await serverApi<{ member: boolean }>(
    `/api/v1/chores/family/membership/${encodeURIComponent(userId)}`
  );
  return res.member;
}

/** Family team members plus the admin(s), deduplicated. */
export async function getFamilyMembers(): Promise<
  { id: string; name: string | null }[]
> {
  return (await getFamily()).members;
}

/**
 * Chores on the family list: all open ones, plus done ones completed in
 * the last 7 days. Open first (by due date, nulls last), then recent done
 * by completedAt desc.
 */
export async function getChores(): Promise<ChoreDTO[]> {
  return serverApi<ChoreDTO[]>("/api/v1/chores");
}

/** Allowance earned per family member: all time and the last 30 days. */
export async function getAllowanceTallies(): Promise<AllowanceTally[]> {
  return serverApi<AllowanceTally[]>("/api/v1/chores/allowance");
}
