/**
 * Data for /patterns — an on-demand consistency report for recurring tasks and
 * chores, from the backend (GET /api/v1/patterns, admins only). Grouped by
 * series; the last (up to) 10 occurrences per series, oldest to newest, plus
 * "on time X of the last N". Recency framing only: no lifetime "late N times"
 * count, which only grows and never shows whether things are improving.
 */
import { serverApi } from "@/lib/api/server";

export type PatternOccurrence = {
  id: string;
  dueDate: string;
  wasLate: boolean;
};

export type PatternSeries = {
  seriesId: string;
  title: string;
  assigneeName: string | null;
  /** Oldest → newest, up to the last 10 occurrences. */
  occurrences: PatternOccurrence[];
  onTimeCount: number;
  total: number;
};

/** All recurring series with enough history to be worth showing, sorted by title. */
export async function getPatternsData(): Promise<PatternSeries[]> {
  return serverApi<PatternSeries[]>("/api/v1/patterns");
}
