"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { PersonDTO, TeamWithMembers } from "@/lib/teams";

import {
  addMemberAction,
  addPersonAction,
  createTeamAction,
  deactivatePersonAction,
  deleteTeamAction,
  removeMemberAction,
  setMemberEmailAction,
  setRoleAction,
} from "./actions";

const inputCls =
  "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

function ErrorNote({ message }: { message: string }) {
  return (
    <p
      role="alert"
      className="mb-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
    >
      {message}
    </p>
  );
}

// ---------- People ----------

function PersonRow({ person, selfId }: { person: PersonDTO; selfId: string }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [editingEmail, setEditingEmail] = useState(false);
  const isSelf = person.id === selfId;
  const isAdmin = person.role === "admin";

  function run(fn: () => Promise<{ ok: true } | { ok: false; error: string }>) {
    setError(null);
    startTransition(async () => {
      const res = await fn();
      if (res.ok) {
        setEditingEmail(false);
        router.refresh();
      } else setError(res.error);
    });
  }

  function onDeactivate() {
    if (!window.confirm(`Remove ${person.name ?? "this member"} from Stax?`)) return;
    run(() => deactivatePersonAction(person.id));
  }

  function onSaveEmail(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const value = String(new FormData(e.currentTarget).get("email") ?? "").trim();
    if (!value) return;
    run(() => setMemberEmailAction(person.id, value));
  }

  return (
    <li className="flex flex-col gap-2 py-2.5 sm:flex-row sm:items-center sm:gap-3">
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-semibold text-gray-900">
          {person.name ?? "Unnamed"}
          {isSelf ? <span className="ml-1 text-xs text-gray-500">(you)</span> : null}
          {isAdmin ? null : !person.email ? (
            <span
              className="ml-2 align-middle rounded-full bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-600"
              title="No email — admin-managed, can't sign in"
            >
              Tracked
            </span>
          ) : person.pending ? (
            <span className="ml-2 align-middle rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-700">
              Pending
            </span>
          ) : (
            <span className="ml-2 align-middle rounded-full bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-700">
              Joined
            </span>
          )}
        </p>

        {editingEmail ? (
          <form onSubmit={onSaveEmail} className="mt-1 flex items-center gap-2">
            <input
              name="email"
              type="email"
              required
              defaultValue={person.email ?? ""}
              placeholder="name@email.com"
              className="w-full max-w-xs rounded-lg border border-gray-300 px-2 py-1 text-xs outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            />
            <button
              type="submit"
              disabled={pending}
              className="rounded-lg bg-brand-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-brand-700 disabled:opacity-60"
            >
              Save
            </button>
            <button
              type="button"
              onClick={() => setEditingEmail(false)}
              className="text-xs text-gray-500 hover:text-gray-700"
            >
              Cancel
            </button>
          </form>
        ) : (
          <p className="truncate text-xs text-gray-500">
            {[person.email, person.phone].filter(Boolean).join(" · ") || "—"}
            {!isAdmin ? (
              <button
                type="button"
                onClick={() => setEditingEmail(true)}
                className="ml-2 text-brand-600 hover:text-brand-700"
              >
                {person.email ? "Edit" : "Add email"}
              </button>
            ) : null}
          </p>
        )}
        {error ? <p className="text-xs text-red-600">{error}</p> : null}
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <Link
          href={`/checklist?u=${person.id}`}
          className="rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-xs font-medium text-gray-600 hover:bg-gray-50"
          title={`Print ${person.name ?? "this member"}'s checklist`}
        >
          🖨
        </Link>
        <select
          value={person.role}
          onChange={(e) =>
            run(() =>
              setRoleAction(person.id, e.target.value as "admin" | "captain" | "member")
            )
          }
          disabled={pending || isSelf}
          aria-label={`Role for ${person.name ?? "member"}`}
          title={isSelf ? "You can't change your own role" : undefined}
          className="rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100 disabled:opacity-60"
        >
          <option value="member">Member</option>
          <option value="captain">Captain</option>
          <option value="admin">Admin</option>
        </select>
        {!isSelf ? (
          <button
            type="button"
            onClick={onDeactivate}
            disabled={pending}
            aria-label={`Remove ${person.name ?? "member"}`}
            className="rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-xs font-medium text-gray-600 hover:border-red-300 hover:bg-red-50 hover:text-red-600 disabled:opacity-60"
          >
            Remove
          </button>
        ) : null}
      </div>
    </li>
  );
}

