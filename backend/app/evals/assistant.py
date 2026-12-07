"""Score the task assistant on fixed cases: ``python -m app.evals.assistant``.

Each case sends one message through the same path the app uses (the admin or
captain system prompt, the ``propose_task_list`` tool, then
``proposal_from_reply`` to clean the answer) and checks the drafts against
``assistant_cases.CASES``.

- ``--model scripted`` (default) scores the demo's scripted stand-in. Free,
  offline and deterministic; the test suite runs it.
- ``--model claude`` scores Claude. It needs ``ANTHROPIC_API_KEY`` and makes
  one paid API call per case, so it never runs in tests or CI.
  ``ANTHROPIC_MODEL`` picks the model (default: the app's default).
- ``--markdown`` prints the per-case table used in docs/Assistant_Eval.md.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field

from ..adapters.standalone.scripted_assistant import ScriptedAssistantModel
from ..domain.ai_settings import DEFAULT_MODEL
from ..domain.assistant import (
    MAX_TOKENS,
    AssistantModel,
    ChatTurn,
    ProposedTask,
    admin_system_prompt,
    captain_system_prompt,
    proposal_from_reply,
    propose_tool,
)
from .assistant_cases import CASES, OWNER, TODAY, Case, Expected


@dataclass
class CaseResult:
    case: Case
    drafts: list[ProposedTask]
    count_ok: bool
    checks: int = 0
    right: int = 0
    misses: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.count_ok and not self.misses


@dataclass
class Results:
    model: str
    cases: list[CaseResult]

    @property
    def passed(self) -> int:
        return sum(r.passed for r in self.cases)

    @property
    def checks(self) -> int:
        return sum(r.checks for r in self.cases)

    @property
    def right(self) -> int:
        return sum(r.right for r in self.cases)

    def summary(self) -> str:
        pct = round(100 * self.right / self.checks) if self.checks else 0
        return (
            f"{self.passed} of {len(self.cases)} cases fully right; "
            f"{self.right} of {self.checks} checks right ({pct}%)"
        )


def _assignee(t: ProposedTask) -> str | None:
    return t.assignee_user_id or t.assignee_team_id


def _value(t: ProposedTask, name: str) -> object:
    return _assignee(t) if name == "assignee" else getattr(t, name)


def score(case: Case, drafts: Sequence[ProposedTask]) -> CaseResult:
    """Match each expected task to a draft by title keywords, then check its fields.

    Every expected task is one check (was it drafted at all?) plus one per
    field it names. The draft count is its own check: extra or missing drafts
    fail the case.
    """
    result = CaseResult(case, list(drafts), count_ok=len(drafts) == len(case.tasks))
    result.checks += 1
    result.right += result.count_ok
    if not result.count_ok:
        result.misses.append(f"{len(drafts)} drafts, expected {len(case.tasks)}")
    unused = list(drafts)
    for want in case.tasks:
        checks = want.checks()
        result.checks += 1 + len(checks)
        found = _find(want, unused)
        if found is None:
            result.misses.append(f"no draft for {' '.join(want.keywords)!r}")
            continue
        unused.remove(found)
        result.right += 1
        for name, expected in checks.items():
            got = _value(found, name)
            if got == expected:
                result.right += 1
            else:
                result.misses.append(
                    f"{' '.join(want.keywords)}: {name} {got!r}, want {expected!r}"
                )
    return result


def _find(want: Expected, drafts: Sequence[ProposedTask]) -> ProposedTask | None:
    return next(
        (d for d in drafts if all(k in d.title.lower() for k in want.keywords)),
        None,
    )


async def run_case(model: AssistantModel, case: Case) -> CaseResult:
    ctx = case.context
    system = (
        captain_system_prompt(ctx, TODAY)
        if case.mode == "captain"
        else admin_system_prompt(OWNER, ctx, TODAY)
    )
    reply = await model.respond(
        system=system,
        tools=[propose_tool(OWNER)],
        messages=[ChatTurn(role="user", content=case.text)],
        max_tokens=MAX_TOKENS,
    )
    return score(case, proposal_from_reply(reply, ctx) or [])


async def evaluate(model: AssistantModel, name: str, cases: Sequence[Case] = CASES) -> Results:
    return Results(name, [await run_case(model, c) for c in cases])


def summary_row(results: Results) -> str:
    """One row of the results table in docs/DEVELOPMENT.md and docs/Assistant_Eval.md."""
    pct = round(100 * results.right / results.checks) if results.checks else 0
    return (
        f"| {results.model} | {results.passed} of {len(results.cases)} | "
        f"{results.right} of {results.checks} ({pct}%) |"
    )


def markdown(results: Results) -> str:
    """The per-case table for docs/Assistant_Eval.md."""
    lines = [
        f"**{results.model}:** {results.summary()}.",
        "",
        "| Case | What it tests | Result | Misses |",
        "|---|---|---|---|",
    ]
    for r in results.cases:
        mark = "pass" if r.passed else f"{r.right} of {r.checks}"
        misses = "; ".join(r.misses) or ""
        lines.append(f"| `{r.case.id}` | {r.case.what} | {mark} | {misses} |")
    return "\n".join(lines)


class _EnvKey:
    """Just enough of ``AiConfig`` for the Anthropic adapter: the key from the env."""

    def __init__(self, key: str, model: str) -> None:
        self._key, self._model = key, model

    async def key(self) -> str:
        return self._key

    async def model(self) -> str:
        return self._model

    async def configured(self) -> bool:
        return True


def _model(name: str) -> tuple[AssistantModel, str]:
    if name == "scripted":
        return ScriptedAssistantModel(), "Scripted demo stand-in"
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("--model claude needs ANTHROPIC_API_KEY (one paid call per case)")
    from ..adapters.standalone.anthropic_client import AnthropicAssistantModel

    model_id = os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL
    return AnthropicAssistantModel(_EnvKey(key, model_id)), model_id  # type: ignore[arg-type]


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.evals.assistant")
    parser.add_argument("--model", choices=("scripted", "claude"), default="scripted")
    parser.add_argument("--markdown", action="store_true", help="print the per-case table")
    args = parser.parse_args(argv)
    model, name = _model(args.model)
    if args.model == "claude":
        print(f"Calling {name} once per case ({len(CASES)} calls).", file=sys.stderr)
    results = asyncio.run(evaluate(model, name))
    if args.markdown:
        print(markdown(results))
        return
    for r in results.cases:
        print(f"{'PASS' if r.passed else 'MISS'}  {r.case.id:<16} {'; '.join(r.misses)}")
    print(f"\n{name}: {results.summary()}")


if __name__ == "__main__":
    main()
