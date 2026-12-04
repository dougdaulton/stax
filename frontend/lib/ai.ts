/**
 * Types for the AI task assistant's model turn.
 *
 * The model call itself (prompts, the `propose_task_list` tool, normalising
 * its input into ProposedTask drafts) now lives in the Python backend
 * (`domain/assistant.py`, `adapters/standalone/anthropic_client.py`) and runs
 * inside `POST /api/v1/assistant/conversations/{id}/messages`, so the
 * Anthropic key never reaches this app. These types stay for any screen that
 * talks about a turn.
 */
import type { ProposedTask } from "./ai-types";

export type ChatTurn = { role: "user" | "assistant"; content: string };
export type AssistantMode = "admin" | "captain";

export type AssistantTurn = {
  text: string;
  proposal: ProposedTask[] | null;
};
