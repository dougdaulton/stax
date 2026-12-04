"use server";

/**
 * Settings actions. Admin-only (the backend checks). The Anthropic key is
 * stored encrypted by the backend; the env var, if set, always takes
 * precedence and can't be changed from here.
 */
import { revalidatePath } from "next/cache";

import { toResult } from "@/lib/action-result";
import { clearAnthropicKey, saveAnthropicKey } from "@/lib/ai-config";
import type { ActionResult } from "@/lib/task-types";

function revalidateAi(): void {
  revalidatePath("/settings");
  revalidatePath("/assistant");
}

export async function setAnthropicKeyAction(
  rawKey: string,
  model?: string
): Promise<ActionResult> {
  const res = await toResult(async () => {
    await saveAnthropicKey(rawKey, model ?? null);
    return undefined;
  });
  if (res.ok) revalidateAi();
  return res;
}

export async function clearAnthropicKeyAction(): Promise<ActionResult> {
  const res = await toResult(async () => {
    await clearAnthropicKey();
    return undefined;
  });
  if (res.ok) revalidateAi();
  return res;
}
