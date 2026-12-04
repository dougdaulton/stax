/**
 * Shared types for the AI task assistant (Claude chat). The contract between
 * lib/ai.ts (model call), the server actions, and the chat UI.
 *
 * A ProposedTask is a DRAFT — nothing is written to the database until the
 * owner commits it. It mirrors the importer's row shape (lib/quickadd /
 * tasks/import) plus an optional resolved assignee, so committing can both
 * create the master task and (when assigned) make the linked worker copy.
 */
import type { RecurrenceRule } from "./recurrence";
import type { Priority, TaskKind } from "./task-types";

export type ProposedTask = {
  title: string;
  notes: string | null;
  category: string | null;
  priority: Priority;
  valueCents: number | null;
  dueDate: string | null; // YYYY-MM-DD
  recurrence: RecurrenceRule | null;
  kind: TaskKind;
  tags: string[];
  /** Resolved assignee (one of user/team, never both). Null = unassigned. */
  assigneeUserId: string | null;
  assigneeTeamId: string | null;
  /** Display label for the resolved assignee, for the review UI. */
  assigneeName: string | null;
};

export type AIMessageRole = "user" | "assistant";

export type AIMessageDTO = {
  id: string;
  role: AIMessageRole;
  content: string;
  proposal: ProposedTask[] | null;
  committedAt: string | null; // ISO; set once the proposal was committed
  createdAt: string; // ISO
};

export type AIConversationDTO = {
  id: string;
  title: string;
  createdAt: string; // ISO
  updatedAt: string; // ISO
};

/** Lightweight assignee context handed to the model so it can resolve names. */
export type AssigneeContext = {
  users: { id: string; name: string | null }[];
  teams: { id: string; name: string }[];
};
