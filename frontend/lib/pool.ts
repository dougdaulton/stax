/**
 * THE POOL — server-only reads for the open job board (v2 block 3).
 *
 * Pool tasks are kind="pool" master-list tasks the owner has flagged as
 * up-for-grabs. Any worker or family member can browse /pool and request a
 * batch via a pool claim. Tasks referenced by a PENDING claim are "held" —
 * hidden from the board until the owner approves or declines. The backend's
 * pool service owns these rules.
 */
import { serverApi } from "@/lib/api/server";
import type { TaskDTO } from "@/lib/task-types";

export type ClaimStatus = "pending" | "approved" | "declined" | "cancelled";

export type ClaimDTO = {
  id: string;
  claimerUserId: string;
  claimerName: string | null;
  message: string | null;
  status: ClaimStatus;
  responseMessage: string | null;
  createdAt: string; // ISO
  tasks: { id: string; title: string; valueCents: number | null }[];
  totalCents: number;
};

/** Task ids referenced by any PENDING claim — on hold, off the board. */
export async function getHeldTaskIds(): Promise<Set<string>> {
  return new Set(await serverApi<string[]>("/api/v1/pool/held"));
}

/**
 * Claimable pool tasks: kind "pool", backlog, unassigned, not deleted,
 * and not held by a pending claim. Sorted due date asc (nulls last),
 * then value desc.
 */
export async function getPoolTasks(): Promise<TaskDTO[]> {
  return serverApi<TaskDTO[]>("/api/v1/pool/tasks");
}

/** The signed-in user's claims, newest first. */
export async function getMyClaims(_userId: string): Promise<ClaimDTO[]> {
  void _userId; // the backend reads the session
  return serverApi<ClaimDTO[]>("/api/v1/pool/claims/mine");
}

/** All PENDING claims, oldest first (owner review queue). */
export async function getPendingClaims(): Promise<ClaimDTO[]> {
  return serverApi<ClaimDTO[]>("/api/v1/pool/claims/pending");
}
