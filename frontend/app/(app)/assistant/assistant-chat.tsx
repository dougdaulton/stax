"use client";

import { useEffect, useRef, useState, useTransition } from "react";

import { formatCents, type TaskKind } from "@/lib/task-types";
import type {
  AIConversationDTO,
  AIMessageDTO,
  ProposedTask,
} from "@/lib/ai-types";
import type { AssigneeOptions } from "@/lib/teams";

import {
  archiveConversation,
  commitProposal,
  createConversation,
  deleteConversation,
  getArchivedConversations,
  getConversationMessages,
  renameConversation,
  sendMessage,
  unarchiveConversation,
} from "./actions";

const KINDS: TaskKind[] = ["work", "chore", "opportunity", "project", "pool"];

const PLACEHOLDER =
  "Paste a list or just talk it through, e.g.\n\n" +
  "clean the gutters this weekend, pays $40\n" +
  "mow the lawn — give it to Jake\n" +
  "take out trash every week";

type Mode = "admin" | "captain";

type Props = {
  initialConversations: AIConversationDTO[];
  initialActiveId: string | null;
  initialMessages: AIMessageDTO[];
  assignees: AssigneeOptions;
  mode: Mode;
};

export function AssistantChat({
  initialConversations,
  initialActiveId,
  initialMessages,
  assignees,
  mode,
}: Props) {
  const [conversations, setConversations] = useState(initialConversations);
  const [activeId, setActiveId] = useState<string | null>(initialActiveId);
  const [messages, setMessages] = useState<AIMessageDTO[]>(initialMessages);
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sending, startSending] = useTransition();
  const [switching, startSwitching] = useTransition();
  const [archivedOpen, setArchivedOpen] = useState(false);
  const [archived, setArchived] = useState<AIConversationDTO[]>([]);

  const scrollRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages, sending]);

  // ----- Voice input (browser Web Speech API; Chrome/Edge/Safari) -----
  const [listening, setListening] = useState(false);
  const [sttSupported, setSttSupported] = useState(false);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const recognitionRef = useRef<any>(null);
  const sttBaseRef = useRef("");

  useEffect(() => {
    const w = window as unknown as {
      SpeechRecognition?: unknown;
      webkitSpeechRecognition?: unknown;
    };
    setSttSupported(Boolean(w.SpeechRecognition || w.webkitSpeechRecognition));
    return () => {
      try {
        recognitionRef.current?.stop();
      } catch {
        /* ignore */
      }
    };
  }, []);

  function toggleMic() {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const w = window as unknown as {
      SpeechRecognition?: new () => any; // eslint-disable-line @typescript-eslint/no-explicit-any
      webkitSpeechRecognition?: new () => any; // eslint-disable-line @typescript-eslint/no-explicit-any
    };
    const SR = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SR) {
      setError("Voice input isn't supported in this browser.");
      return;
    }
    setError(null);
    const rec = new SR();
    rec.lang = "en-US";
    rec.continuous = true;
    rec.interimResults = true;
    sttBaseRef.current = input.trim() ? input.trim() + " " : "";
    let finalText = "";
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    rec.onresult = (e: any) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const chunk = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalText += chunk;
        else interim += chunk;
      }
      setInput((sttBaseRef.current + finalText + interim).replace(/\s+/g, " ").trimStart());
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    try {
      rec.start();
    } catch {
      setListening(false);
    }
  }

  function onNewChat() {
    setError(null);
    startSwitching(async () => {
      const res = await createConversation();
      if (!res.ok) {
        setError(res.error);
        return;
      }
      const c = res.data!.conversation;
      setConversations((prev) => [c, ...prev]);
      setActiveId(c.id);
      setMessages([]);
    });
  }

  function onSwitch(id: string) {
    if (id === activeId) return;
    setError(null);
    startSwitching(async () => {
      const res = await getConversationMessages(id);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      setActiveId(id);
      setMessages(res.data!.messages);
    });
  }

  function selectAfterRemoving(removedId: string) {
    const remaining = conversations.filter((c) => c.id !== removedId);
    setConversations(remaining);
    const next = remaining[0]?.id ?? null;
    setActiveId(next);
    return next;
  }

  function onArchive() {
    if (!activeId) return;
    setError(null);
    const id = activeId;
    startSwitching(async () => {
      const res = await archiveConversation(id);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      const next = selectAfterRemoving(id);
      if (next) {
        const msgs = await getConversationMessages(next);
        setMessages(msgs.ok ? msgs.data!.messages : []);
      } else {
        setMessages([]);
      }
    });
  }

  function onRename() {
    if (!activeId) return;
    const current = conversations.find((c) => c.id === activeId);
    const next = window.prompt("Rename chat", current?.title ?? "")?.trim();
    if (!next) return;
    const id = activeId;
    setError(null);
    startSwitching(async () => {
      const res = await renameConversation(id, next);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      setConversations((prev) =>
        prev.map((c) => (c.id === id ? { ...c, title: next } : c))
      );
    });
  }

  function openArchived() {
    setError(null);
    startSwitching(async () => {
      const res = await getArchivedConversations();
      if (!res.ok) {
        setError(res.error);
        return;
      }
      setArchived(res.data!.conversations);
      setArchivedOpen(true);
    });
  }

  function onRestore(id: string) {
    setError(null);
    startSwitching(async () => {
      const res = await unarchiveConversation(id);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      setArchived((prev) => prev.filter((c) => c.id !== id));
      setConversations((prev) => [res.data!.conversation, ...prev]);
    });
  }

  function onDeleteArchived(id: string) {
    if (!window.confirm("Delete this chat permanently?")) return;
    setError(null);
    startSwitching(async () => {
      const res = await deleteConversation(id);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      setArchived((prev) => prev.filter((c) => c.id !== id));
    });
  }

  function onSend() {
    const text = input.trim();
    if (!text || sending) return;
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
    }
    setError(null);

    startSending(async () => {
      // Ensure there's a conversation to send into.
      let convoId = activeId;
      if (!convoId) {
        const created = await createConversation();
        if (!created.ok) {
          setError(created.error);
          return;
        }
        const c = created.data!.conversation;
        convoId = c.id;
        setConversations((prev) => [c, ...prev]);
        setActiveId(c.id);
        setMessages([]);
      }

      const res = await sendMessage(convoId, text);
      if (!res.ok) {
        setError(res.error);
        return;
      }
      setInput("");
      setMessages((prev) => [
        ...prev,
        res.data!.userMessage,
        res.data!.assistantMessage,
      ]);
      // Reflect the auto-title on the first turn.
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convoId && c.title === "New chat"
            ? { ...c, title: text.replace(/\s+/g, " ").trim().slice(0, 60) }
            : c
        )
      );
    });
  }

  function markCommitted(messageId: string) {
    setMessages((prev) =>
      prev.map((m) =>
        m.id === messageId ? { ...m, committedAt: new Date().toISOString() } : m
      )
    );
  }

  return (
    <div className="space-y-3">
      {/* ----- Conversation bar ----- */}
      <div className="flex flex-wrap items-center gap-2">
        <select
          value={activeId ?? ""}
          onChange={(e) => onSwitch(e.target.value)}
          disabled={switching || conversations.length === 0}
          aria-label="Choose a chat"
          className="min-w-0 flex-1 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100 disabled:opacity-60"
        >
          {conversations.length === 0 && <option value="">No chats yet</option>}
          {conversations.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={onNewChat}
          disabled={switching}
          className="shrink-0 rounded-lg bg-brand-600 px-3 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          New
        </button>
        {activeId && (
          <>
            <button
              type="button"
              onClick={onRename}
              disabled={switching}
              className="shrink-0 rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-600 hover:bg-gray-50 disabled:opacity-60"
            >
              Rename
            </button>
            <button
              type="button"
              onClick={onArchive}
              disabled={switching}
              className="shrink-0 rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-600 hover:bg-gray-50 disabled:opacity-60"
            >
              Archive
            </button>
          </>
        )}
        <button
          type="button"
          onClick={openArchived}
          disabled={switching}
          className="shrink-0 rounded-lg border border-gray-300 px-3 py-2 text-sm text-gray-500 hover:bg-gray-50 disabled:opacity-60"
        >
          Archived
        </button>
      </div>

      {/* ----- Archived panel ----- */}
      {archivedOpen && (
        <div className="rounded-2xl border border-gray-200 bg-white p-3 shadow-sm">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-gray-900">Archived chats</h3>
            <button
              type="button"
              onClick={() => setArchivedOpen(false)}
              className="text-sm text-brand-600 hover:text-brand-700"
            >
              Close
            </button>
          </div>
          {archived.length === 0 ? (
            <p className="py-2 text-sm text-gray-500">No archived chats.</p>
          ) : (
            <ul className="divide-y divide-gray-100">
              {archived.map((c) => (
                <li key={c.id} className="flex items-center gap-2 py-2">
                  <span className="min-w-0 flex-1 truncate text-sm text-gray-700">
                    {c.title}
                  </span>
                  <button
                    type="button"
                    onClick={() => onRestore(c.id)}
                    disabled={switching}
                    className="shrink-0 rounded-lg border border-gray-300 px-2.5 py-1 text-xs font-medium text-gray-600 hover:bg-gray-50 disabled:opacity-60"
                  >
                    Restore
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteArchived(c.id)}
                    disabled={switching}
                    className="shrink-0 rounded-lg px-2 py-1 text-xs font-medium text-gray-500 hover:text-red-600 disabled:opacity-60"
                  >
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* ----- Messages ----- */}
      <div
        ref={scrollRef}
        className="max-h-[58vh] min-h-[16rem] space-y-3 overflow-y-auto rounded-2xl border border-gray-200 bg-white p-3 shadow-sm"
      >
        {messages.length === 0 && !sending && (
          <p className="px-2 py-10 text-center text-sm text-gray-500">
            Start by pasting a list of tasks or describing what needs doing.
          </p>
        )}

        {messages.map((m) =>
          m.role === "user" ? (
            <div key={m.id} className="flex justify-end">
              <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-brand-600 px-3 py-2 text-sm text-white">
                {m.content}
              </div>
            </div>
          ) : (
            <div key={m.id} className="flex flex-col items-start gap-2">
              <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-bl-sm bg-gray-100 px-3 py-2 text-sm text-gray-800">
                {m.content}
              </div>
              {m.proposal && m.proposal.length > 0 && (
                <ProposalCard
                  messageId={m.id}
                  proposal={m.proposal}
                  committed={m.committedAt != null}
                  assignees={assignees}
                  mode={mode}
                  onCommitted={() => markCommitted(m.id)}
                />
              )}
            </div>
          )
        )}

        {sending && (
          <div className="flex justify-start">
            <div className="rounded-2xl rounded-bl-sm bg-gray-100 px-3 py-2 text-sm text-gray-500">
              Claude is thinking…
            </div>
          </div>
        )}
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      )}

      {/* ----- Composer ----- */}
      <div className="rounded-2xl border border-gray-200 bg-white p-3 shadow-sm">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
              e.preventDefault();
              onSend();
            }
          }}
          rows={3}
          placeholder={PLACEHOLDER}
          aria-label="Message the assistant"
          className="w-full resize-y rounded-lg border border-gray-300 bg-white px-3 py-2.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
        />
        <div className="mt-2 flex items-center justify-between gap-2">
          <p className="text-xs text-gray-500">
            {listening ? "Listening… speak your list" : "⌘/Ctrl + Enter to send"}
          </p>
          <div className="flex items-center gap-2">
            {sttSupported && (
              <button
                type="button"
                onClick={toggleMic}
                aria-pressed={listening}
                aria-label={listening ? "Stop voice input" : "Start voice input"}
                title={listening ? "Stop" : "Speak your list"}
                className={
                  listening
                    ? "inline-flex items-center gap-1.5 rounded-lg bg-red-500 px-3 py-2 text-sm font-medium text-white shadow-sm hover:bg-red-600"
                    : "inline-flex items-center gap-1.5 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-600 hover:bg-gray-50"
                }
              >
                <span aria-hidden>{listening ? "■" : "🎤"}</span>
                <span className="hidden sm:inline">{listening ? "Stop" : "Speak"}</span>
              </button>
            )}
            <button
              type="button"
              onClick={onSend}
              disabled={sending || input.trim() === ""}
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
            >
              {sending ? "Sending…" : "Send"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------- Proposal review + commit ----------

type DraftTask = ProposedTask & { key: number };

function assigneeValue(t: ProposedTask): string {
  if (t.assigneeUserId) return `u:${t.assigneeUserId}`;
  if (t.assigneeTeamId) return `t:${t.assigneeTeamId}`;
  return "";
}

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
      {children}
    </span>
  );
}

function ProposalCard({
  messageId,
  proposal,
  committed,
  assignees,
  mode,
  onCommitted,
}: {
  messageId: string;
  proposal: ProposedTask[];
  committed: boolean;
  assignees: AssigneeOptions;
  mode: Mode;
  onCommitted: () => void;
}) {
  const [rows, setRows] = useState<DraftTask[]>(() =>
    proposal.map((t, i) => ({ ...t, key: i }))
  );
  const [done, setDone] = useState<{ created: number; assigned: number } | null>(
    null
  );
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function update(key: number, patch: Partial<DraftTask>) {
    setRows((prev) => prev.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  }

  function remove(key: number) {
    setRows((prev) => prev.filter((r) => r.key !== key));
  }

  function onAssigneeChange(key: number, value: string) {
    if (value.startsWith("u:")) {
      const id = value.slice(2);
      const u = assignees.users.find((x) => x.id === id);
      update(key, {
        assigneeUserId: id,
        assigneeTeamId: null,
        assigneeName: u?.name ?? null,
      });
    } else if (value.startsWith("t:")) {
      const id = value.slice(2);
      const t = assignees.teams.find((x) => x.id === id);
      update(key, {
        assigneeUserId: null,
        assigneeTeamId: id,
        assigneeName: t?.name ?? null,
      });
    } else {
      update(key, {
        assigneeUserId: null,
        assigneeTeamId: null,
        assigneeName: null,
      });
    }
  }

  function onCommit() {
    if (pending || rows.length === 0) return;
    setError(null);
    const payload: ProposedTask[] = rows.map((r) => ({
      title: r.title,
      notes: r.notes,
      category: r.category,
      priority: r.priority,
      valueCents: r.valueCents,
      dueDate: r.dueDate,
      recurrence: r.recurrence,
      kind: r.kind,
      tags: r.tags,
      assigneeUserId: r.assigneeUserId,
      assigneeTeamId: r.assigneeTeamId,
      assigneeName: r.assigneeName,
    }));
    startTransition(async () => {
      const res = await commitProposal(messageId, payload);
      if (res.ok) {
        setDone(res.data ?? { created: payload.length, assigned: 0 });
        onCommitted();
      } else {
        setError(res.error);
      }
    });
  }

  if (committed || done) {
    return (
      <div className="w-full max-w-[85%] rounded-2xl border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-800">
        {done
          ? `Committed ${done.created} ${done.created === 1 ? "task" : "tasks"}${
              done.assigned ? ` · ${done.assigned} assigned` : ""
            } ✓`
          : "Committed ✓"}
      </div>
    );
  }

  return (
    <div className="w-full rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="border-b border-gray-100 px-3 py-2 text-xs font-medium uppercase tracking-wide text-gray-500">
        Draft — review &amp; commit ({rows.length})
      </div>
      <ul className="divide-y divide-gray-100">
        {rows.map((row) => (
          <li key={row.key} className="flex flex-col gap-2 p-3">
            <div className="flex items-start gap-2">
              <input
                type="text"
                value={row.title}
                onChange={(e) => update(row.key, { title: e.target.value })}
                aria-label="Task title"
                className="w-full flex-1 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              />
              <button
                type="button"
                onClick={() => remove(row.key)}
                aria-label={`Remove "${row.title}"`}
                className="rounded-lg px-2 py-1 text-lg leading-none text-gray-500 hover:bg-gray-100 hover:text-gray-600"
              >
                &times;
              </button>
            </div>

            {(row.category ||
              row.priority !== "p2" ||
              row.valueCents != null ||
              row.dueDate ||
              row.recurrence ||
              row.tags.length > 0 ||
              row.notes) && (
              <div className="flex flex-wrap items-center gap-1.5">
                {row.category && <Chip>@{row.category}</Chip>}
                {row.priority !== "p2" && <Chip>!{row.priority}</Chip>}
                {row.valueCents != null && <Chip>{formatCents(row.valueCents)}</Chip>}
                {row.dueDate && <Chip>due {row.dueDate}</Chip>}
                {row.recurrence && <Chip>every {row.recurrence}</Chip>}
                {row.tags.map((t) => (
                  <Chip key={t}>#{t}</Chip>
                ))}
                {row.notes && <Chip>+ notes</Chip>}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={row.kind}
                onChange={(e) =>
                  update(row.key, { kind: e.target.value as TaskKind })
                }
                aria-label="Task kind"
                className="rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              >
                {KINDS.map((k) => (
                  <option key={k} value={k}>
                    {k}
                  </option>
                ))}
              </select>

              <select
                value={assigneeValue(row)}
                onChange={(e) => onAssigneeChange(row.key, e.target.value)}
                disabled={mode === "admin" && row.kind === "chore"}
                aria-label={mode === "admin" ? "Assign to" : "Direct to"}
                className="min-w-0 flex-1 rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100 disabled:opacity-50"
              >
                <option value="">
                  {mode === "captain"
                    ? "Myself"
                    : row.kind === "chore"
                      ? "Family (chore)"
                      : "Unassigned"}
                </option>
                {assignees.users.map((u) => (
                  <option key={u.id} value={`u:${u.id}`}>
                    {u.name ?? u.email ?? "Worker"}
                  </option>
                ))}
                {assignees.teams.map((t) => (
                  <option key={t.id} value={`t:${t.id}`}>
                    {t.name} (team)
                  </option>
                ))}
              </select>
            </div>
          </li>
        ))}
      </ul>

      {error && (
        <p
          role="alert"
          className="mx-3 mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          {error}
        </p>
      )}

      <div className="flex items-center gap-3 border-t border-gray-100 p-3">
        <button
          type="button"
          onClick={onCommit}
          disabled={pending || rows.length === 0 || rows.some((r) => r.title.trim() === "")}
          className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {pending
            ? "Committing…"
            : `Commit ${rows.length} ${rows.length === 1 ? "task" : "tasks"}`}
        </button>
        <span className="text-xs text-gray-500">
          Adds to your master list. Assigned tasks notify the worker.
        </span>
      </div>
    </div>
  );
}
