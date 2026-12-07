"""The assistant eval: its scorer, and that the published scripted numbers are current."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.adapters.standalone.scripted_assistant import ScriptedAssistantModel
from app.domain.assistant import TOOL_NAME, ModelReply, ToolCall
from app.evals.assistant import evaluate, markdown, score, summary_row
from app.evals.assistant_cases import CASES

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).resolve().parents[2]


class Oracle:
    """Answers every case exactly as expected: the scorer must give it full marks."""

    def __init__(self) -> None:
        self.by_text = {c.text: c for c in CASES}

    async def configured(self) -> bool:
        return True

    async def respond(self, *, system, tools, messages, max_tokens) -> ModelReply:
        case = self.by_text[messages[-1].content]
        users = {u for u, _ in case.context.users}
        tasks = []
        for want in case.tasks:
            raw = {"title": " ".join(want.keywords)}
            for name, value in want.checks().items():
                if name == "assignee":
                    if value:
                        key = "assigneeUserId" if value in users else "assigneeTeamId"
                        raw[key] = value
                else:
                    camel = {"value_cents": "valueCents", "due_date": "dueDate"}.get(name, name)
                    raw[camel] = value
            tasks.append(raw)
        calls = [ToolCall(name=TOOL_NAME, input={"tasks": tasks})] if tasks else []
        return ModelReply(text="ok", tool_calls=calls)


class Silent:
    async def configured(self) -> bool:
        return True

    async def respond(self, **_) -> ModelReply:
        return ModelReply(text="I can't help with that.")


async def test_a_perfect_answer_scores_full_marks():
    results = await evaluate(Oracle(), "oracle")
    assert results.passed == len(CASES)
    assert results.right == results.checks


async def test_no_answer_only_passes_the_case_with_nothing_to_do():
    results = await evaluate(Silent(), "silent")
    assert [r.case.id for r in results.cases if r.passed] == ["chit-chat"]


def test_a_wrong_field_and_an_extra_draft_are_both_misses():
    from app.domain.assistant import ProposedTask

    case = next(c for c in CASES if c.id == "ask-in-prose")
    drafts = [
        ProposedTask(
            title="Wash both cars",
            assignee_user_id="u-rosa",
            value_cents=1500,
            due_date="2026-07-18",
        ),
        ProposedTask(title="Buy soap"),
    ]
    r = score(case, drafts)
    assert not r.passed
    assert r.checks == 5 and r.right == 3  # count wrong, assignee wrong
    assert any("assignee 'u-rosa'" in m for m in r.misses)


async def test_published_scripted_numbers_are_current():
    """docs/Assistant_Eval.md and docs/DEVELOPMENT.md show what the scripted model scores today."""
    results = await evaluate(ScriptedAssistantModel(), "Scripted demo stand-in")
    doc = (ROOT / "docs" / "Assistant_Eval.md").read_text()
    dev = (ROOT / "docs" / "DEVELOPMENT.md").read_text()
    row = summary_row(results)
    assert row in doc, f"update docs/Assistant_Eval.md: {row}"
    assert row in dev, f"update the eval table in docs/DEVELOPMENT.md: {row}"
    table = markdown(results).split("\n", 2)[2]  # the per-case table
    assert table in doc, "rerun: uv run python -m app.evals.assistant --markdown"
