/**
 * Server-only reads for the AI assistant. The backend scopes every read to the
 * signed-in person (`/api/v1/assistant/...`), so the owner id the old queries
 * took is no longer needed; the parameters stay so callers didn't change.
 */
import { ApiError } from "@/lib/api/client";
import { serverApi } from "@/lib/api/server";
import type { AIConversationDTO, AIMessageDTO } from "@/lib/ai-types";

const enc = encodeURIComponent;

/** Active (non-archived) conversations, newest-updated first. */
export function listConversations(_ownerUserId: string): Promise<AIConversationDTO[]> {
  return serverApi<AIConversationDTO[]>("/api/v1/assistant/conversations");
}

/** Archived conversations, most-recently-archived first. */
export function listArchivedConversations(
  _ownerUserId: string
): Promise<AIConversationDTO[]> {
  return serverApi<AIConversationDTO[]>("/api/v1/assistant/conversations/archived");
}

/**
 * Messages for a conversation (oldest first), or null if the conversation
 * isn't the signed-in person's.
 */
export async function getMessages(
  _ownerUserId: string,
  conversationId: string
): Promise<AIMessageDTO[] | null> {
  try {
    return await serverApi<AIMessageDTO[]>(
      `/api/v1/assistant/conversations/${enc(conversationId)}/messages`
    );
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

/** True if the conversation exists and belongs to the signed-in person. */
export async function conversationOwnedBy(
  ownerUserId: string,
  conversationId: string
): Promise<boolean> {
  return (await getMessages(ownerUserId, conversationId)) !== null;
}
