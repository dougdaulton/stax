/**
 * The roadmap (server-only): feature ideas the household votes up or down.
 * Anyone signed in can vote and propose; only an admin moves an item along.
 */
import { serverApi } from "@/lib/api/server";

export type RoadmapStatus = "proposed" | "planned" | "building" | "shipped" | "declined";

export type RoadmapItemDTO = {
  id: string;
  title: string;
  description: string | null;
  status: RoadmapStatus;
  up: number;
  down: number;
  score: number;
  /** The viewer's own vote: 1, -1, or 0 for none. */
  myVote: number;
  createdAt: string; // ISO
};

/** Building first, then planned, proposed, shipped, declined; by score within each. */
export function getRoadmap(): Promise<RoadmapItemDTO[]> {
  return serverApi<RoadmapItemDTO[]>("/api/v1/roadmap");
}
