"""The AI task assistant: chats, one model turn per message, drafts, and committing them.

The model is a fake (no network) swapped in through the ``assistant_model``
dependency; the adapter's own mapping is tested with the SDK client patched.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest
from sqlalchemy import select

from app.adapters.sql.tables import (
    AiMessageRow,
    AuditLogRow,
    ListRow,
    TagRow,
    TaskRow,
    TaskTagRow,
    TeamMemberRow,
    TeamRow,
)
from app.adapters.standalone import anthropic_client
from app.adapters.standalone.anthropic_client import AnthropicAssistantModel
from app.api.v1.assistant import assistant_model
from app.domain.assistant import (
    MAX_TOKENS,
    AssigneeContext,
    AssistantNotConfigured,
    ChatTurn,
    ModelReply,
    ToolCall,
    normalize_task,
    owner_label,
)

from .conftest import PERSONA, TENANT, tx

pytestmark = pytest.mark.anyio

SECRET_KEY = "sk-ant-test-0123456789-secret"


class FakeModel:
    """Scripted replies; records every call."""

    def __init__(self) -> None:
        self.is_configured = True
        self.replies: list[ModelReply] = []
        self.error: Exception | None = None
        self.calls: list[dict[str, Any]] = []

    async def configured(self) -> bool:
        return self.is_configured

    async def respond(self, *, system, tools, messages, max_tokens) -> ModelReply:
        self.calls.append(
            {"system": system, "tools": tools, "messages": list(messages), "max_tokens": max_tokens}
        )
        if self.error is not None:
            raise self.error
        return self.replies.pop(0) if self.replies else ModelReply(text="Okay.")


class StubConfig:
    """Stands in for ``AiConfig`` in adapter tests."""

    def __init__(self, key: str | None, model: str = "claude-test-model") -> None:
        self._key = key
        self._model = model

    async def key(self) -> str | None:
        return self._key

    async def model(self) -> str:
        return self._model

    async def configured(self) -> bool:
        return bool(self._key)


@pytest.fixture
def fake(app) -> FakeModel:
    model = FakeModel()
    app.dependency_overrides[assistant_model] = lambda: model
    yield model
    app.dependency_overrides.pop(assistant_model, None)


def propose(*tasks: dict[str, Any], text: str = "") -> ModelReply:
    return ModelReply(text=text, tool_calls=[ToolCall("propose_task_list", {"tasks": list(tasks)})])


def task(title: str, **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "title": title,
        "notes": None,
        "category": None,
        "priority": "p2",
        "valueCents": None,
        "dueDate": None,
        "recurrence": None,
        "kind": "work",
        "tags": [],
        "assigneeUserId": None,
        "assigneeTeamId": None,
        "assigneeName": None,
    }
    base.update(fields)
    return base


async def make_team(app, name: str, *members: str) -> str:
    async with tx(app) as s:
        team = TeamRow(name=name, tenant_id=TENANT, persona_id=PERSONA)
        s.add(team)
        await s.flush()
        for uid in members:
            s.add(TeamMemberRow(team_id=team.id, user_id=uid))
        return team.id


async def new_chat(c) -> str:
    r = await c.post("/api/v1/assistant/conversations")
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def rows(app, stmt) -> list:
    async with tx(app) as s:
        return list((await s.execute(stmt)).scalars())


# ---------------------------------------------------------------- conversations


async def test_conversation_crud_and_ownership(app, household, fake):
    owner = await household.person("Dana Owner", "admin")
    other = await household.person("Cap Tain", "captain")
    async with await household.client_for(owner) as c, await household.client_for(other) as o:
        a = await new_chat(c)
        b = await new_chat(c)
        listed = (await c.get("/api/v1/assistant/conversations")).json()
        assert {x["id"] for x in listed} == {a, b}
        assert listed[0]["title"] == "New chat" and listed[0]["createdAt"].endswith("+00:00")

        # Rename: trimmed, capped at 120, blank falls back to the default.
        assert (
            await c.patch(f"/api/v1/assistant/conversations/{a}", json={"title": "  x" * 100})
        ).status_code == 200
        titles = {
            x["id"]: x["title"] for x in (await c.get("/api/v1/assistant/conversations")).json()
        }
        assert len(titles[a]) == 120 and titles[a].startswith("x")
        await c.patch(f"/api/v1/assistant/conversations/{a}", json={"title": "   "})
        titles = {
            x["id"]: x["title"] for x in (await c.get("/api/v1/assistant/conversations")).json()
        }
        assert titles[a] == "New chat"

        # Archive moves it out of the list; unarchive brings it back.
        assert (await c.post(f"/api/v1/assistant/conversations/{a}/archive")).json() == {"ok": True}
        assert [x["id"] for x in (await c.get("/api/v1/assistant/conversations")).json()] == [b]
        assert [
            x["id"] for x in (await c.get("/api/v1/assistant/conversations/archived")).json()
        ] == [a]
        r = await c.post(f"/api/v1/assistant/conversations/{a}/unarchive")
        assert r.status_code == 200 and r.json()["id"] == a
        assert (await c.get("/api/v1/assistant/conversations/archived")).json() == []

        # Someone else's chat is absent, for every action.
        for method, path in [
            ("get", f"/api/v1/assistant/conversations/{a}/messages"),
            ("patch", f"/api/v1/assistant/conversations/{a}"),
            ("delete", f"/api/v1/assistant/conversations/{a}"),
            ("post", f"/api/v1/assistant/conversations/{a}/archive"),
            ("post", f"/api/v1/assistant/conversations/{a}/unarchive"),
            ("post", f"/api/v1/assistant/conversations/{a}/messages"),
        ]:
            kw = {"json": {"title": "mine", "text": "hi"}} if method in ("patch", "post") else {}
            r = await getattr(o, method)(path, **kw)
            assert r.status_code == 404, (method, path, r.text)
            assert r.json()["message"] == "Chat not found"
        assert (await o.get("/api/v1/assistant/conversations")).json() == []

        # Delete takes the messages with it.
        fake.replies.append(ModelReply(text="Hello"))
        await c.post(f"/api/v1/assistant/conversations/{a}/messages", json={"text": "hi"})
        assert (await c.delete(f"/api/v1/assistant/conversations/{a}")).status_code == 200
        assert (await c.get(f"/api/v1/assistant/conversations/{a}/messages")).status_code == 404
        assert (
            await rows(app, select(AiMessageRow.id).where(AiMessageRow.conversation_id == a)) == []
        )

    actions = await rows(app, select(AuditLogRow.action).where(AuditLogRow.actor_id == owner))
    assert actions.count("ai.conversation_created") == 2
    assert "ai.conversation_deleted" in actions


async def test_members_are_refused(app, household, fake):
    member = await household.person("Mel Member", "member")
    async with await household.client_for(member) as c:
        r = await c.get("/api/v1/assistant/conversations")
        assert r.status_code == 403 and r.json()["error"] == "not_allowed"
        assert (await c.post("/api/v1/assistant/conversations")).status_code == 403


# ---------------------------------------------------------------- chat


async def test_send_stores_both_turns_and_the_proposal(app, household, fake):
    owner = await household.person("Dana Owner", "admin")
    worker = await household.person("Jake Worker", "member")
    async with await household.client_for(owner) as c:
        cid = await new_chat(c)
        fake.replies.append(
            propose(
                task("Clean the gutters", assigneeUserId=worker, valueCents=4000),
                task("Mow lawn", kind="chore"),
                text="  Here you go.  ",
            )
        )
        r = await c.post(
            f"/api/v1/assistant/conversations/{cid}/messages",
            json={"text": "  gutters for Jake,\n\n  mow   the lawn  " + "x" * 80},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        user_msg, reply = body["userMessage"], body["assistantMessage"]
        assert user_msg["role"] == "user" and user_msg["content"].startswith("gutters for Jake")
        assert user_msg["proposal"] is None and user_msg["committedAt"] is None
        assert reply["role"] == "assistant" and reply["content"] == "Here you go."
        assert [t["title"] for t in reply["proposal"]] == ["Clean the gutters", "Mow lawn"]
        first = reply["proposal"][0]
        assert first["assigneeUserId"] == worker and first["assigneeName"] == "Jake Worker"
        assert first["valueCents"] == 4000 and first["priority"] == "p2" and first["tags"] == []

        # The chat is titled from the first message (spaces collapsed, 60 characters).
        convo = (await c.get("/api/v1/assistant/conversations")).json()[0]
        assert convo["title"] == ("gutters for Jake, mow the lawn " + "x" * 80)[:60]

        # The model saw the admin's own first name, the people, and one tool.
        call = fake.calls[-1]
        assert call["max_tokens"] == MAX_TOKENS == 8192
        assert "owned by Dana." in call["system"] and "Doug" not in call["system"]
        assert f"Jake Worker — id: {worker}" in call["system"]
        assert "Today is 2026-07-15." in call["system"]
        assert [t["name"] for t in call["tools"]] == ["propose_task_list"]
        assert call["messages"] == [ChatTurn("user", user_msg["content"])]

        # Only the tool call, no text: the old fallback line. A second turn sees history
        # and keeps the title.
        fake.replies.append(propose(task("One more")))
        r = await c.post(f"/api/v1/assistant/conversations/{cid}/messages", json={"text": "more"})
        assert r.json()["assistantMessage"]["content"] == (
            "I've drafted 1 task below — review and Commit, or tell me what to change."
        )
        assert [m.role for m in fake.calls[-1]["messages"]] == ["user", "assistant", "user"]
        fake.replies.append(ModelReply(text="   "))
        r = await c.post(f"/api/v1/assistant/conversations/{cid}/messages", json={"text": "hm"})
        assert r.json()["assistantMessage"]["content"] == (
            "Tell me what tasks you'd like to add, or paste a list."
        )
        assert r.json()["assistantMessage"]["proposal"] is None
        convo = (await c.get("/api/v1/assistant/conversations")).json()[0]
        assert convo["title"].startswith("gutters for Jake")

        msgs = (await c.get(f"/api/v1/assistant/conversations/{cid}/messages")).json()
        assert [m["role"] for m in msgs] == ["user", "assistant"] * 3
        assert msgs[1]["proposal"][1]["kind"] == "chore"

        # Message validation.
        r = await c.post(f"/api/v1/assistant/conversations/{cid}/messages", json={"text": "   "})
        assert r.status_code == 422 and r.json()["message"] == "Type a message"
        r = await c.post(
            f"/api/v1/assistant/conversations/{cid}/messages", json={"text": "x" * 10_001}
        )
        assert r.json()["message"] == "That message is too long"


async def test_owner_without_a_name_is_the_owner(app, household, fake):
    owner = await household.person("", "admin", email="nameless@example.com")
    async with await household.client_for(owner) as c:
        cid = await new_chat(c)
        await c.post(f"/api/v1/assistant/conversations/{cid}/messages", json={"text": "hi"})
    system = fake.calls[-1]["system"]
    assert "owned by the owner." in system and "The owner pastes" in system
    assert owner_label(None) == "the owner" and owner_label("Ana  Ruiz") == "Ana"


async def test_captain_prompt_lists_only_their_people(app, household, fake):
    await household.person("Dana Owner", "admin")
    captain = await household.person("Cass Captain", "captain")
    mate = await household.person("Tia Mate", "member")
    stranger = await household.person("Sam Stranger", "member")
    mine = await make_team(app, "Yard Crew", captain, mate)
    await make_team(app, "Other Crew", stranger)
    async with await household.client_for(captain) as c:
        cid = await new_chat(c)
        fake.replies.append(propose(task("Rake", assigneeUserId=stranger)))
        reply = (
            await c.post(f"/api/v1/assistant/conversations/{cid}/messages", json={"text": "rake"})
        ).json()["assistantMessage"]
    system = fake.calls[-1]["system"]
    assert "You're helping a CAPTAIN" in system
    assert f"Tia Mate — id: {mate}" in system and f"Yard Crew — id: {mine}" in system
    assert "Sam Stranger" not in system and "Other Crew" not in system
    # An id outside the captain's placements is dropped from the draft.
    assert reply["proposal"][0]["assigneeUserId"] is None


# ---------------------------------------------------------------- normalisation


CTX = AssigneeContext(
    users=[("u1", "Jake Worker"), ("u2", None)],
    teams=[("t1", "Yard Crew")],
)


def test_normalize_task_rules():
    assert normalize_task({"title": "   "}, CTX) is None
    assert normalize_task({"notes": "no title"}, CTX) is None

    t = normalize_task(
        {
            "title": "  " + "T" * 400,
            "notes": "  ",
            "category": "  Yard ",
            "priority": "p9",
            "kind": "bogus",
            "recurrence": "hourly",
            "valueCents": 1250.5,
            "dueDate": "2026-02-30",
            "tags": [" Yard ", "yard", "", 7, "WEEKEND", *[f"t{i}" for i in range(40)]],
        },
        CTX,
    )
    assert t is not None
    assert len(t.title) == 300 and t.notes is None and t.category == "yard"
    assert t.priority == "p2" and t.kind == "work" and t.recurrence is None
    assert t.value_cents == 1251  # JavaScript's Math.round: half rounds up
    assert t.due_date is None
    assert t.tags[:3] == ["yard", "weekend", "t0"] and len(t.tags) == 25

    def norm(**raw: Any):
        out = normalize_task({"title": "x", **raw}, CTX)
        assert out is not None
        return out

    assert norm(valueCents=-300).value_cents == 0
    assert norm(valueCents=True).value_cents is None
    assert norm(valueCents="4000").value_cents is None
    assert norm(valueCents=float("inf")).value_cents is None
    assert norm(dueDate="tomorrow").due_date is None
    assert norm(dueDate=" 2026-07-20 ").due_date == "2026-07-20"
    assert norm(recurrence="weekly").recurrence == "weekly"

    # Ids: kept only when known; else the name is tried (case-insensitive).
    a = norm(assigneeUserId="u1", assigneeName="ignored")
    assert (a.assignee_user_id, a.assignee_team_id, a.assignee_name) == ("u1", None, "Jake Worker")
    a = norm(assigneeUserId="u2", assigneeName="Hint")
    assert (a.assignee_user_id, a.assignee_name) == ("u2", "Hint")
    a = norm(assigneeTeamId="t1")
    assert (a.assignee_user_id, a.assignee_team_id, a.assignee_name) == (None, "t1", "Yard Crew")
    a = norm(assigneeUserId="invented", assigneeTeamId="also-invented")
    assert (a.assignee_user_id, a.assignee_team_id, a.assignee_name) == (None, None, None)
    a = norm(assigneeUserId="invented", assigneeName="jake worker")
    assert (a.assignee_user_id, a.assignee_name) == ("u1", "Jake Worker")
    a = norm(assigneeName="YARD crew")
    assert (a.assignee_team_id, a.assignee_name) == ("t1", "Yard Crew")
    a = norm(assigneeName="Nobody")
    assert (a.assignee_user_id, a.assignee_team_id, a.assignee_name) == (None, None, None)
    # Chores are family-wide: never assigned through the draft.
    a = norm(kind="chore", assigneeUserId="u1", assigneeName="Jake Worker")
    assert (a.assignee_user_id, a.assignee_team_id, a.assignee_name) == (None, None, None)


# ---------------------------------------------------------------- commit


async def _proposal_message(c, fake, *tasks) -> str:
    cid = await new_chat(c)
    fake.replies.append(propose(*tasks))
    r = await c.post(f"/api/v1/assistant/conversations/{cid}/messages", json={"text": "go"})
    return r.json()["assistantMessage"]["id"]


async def test_admin_commit_creates_assigns_once(app, household, fake):
    owner = await household.person("Dana Owner", "admin")
    worker = await household.person("Jake Worker", "member")
    crew = await make_team(app, "Yard Crew", worker)
    notifier = app.state.container.notifier
    async with await household.client_for(owner) as c:
        mid = await _proposal_message(
            c,
            fake,
            task("Clean gutters", assigneeUserId=worker, valueCents=4000, tags=["Yard", "yard"]),
            task("Trim hedges", assigneeTeamId=crew, recurrence="weekly", dueDate="2026-07-20"),
            task("Dishes", kind="chore", tags=["home"]),
            task("Plain one"),
        )
        r = await c.post(f"/api/v1/assistant/messages/{mid}/commit", json={})
        assert r.status_code == 200, r.text
        assert r.json() == {"created": 4, "assigned": 2}

        again = await c.post(f"/api/v1/assistant/messages/{mid}/commit", json={})
        assert again.status_code == 409 and again.json()["message"] == "Already committed"

        cid = (await c.get("/api/v1/assistant/conversations")).json()[0]["id"]
        msgs = (await c.get(f"/api/v1/assistant/conversations/{cid}/messages")).json()
        assert msgs[1]["id"] == mid and msgs[1]["committedAt"] is not None

    tasks = await rows(app, select(TaskRow))
    masters = {t.title: t for t in tasks if t.source_task_id is None}
    copies = {t.title: t for t in tasks if t.source_task_id is not None}
    assert set(masters) == {"Clean gutters", "Trim hedges", "Dishes", "Plain one"}
    assert set(copies) == {"Clean gutters", "Trim hedges"}  # the linked-copy flow ran

    lists = {lst.id: lst for lst in await rows(app, select(ListRow))}
    assert lists[masters["Clean gutters"].list_id].type == "master"
    assert lists[masters["Dishes"].list_id].name == "Family"
    assert masters["Dishes"].kind == "chore" and masters["Dishes"].assigned_to_user_id is None
    assert masters["Plain one"].status == "backlog"
    assert masters["Clean gutters"].status == "assigned"
    assert copies["Clean gutters"].assigned_to_user_id == worker
    assert copies["Clean gutters"].value_cents == 4000
    assert copies["Trim hedges"].assigned_team_id == crew
    assert masters["Trim hedges"].series_id == masters["Trim hedges"].id
    assert str(masters["Trim hedges"].due_date) == "2026-07-20"
    assert all(t.created_by == owner for t in tasks)

    tags = {t.name: t.id for t in await rows(app, select(TagRow))}
    assert set(tags) == {"yard", "home"}
    linked = await rows(
        app, select(TaskTagRow.tag_id).where(TaskTagRow.task_id == masters["Clean gutters"].id)
    )
    assert linked == [tags["yard"]]

    # The worker and the team heard about their new jobs.
    assert any(n["user_id"] == worker for n in notifier.sent)

    audit = await rows(
        app, select(AuditLogRow).where(AuditLogRow.action == "ai.proposal_committed")
    )
    assert len(audit) == 1 and audit[0].meta == {"created": 4, "assigned": 2, "mode": "admin"}


async def test_admin_commit_uses_the_edited_batch_and_skips_bad_assignees(app, household, fake):
    owner = await household.person("Dana Owner", "admin")
    async with await household.client_for(owner) as c:
        mid = await _proposal_message(c, fake, task("Original"))
        edited = [
            task("Edited A", assigneeUserId="no-such-person"),
            task("Edited B", kind="chore", assigneeUserId=owner),
        ]
        r = await c.post(f"/api/v1/assistant/messages/{mid}/commit", json={"tasks": edited})
        assert r.json() == {"created": 2, "assigned": 0}
    titles = sorted(t.title for t in await rows(app, select(TaskRow)))
    assert titles == ["Edited A", "Edited B"]


async def test_commit_validation_and_ownership(app, household, fake):
    owner = await household.person("Dana Owner", "admin")
    other = await household.person("Other Admin", "admin")
    async with await household.client_for(owner) as c, await household.client_for(other) as o:
        mid = await _proposal_message(c, fake, task("Keep me"))
        url = f"/api/v1/assistant/messages/{mid}/commit"

        cases = [
            ([], "Nothing to commit"),
            ([task(f"t{i}") for i in range(101)], "Commits are capped at 100 tasks at a time"),
            ([task("x", priority="p9")], "Task 1: invalid priority"),
            ([task("ok"), task("  ")], "Task 2: a title is required"),
            ([task("x", dueDate="2026-02-30")], "Task 1: due date must be YYYY-MM-DD"),
            ([task("x", valueCents=12.5)], "Task 1: invalid value"),
            ([task("x", tags=["a" * 51])], "Task 1: tags must be 1 to 50 characters"),
        ]
        for batch, message in cases:
            r = await c.post(url, json={"tasks": batch})
            assert r.status_code == 422 and r.json()["message"] == message, (message, r.text)

        r = await o.post(url, json={})
        assert r.status_code == 404 and r.json()["message"] == "Proposal not found"
        cid = (await c.get("/api/v1/assistant/conversations")).json()[0]["id"]
        user_mid = (await c.get(f"/api/v1/assistant/conversations/{cid}/messages")).json()[0]["id"]
        r = await c.post(f"/api/v1/assistant/messages/{user_mid}/commit", json={})
        assert r.status_code == 422 and r.json()["message"] == "That message has no proposal"

        # Nothing above committed it.
        assert (await c.post(url, json={})).json() == {"created": 1, "assigned": 0}
    assert [t.title for t in await rows(app, select(TaskRow))] == ["Keep me"]


async def test_captain_commit_stays_inside_their_teams(app, household, fake):
    await household.person("Dana Owner", "admin")
    captain = await household.person("Cass Captain", "captain")
    mate = await household.person("Tia Mate", "member")
    stranger = await household.person("Sam Stranger", "member")
    mine = await make_team(app, "Yard Crew", captain, mate)
    theirs = await make_team(app, "Other Crew", stranger)
    async with await household.client_for(captain) as c:
        mid = await _proposal_message(c, fake, task("placeholder"))
        # The screen may send anything; placements are checked again here.
        batch = [
            task("To mate", assigneeUserId=mate),
            task("To stranger", assigneeUserId=stranger),
            task("To my team", assigneeTeamId=mine),
            task("To their team", assigneeTeamId=theirs),
            task("A chore", kind="chore"),
        ]
        r = await c.post(f"/api/v1/assistant/messages/{mid}/commit", json={"tasks": batch})
        assert r.status_code == 200, r.text
        assert r.json() == {"created": 5, "assigned": 2}

    tasks = {t.title: t for t in await rows(app, select(TaskRow))}
    lists = {lst.id: lst for lst in await rows(app, select(ListRow))}
    assert not any(lst.type == "master" for lst in lists.values())
    assert all(t.status == "assigned" and t.source_task_id is None for t in tasks.values())

    assert tasks["To mate"].assigned_to_user_id == mate
    assert lists[tasks["To mate"].list_id].owner_user_id == mate
    for title in ("To stranger", "To their team", "A chore"):
        assert tasks[title].assigned_to_user_id == captain, title
        assert lists[tasks[title].list_id].owner_user_id == captain
        assert tasks[title].assigned_team_id is None
    assert tasks["To my team"].assigned_team_id == mine
    assert tasks["To my team"].assigned_to_user_id is None
    assert lists[tasks["To my team"].list_id].team_id == mine
    assert tasks["A chore"].kind == "work"


# ---------------------------------------------------------------- the model port


async def test_not_configured_is_a_clear_error(app, household):
    owner = await household.person("Dana Owner", "admin")
    app.dependency_overrides[assistant_model] = lambda: AnthropicAssistantModel(StubConfig(None))
    try:
        async with await household.client_for(owner) as c:
            for r in (
                await c.get("/api/v1/assistant/conversations"),
                await c.post("/api/v1/assistant/conversations"),
            ):
                assert r.status_code == 503
                assert r.json()["error"] == "not_configured"
                assert r.json()["message"] == "The assistant isn't set up yet"
    finally:
        app.dependency_overrides.pop(assistant_model, None)


async def test_not_configured_with_the_real_settings(app, household, monkeypatch):
    # No key in the settings and nothing saved: the real dependency chain says so.
    monkeypatch.setattr(app.state.container.settings, "anthropic_api_key", None)
    owner = await household.person("Dana Owner", "admin")
    async with await household.client_for(owner) as c:
        r = await c.get("/api/v1/assistant/conversations")
        assert r.status_code == 503 and r.json()["error"] == "not_configured"


class _FakeClient:
    """Stands in for ``anthropic.AsyncAnthropic``."""

    last: dict[str, Any] = {}

    def __init__(self, *, api_key: str, timeout: float, outcome: Any) -> None:
        self.outcome = outcome
        self.messages = self
        _FakeClient.last = {"api_key": api_key, "timeout": timeout}

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        return None

    async def create(self, **params: Any) -> Any:
        _FakeClient.last["params"] = params
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _patch_sdk(monkeypatch, outcome: Any) -> None:
    monkeypatch.setattr(
        anthropic_client.anthropic,
        "AsyncAnthropic",
        lambda *, api_key, timeout: _FakeClient(api_key=api_key, timeout=timeout, outcome=outcome),
    )


_REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize(
    "error",
    [
        anthropic.InternalServerError(
            "boom", response=httpx2.Response(500, request=_REQ), body=None
        ),
        anthropic.AuthenticationError(
            f"bad key {SECRET_KEY}", response=httpx2.Response(401, request=_REQ), body=None
        ),
        anthropic.APIConnectionError(request=_REQ),
    ],
)
async def test_upstream_failure_is_502_and_keeps_the_user_turn(app, household, monkeypatch, error):
    owner = await household.person("Dana Owner", "admin")
    _patch_sdk(monkeypatch, error)
    app.dependency_overrides[assistant_model] = lambda: AnthropicAssistantModel(
        StubConfig(SECRET_KEY)
    )
    try:
        async with await household.client_for(owner) as c:
            cid = await new_chat(c)
            r = await c.post(f"/api/v1/assistant/conversations/{cid}/messages", json={"text": "hi"})
            assert r.status_code == 502
            assert r.json()["error"] == "upstream_error"
            assert r.json()["message"] == "Claude couldn't respond just now — try again in a moment"
            assert SECRET_KEY not in r.text
            msgs = (await c.get(f"/api/v1/assistant/conversations/{cid}/messages")).json()
            assert [(m["role"], m["content"]) for m in msgs] == [("user", "hi")]
    finally:
        app.dependency_overrides.pop(assistant_model, None)


async def test_adapter_sends_the_turn_and_reads_text_and_tool_calls(monkeypatch):
    content = [
        SimpleNamespace(type="thinking", thinking=""),
        SimpleNamespace(type="text", text="Drafted. "),
        SimpleNamespace(type="tool_use", name="propose_task_list", input={"tasks": []}),
        SimpleNamespace(type="text", text="Review it."),
    ]
    _patch_sdk(monkeypatch, SimpleNamespace(content=content))
    model = AnthropicAssistantModel(StubConfig(SECRET_KEY, model="claude-configured"))
    reply = await model.respond(
        system="sys",
        tools=[{"name": "propose_task_list", "input_schema": {"type": "object"}}],
        messages=[ChatTurn("user", "a"), ChatTurn("assistant", "b"), ChatTurn("user", "c")],
        max_tokens=MAX_TOKENS,
    )
    assert reply.text == "Drafted. Review it."
    assert reply.tool_calls == [ToolCall("propose_task_list", {"tasks": []})]
    sent = _FakeClient.last
    assert sent["api_key"] == SECRET_KEY
    assert sent["params"]["model"] == "claude-configured"
    assert sent["params"]["max_tokens"] == 8192
    assert sent["params"]["system"] == "sys"
    assert sent["params"]["messages"] == [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
        {"role": "user", "content": "c"},
    ]


async def test_adapter_without_a_key_refuses():
    model = AnthropicAssistantModel(StubConfig(None))
    assert await model.configured() is False
    with pytest.raises(AssistantNotConfigured):
        await model.respond(system="s", tools=[], messages=[], max_tokens=1)
