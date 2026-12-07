# Stax features

Everything Stax does today, grouped by area. Screenshots are in
[SCREENSHOTS.md](SCREENSHOTS.md); try any of it on the
[live demo](https://demo.stax.team).

## The master list (admin)

- **One private list** of everything the house and property need. Nobody else ever sees it.
- **Tasks** carry priority, due date, repeat rule, tags, colour and a dollar value.
- **Quick add** reads one line: `Mow lawn @yard !p1 $20 #weekend due:sat every:week`.
- **Urgency sort** scores each task by priority, age and how close its due date is.
- **Eisenhower and Triage matrices** lay the list out by urgency and importance.
- **Triage needs a reason:** flagging something urgent asks for a written cost of delay.
- **Repeats that don't drift:** recurring tasks come back on their own schedule.
- **Calendar** shows a month of due work and work days.
- **Patterns** (admin only) shows how each person keeps up with recurring tasks and chores, side by side.

## Jobs for the crew

- **Assign with a value:** assigning puts a copy on that person's or team's list, with its pay.
- **Teams** group crew members; a **captain** runs a team's jobs.
- **Progress, notes and photos** on each job, from the phone.
- **The pool:** jobs the admin flags as open; anyone can ask for up to 10, and the admin approves or declines.
- **Printable checklist** of a person's jobs, grouped by work day and project.

## Family

- **Chores and allowance** for the family, kept apart from paid jobs.
- **The family circle** decides who does chores and earns allowance.

## Money

- **Earnings:** each person sees what their finished jobs have earned.
- **Verify and pay:** the admin checks the work and marks it paid.
- **Payment handles, never bank details:** Stax keeps each person's preferred payment method and handle on file.

## Projects and work days

- **Projects** group tasks, with dependencies between them.
- **Work days** invite crew, check the weather forecast and run a shared checklist.

## The assistant (optional)

- **Draft tasks from a paste:** a list or a conversation becomes draft tasks, with assignees.
- **Review before commit:** the admin or a captain checks the drafts first.
- **Your own key:** an Anthropic key, saved on Settings and stored encrypted.
- **Scored:** a fixed set of 14 cases checks it ([Assistant_Eval.md](Assistant_Eval.md)).

## People, sign-in and roles

- **Invite-only household:** sign in with Google or an emailed link (no passwords), through Sane.
- **Roles:** admin (everything), captain (a team's jobs) and member.
- **Crew without accounts:** the admin can add people by name who never sign in.

## On the phone

- **Installable PWA** for each crew member, showing only their own jobs.
- **Push notifications** for new jobs, finished work and payments, plus email and optional iMessage (BlueBubbles).
- **Roadmap** of proposed features that everyone in the household votes on.
- **Languages:** English, with Spanish and French machine translations waiting for review.
- **Light and dark** screens, checked against WCAG 2.1 AA.

## The demo

- **A fictional household** (the Riveras and their helpers) with about eight weeks of history.
- **One tap in** as the admin or any crew member, no account needed.
- **Resets every night**, and its assistant is a scripted stand-in that never spends money.

See [DEMO.md](DEMO.md) for how the demo runs.
