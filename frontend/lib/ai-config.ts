/**
 * The Anthropic key and model (server-only). The backend holds the key: from
 * the environment, or saved encrypted from the Settings page (the environment
 * always wins). The key itself never comes back to the screens, only where it
 * comes from and the model.
 */
import { serverApi } from "@/lib/api/server";

export type AiKeySource = "env" | "app" | "none";

export type AiKeyStatus = {
  source: AiKeySource;
  model: string;
  canStoreInApp: boolean;
};

/** Whether the assistant is usable at all (a key resolves from env or app). */
export async function isAiConfigured(): Promise<boolean> {
  const res = await serverApi<{ configured: boolean }>("/api/v1/settings/ai/configured");
  return res.configured;
}

/** Status for the Settings UI (admins) — never the key itself. */
export function getAiKeyStatus(): Promise<AiKeyStatus> {
  return serverApi<AiKeyStatus>("/api/v1/settings/ai");
}

/** The model the assistant uses (env, then the saved one, then the default). Admins. */
export async function getAnthropicModel(): Promise<string> {
  return (await getAiKeyStatus()).model;
}

/** Save an in-app key (stored encrypted by the backend) and optional model. */
export async function saveAnthropicKey(rawKey: string, model?: string | null): Promise<void> {
  await serverApi("/api/v1/settings/ai", {
    method: "PUT",
    body: { key: rawKey, model: model ?? null },
  });
}

/** Remove the in-app key (the env key, if any, still applies). */
export async function clearAnthropicKey(): Promise<void> {
  await serverApi("/api/v1/settings/ai", { method: "DELETE" });
}
