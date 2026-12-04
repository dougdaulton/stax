"use server";

/**
 * AI task assistant — server actions.
 *
 * Thin wrappers over the backend (`/api/v1/assistant/...`), which holds the
 * rules: admins and captains only, a configured Anthropic key, each person
 * sees only their own chats. The chat is propose-then-commit: sendMessage runs
 * one Claude turn and may attach a draft task batch to the assistant message;
 * commitProposal turns an approved batch into real tasks (admins: the master
 * list plus linked-copy assignment; captains: their teammates, their teams or
 * themselves, re-checked at commit). Nothing is written until the user commits.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { serverApi } from "@/lib/api/server";
import type { AIConversationDTO, AIMessageDTO, ProposedTask } from "@/lib/ai-types";
import type { ActionResult } from "@/lib/task-types";

const enc = encodeURIComponent;
const MISSING_ID: ActionResult<never> = { ok: false, error: "Missing id" };

function chatPath(conversationId: string, suffix = ""): string {
  return `/api/v1/assistant/conversations/${enc(conversationId)}${suffix}`;
}

// ---------- Conversations ----------

export async function createConversation(): Promise<
  ActionResult<{ conversation: AIConversationDTO }>
> {
  const res = await toResult(async () => ({
    conversation: await serverApi<AIConversationDTO>("/api/v1/assistant/conversations", {
      method: "POST",
    }),
  }));
  if (res.ok) revalidatePath("/assistant");
  return res;
}

export async function renameConversation(
  conversationId: string,
  title: string
): Promise<ActionResult> {
  if (!conversationId) return MISSING_ID;
  const res = await toResult(() =>
    serverApi(chatPath(conversationId), { method: "PATCH", body: { title } })
  );
  if (!res.ok) return res;
  revalidatePath("/assistant");
  return { ok: true };
}

export async function deleteConversation(conversationId: string): Promise<ActionResult> {
  if (!conversationId) return MISSING_ID;
  const res = await toResult(() => serverApi(chatPath(conversationId), { method: "DELETE" }));
  if (!res.ok) return res;
  revalidatePath("/assistant");
  return { ok: true };
}

export async function archiveConversation(conversationId: string): Promise<ActionResult> {
  if (!conversationId) return MISSING_ID;
  const res = await toResult(() =>
    serverApi(chatPath(conversationId, "/archive"), { method: "POST" })
  );
  if (!res.ok) return res;
  revalidatePath("/assistant");
  return { ok: true };
}

export async function unarchiveConversation(
  conversationId: string
): Promise<ActionResult<{ conversation: AIConversationDTO }>> {
  if (!conversationId) return MISSING_ID;
  return toResult(async () => ({
    conversation: await serverApi<AIConversationDTO>(chatPath(conversationId, "/unarchive"), {
      method: "POST",
    }),
  }));
}

export async function getArchivedConversations(): Promise<
  ActionResult<{ conversations: AIConversationDTO[] }>
> {
  return toResult(async () => ({
    conversations: await serverApi<AIConversationDTO[]>(
      "/api/v1/assistant/conversations/archived"
    ),
  }));
}

export async function getConversationMessages(
  conversationId: string
): Promise<ActionResult<{ messages: AIMessageDTO[] }>> {
  if (!conversationId) return MISSING_ID;
  return toResult(async () => ({
    messages: await serverApi<AIMessageDTO[]>(chatPath(conversationId, "/messages")),
  }));
}

// ---------- Chat ----------

export async function sendMessage(
  conversationId: string,
  text: string
): Promise<ActionResult<{ userMessage: AIMessageDTO; assistantMessage: AIMessageDTO }>> {
  if (!conversationId) return MISSING_ID;
  const res = await toResult(() =>
    serverApi<{ userMessage: AIMessageDTO; assistantMessage: AIMessageDTO }>(
      chatPath(conversationId, "/messages"),
      { method: "POST", body: { text } }
    )
  );
  if (res.ok) revalidatePath("/assistant");
  return res;
}

// ---------- Commit a proposal ----------

export async function commitProposal(
  messageId: string,
  tasksOverride?: ProposedTask[]
): Promise<ActionResult<{ created: number; assigned: number }>> {
  if (!messageId) return MISSING_ID;
  const res = await toResult(() =>
    serverApi<{ created: number; assigned: number }>(
      `/api/v1/assistant/messages/${enc(messageId)}/commit`,
      // Omitted tasks means "commit the stored proposal".
      { method: "POST", body: tasksOverride ? { tasks: tasksOverride } : {} }
    )
  );
  if (res.ok) {
    revalidatePath("/tasks");
    revalidatePath("/chores");
    revalidatePath("/jobs");
    revalidatePath("/assistant");
  }
  return res;
}
