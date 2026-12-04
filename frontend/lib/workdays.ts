/**
 * Work days (server-only), from the Python backend. A "work day" is a project
 * with type="workday": it carries a date + time window, stacks tasks, and
 * invites several people who can accept, decline, or counter-propose another
 * date. The backend enforces who may see and change what.
 */
import { serverApi } from "@/lib/api/server";
import type { Priority } from "@/lib/task-types";
import type { DayWeather } from "@/lib/weather";

export type WorkDayStatus = "proposed" | "accepted" | "declined" | "completed";
export type WorkDayInviteStatus = "invited" | "accepted" | "declined" | "countered";

export type WorkDayTask = {
  id: string;
  title: string;
  valueCents: number | null;
  priority: Priority;
};

export type WorkDayInviteDTO = {
  userId: string;
  name: string | null;
  status: WorkDayInviteStatus;
  counterDate: string | null;
  counterNote: string | null;
};

export type WorkDayDTO = {
  id: string;
  date: string; // YYYY-MM-DD
  startTime: string | null; // HH:MM:SS
  endTime: string | null;
  message: string | null;
  status: WorkDayStatus;
  tasks: WorkDayTask[];
  invites: WorkDayInviteDTO[];
  /** Accepted invites (in getMyWorkDayInvites: accepted invites besides mine). */
  acceptedCount: number;
  weather: DayWeather | null;
};

/** Owner view: work days not done yet, or done within the last 7 days. */
export function getWorkDays(): Promise<WorkDayDTO[]> {
  return serverApi<WorkDayDTO[]>("/api/v1/workdays");
}

/**
 * Invitee view: upcoming work days the signed-in person is invited to. The
 * invites array holds only their own invite; acceptedCount counts the others.
 */
// eslint-disable-next-line @typescript-eslint/no-unused-vars -- kept for callers
export function getMyWorkDayInvites(_userId: string): Promise<WorkDayDTO[]> {
  return serverApi<WorkDayDTO[]>("/api/v1/workdays/invites");
}

/** Backlog tasks the owner can stack into a work day, by priority then age. */
// eslint-disable-next-line @typescript-eslint/no-unused-vars -- kept for callers
export function getPlannableTasks(_ownerId: string): Promise<WorkDayTask[]> {
  return serverApi<WorkDayTask[]>("/api/v1/workdays/plannable");
}
