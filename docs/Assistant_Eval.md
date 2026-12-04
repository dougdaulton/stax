# Assistant Eval

How well the task assistant turns what people type into draft tasks, scored on
fixed cases in [`backend/app/evals/assistant_cases.py`](../backend/app/evals/assistant_cases.py).

Each case sends one message through the same path the app uses: the admin or
captain system prompt, the `propose_task_list` tool, and the same clean-up
(`proposal_from_reply`) before anything reaches the screen. A case then checks:

- the number of drafts (extra or missing drafts fail the case);
- that each expected task was drafted (matched by title keywords);
- the fields that case names: assignee (a person, a team, or nobody), value,
  due date (today is Wednesday 2026-07-15), repeat, priority, kind.

A case is **fully right** when every check passes.

## Run it

```bash
cd backend
uv run python -m app.evals.assistant                  # the demo's scripted stand-in (free)
ANTHROPIC_API_KEY=... uv run python -m app.evals.assistant --model claude
uv run python -m app.evals.assistant --markdown       # the table below
```

`--model claude` makes one paid API call per case (14), so it never runs in
tests or CI. `ANTHROPIC_MODEL` picks the model; the default is the app's.
The scripted run is part of the test suite, which fails if the numbers here
go stale.

## Results

| Model | Cases fully right | Checks right |
|---|---|---|
| Scripted demo stand-in | 5 of 14 | 50 of 71 (70%) |
| Claude (the app's default model) | not run yet | not run yet |

The scripted stand-in is what the public demo uses. It reads lists and Stax's
shortcuts, so it gets those right and misses work said in plain sentences
("on Saturday", "every week", "a daily chore"). That gap is what Claude is for.
The Claude row needs a run with a key; until then it stays empty rather than
guessed.

### Per case: scripted demo stand-in

| Case | What it tests | Result | Misses |
|---|---|---|---|
| `shortcuts` | Bulleted list with Stax shortcuts | pass |  |
| `numbered` | Numbered list, one owner each | pass |  |
| `ask-in-prose` | One job asked in a sentence | 2 of 5 | wash: assignee None, want 'u-theo'; wash: value_cents None, want 1500; wash: due_date None, want '2026-07-18' |
| `team-in-prose` | Two jobs for a team, by day name | 2 of 7 | 1 drafts, expected 2; hedges: due_date None, want '2026-07-17'; no draft for 'rake' |
| `repeat-in-words` | Repeat and pay said in words | 3 of 5 | trash: assignee None, want 'u-rosa'; trash: recurrence None, want 'weekly' |
| `chore` | A family chore stays unassigned | 3 of 5 | fish: recurrence None, want 'daily'; fish: kind 'work', want 'chore' |
| `paragraph` | Three jobs buried in a paragraph | 1 of 4 | 1 drafts, expected 3; no draft for 'door'; no draft for 'dog food' |
| `urgent` | Urgency and 'today' in words | 2 of 4 | plumber: due_date None, want '2026-07-15'; plumber: priority 'p2', want 'p1' |
| `cents-tomorrow` | Dollars and cents, due tomorrow | 3 of 4 | dry cleaning: due_date None, want '2026-07-16' |
| `monthly` | Monthly in words | 2 of 3 | filter: recurrence None, want 'monthly' |
| `stranger` | Someone not in the household stays unassigned | pass |  |
| `chit-chat` | Nothing to do: no tasks | pass |  |
| `captain` | Captain hands out work to teammates | pass |  |
| `captain-team` | Captain gives a job to the whole team | 2 of 4 | brush: assignee None, want 't-yard'; brush: due_date None, want '2026-07-18' |
