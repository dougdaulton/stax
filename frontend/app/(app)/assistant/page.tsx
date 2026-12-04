import Link from "next/link";
import { redirect } from "next/navigation";

import { requireUser, userCanUseAssistant } from "@/lib/authz";
import { isAiConfigured } from "@/lib/ai-config";
import { getMessages, listConversations } from "@/lib/ai-queries";
import { getAssignees, getCaptainPlacements } from "@/lib/teams";

import { AssistantChat } from "./assistant-chat";

export default async function AssistantPage() {
  const user = await requireUser();
  const isAdmin = user.role === "admin";
  const configured = await isAiConfigured();

  // Admin sees a setup hint when no key is configured; everyone else who can't
  // use the assistant is bounced to the dashboard.
  if (isAdmin && !configured) {
    return (
      <main className="w-full">
        <header className="mb-4">
          <h1 className="text-xl font-bold tracking-tight text-gray-900">
            Assistant
          </h1>
        </header>
        <div className="rounded-2xl border border-gray-200 bg-white p-8 text-center shadow-sm">
          <p className="text-sm font-medium text-gray-900">
            The AI assistant isn&apos;t set up yet.
          </p>
          <p className="mx-auto mt-2 max-w-md text-sm text-gray-500">
            Add your Anthropic API key in{" "}
            <Link href="/settings" className="text-brand-600 hover:text-brand-700">
              Settings
            </Link>{" "}
            to turn it on — no redeploy needed. Until then you can still paste
            lists on the{" "}
            <Link href="/tasks/import" className="text-brand-600 hover:text-brand-700">
              import page
            </Link>
            .
          </p>
        </div>
      </main>
    );
  }

  const canUse = configured && userCanUseAssistant(user);
  if (!canUse) redirect("/dashboard");

  const mode = isAdmin ? "admin" : "captain";
  const [conversations, placements] = await Promise.all([
    listConversations(user.id),
    isAdmin ? getAssignees() : getCaptainPlacements(user.id),
  ]);

  const activeId = conversations[0]?.id ?? null;
  const initialMessages = activeId
    ? (await getMessages(user.id, activeId)) ?? []
    : [];

  return (
    <main className="w-full">
      <header className="mb-4">
        <h1 className="text-xl font-bold tracking-tight text-gray-900">
          Assistant
        </h1>
        <p className="mt-1 text-sm text-gray-500">
          {isAdmin
            ? "Paste a list or talk it through — Claude drafts structured tasks. You review and commit; nothing is added until you do."
            : "Paste a list or talk it through — Claude drafts tasks for your teammates, your teams, or yourself. You review and commit; nothing is added until you do."}
        </p>
      </header>

      <AssistantChat
        initialConversations={conversations}
        initialActiveId={activeId}
        initialMessages={initialMessages}
        assignees={placements}
        mode={mode}
      />
    </main>
  );
}