function AddMemberForm() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setDone(null);
    const form = event.currentTarget;
    const data = new FormData(form);
    const name = String(data.get("name") ?? "").trim();
    const email = String(data.get("email") ?? "").trim();
    startTransition(async () => {
      const res = await addPersonAction(name, email);
      if (res.ok) {
        form.reset();
        setDone(`${name} added — they can be assigned work now.`);
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="mb-1 text-base font-semibold text-gray-900">Add a member</h2>
      <p className="mb-3 text-xs text-gray-500">
        With an email they&apos;re <strong>Pending</strong> — assignable now, and
        their account links automatically when they first sign in with that email.
        Leave email blank for a <strong>Tracked</strong> member you manage on their
        behalf (no login). Either way they can be put on teams and assigned work
        right away.
      </p>
      {error ? <ErrorNote message={error} /> : null}
      {done ? (
        <p className="mb-3 rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-800">
          {done}
        </p>
      ) : null}
      <form onSubmit={onSubmit} className="flex flex-col gap-2 sm:flex-row">
        <input name="name" required placeholder="Name" className={`${inputCls} sm:flex-1`} />
        <input
          name="email"
          type="email"
          placeholder="name@email.com (optional)"
          className={`${inputCls} sm:flex-1`}
        />
        <button
          type="submit"
          disabled={pending}
          className="shrink-0 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? "Adding…" : "Add"}
        </button>
      </form>
    </div>
  );
}

function PeopleList({
  people,
  selfId,
}: {
  people: PersonDTO[];
  selfId: string;
}) {
  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="mb-1 text-base font-semibold text-gray-900">People</h2>
      <p className="mb-3 text-xs text-gray-500">
        Everyone in Stax. Members do the work; captains direct their teams and
        get the AI assistant; admins control the system. Change a role or email
        inline.
      </p>
      {people.length === 0 ? (
        <p className="text-sm text-gray-500">No one yet — add a member above.</p>
      ) : (
        <ul className="divide-y divide-gray-100">
          {people.map((p) => (
            <PersonRow key={p.id} person={p} selfId={selfId} />
          ))}
        </ul>
      )}
    </div>
  );
}

// ---------- Create team ----------

function CreateTeamForm() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const form = event.currentTarget;
    const name = String(new FormData(form).get("name") ?? "").trim();
    if (!name) {
      setError("Team name is required");
      return;
    }
    startTransition(async () => {
      const res = await createTeamAction(name);
      if (res.ok) {
        form.reset();
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <h2 className="mb-3 text-base font-semibold text-gray-900">
        Create a team
      </h2>
      {error ? <ErrorNote message={error} /> : null}
      <form onSubmit={onSubmit} className="flex gap-2">
        <input
          name="name"
          required
          placeholder="Team name (e.g. The Kids)"
          className={`${inputCls} flex-1`}
        />
        <button
          type="submit"
          disabled={pending}
          className="shrink-0 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:opacity-60"
        >
          {pending ? "Creating…" : "Create"}
        </button>
      </form>
    </div>
  );
}

// ---------- Team card ----------

function TeamCard({
  team,
  candidates: roster,
}: {
  team: TeamWithMembers;
  candidates: PersonDTO[];
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const memberIds = new Set(team.members.map((m) => m.id));
  const candidates = roster.filter((w) => !memberIds.has(w.id));

  function run(action: () => Promise<{ ok: true } | { ok: false; error: string }>) {
    setError(null);
    startTransition(async () => {
      const res = await action();
      if (res.ok) {
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  function onAddMember(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const userId = String(new FormData(form).get("userId") ?? "");
    if (!userId) return;
    setError(null);
    startTransition(async () => {
      const res = await addMemberAction(team.id, userId);
      if (res.ok) {
        form.reset();
        router.refresh();
      } else {
        setError(res.error);
      }
    });
  }

  function onDelete() {
    if (!window.confirm(`Delete team "${team.name}"? This cannot be undone.`)) {
      return;
    }
    run(() => deleteTeamAction(team.id));
  }

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-gray-900">{team.name}</h3>
        <button
          type="button"
          disabled={pending}
          onClick={onDelete}
          className="rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 disabled:opacity-60"
        >
          Delete team
        </button>
      </div>

      {error ? <ErrorNote message={error} /> : null}

      <div className="mb-3 flex flex-wrap gap-1.5">
        {team.members.length === 0 ? (
          <p className="text-sm text-gray-500">No members yet.</p>
        ) : (
          team.members.map((m) => (
            <span
              key={m.id}
              className="inline-flex items-center gap-1 rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-700"
            >
              {m.name ?? m.email ?? "Unnamed"}
              <button
                type="button"
                disabled={pending}
                onClick={() => run(() => removeMemberAction(team.id, m.id))}
                aria-label={`Remove ${m.name ?? m.email ?? "member"} from ${team.name}`}
                className="rounded-full px-0.5 text-gray-500 hover:text-red-600 disabled:opacity-60"
              >
                &times;
              </button>
            </span>
          ))
        )}
      </div>

      {candidates.length > 0 ? (
        <form onSubmit={onAddMember} className="flex gap-2">
          <select
            name="userId"
            aria-label={`Add a member to ${team.name}`}
            required
            defaultValue=""
            className={`${inputCls} flex-1`}
          >
            <option value="" disabled>
              Add a member…
            </option>
            {candidates.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name ?? w.email ?? "Unnamed"}
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={pending}
            className="shrink-0 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 shadow-sm hover:bg-gray-50 disabled:opacity-60"
          >
            Add
          </button>
        </form>
      ) : (
        <p className="text-xs text-gray-500">
          All active workers are already on this team.
        </p>
      )}
    </div>
  );
}

// ---------- Manager ----------

export function TeamManager({
  people,
  teams,
  selfId,
}: {
  people: PersonDTO[];
  teams: TeamWithMembers[];
  selfId: string;
}) {
  // Anyone who isn't an admin can be placed on a team (members + captains,
  // including pre-approved people who haven't signed in yet).
  const teamCandidates = people.filter((p) => p.role !== "admin");
  return (
    <div className="space-y-4">
      <AddMemberForm />
      <PeopleList people={people} selfId={selfId} />
      <CreateTeamForm />
      {teams.map((team) => (
        <TeamCard key={team.id} team={team} candidates={teamCandidates} />
      ))}
    </div>
  );
}
