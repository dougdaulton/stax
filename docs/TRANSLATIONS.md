# Translations

Stax's words live in string files, one per language, on Sane's translations
foundation (sane-core's `sane_core.i18n`, and Sane's `core/docs/TRANSLATIONS.md`).
English is the base. Spanish and French are machine translations waiting for a
person to check them.

## Where the words are

| What | Files |
| --- | --- |
| Screens (next-intl, ICU syntax) | `frontend/messages/en.json`, `es.json`, `fr.json` |
| API error messages and hints (Babel `.po`, catalog domain `stax`) | `backend/app/locales/<language>/LC_MESSAGES/stax.po` |

Every key starts with `stax.` (`stax.nav.tasks`, `stax.error.task_not_found`).
The English sentence is never the key, so rewording English never breaks a
lookup. Lists in the code that the screens turn into keys (navigation items,
view modes, roles, sign-in error codes) hold ids; their words are in the files
under that id, and the ids are listed in `frontend/lib/i18n/keys.ts`.

People's names, task titles and anything else a person typed are data and stay
as they are.

### Backend errors

A domain error carries its English text and the key of its string:

```python
raise NotFound("Task not found", key="stax.error.task_not_found")
raise Conflict(
    f"“{task.title}” isn't finished yet",
    key="stax.error.payment_job_not_finished",
    params={"title": task.title},
)
```

The domain stays stdlib-only: it only names keys. `api/errors.py` builds the
`{error, message, hint?, trace_id}` envelope with sane-core's `error_response`,
which looks the key up in the request's language and fills in `params`. A hint
works the same way through `hint_key`. The English text stays on the exception,
for logs and tests. An error with no key keeps its English text, or Sane's
generic text for its slug in another language (FastAPI's own validation
messages are like this).

## Which language is used

The `sane_locale` cookie (set by the language picker in Settings), then the
browser's Accept-Language, then English. `<html lang>` follows it, and API calls
send it as Accept-Language (`lib/api/client.ts`, `lib/api/server.ts`) so error
messages match the screens; responses say their language in `Content-Language`.
Stax's users have no stored language yet, so the choice is kept in the browser
only.

## Adding a string

1. Add the key and its English to `frontend/messages/en.json`, or to
   `backend/app/locales/en/LC_MESSAGES/stax.po` for an API message.
2. Add the same key to every other language's file. A placeholder (`{name}`)
   or tag (`<b>…</b>`) must appear exactly as in English.
3. Use it: `t("settings.title")` in a screen (`useTranslations` in a client
   component, `getTranslations` in a server one), or `key="stax.error.…"` on a
   backend error.

`pnpm test` and `uv run pytest` fail when a language is missing a key, a
placeholder or tag changes, the code asks for a key English doesn't have, or
(backend) a string is no longer used or its English differs from the code's.

## Adding a language

Stax can speak the languages sane-core ships (`SUPPORTED_LANGUAGES`: today
English, Spanish and French). For one of those, or after adding one to Sane:

1. Copy `en.json` to `<language>.json` and `en/LC_MESSAGES/stax.po` to
   `<language>/LC_MESSAGES/stax.po`, and translate every string.
2. Add the language to `LANGUAGES` in `frontend/i18n/config.ts` and to `FILES`
   in `frontend/i18n/request.ts`, and import its file in
   `frontend/test/i18n.test.ts`.
3. If a machine translated it, mark it as below until a person has checked it,
   and add it to `MACHINE_TRANSLATED_LANGUAGES`.

## Reviewing a machine translation

1. Read the language's JSON file and `.po` file next to English and fix the
   text. Keep `{placeholders}` and `<tag>`s exactly as in English; the tests
   check them.
2. When every string is checked, remove the marks:
   - JSON: set `"machine_translated"` to `"false"` in `_meta`, and drop the
     language from `MACHINE_TRANSLATED_LANGUAGES` in `frontend/i18n/config.ts`
     (a test keeps the two in step);
   - `.po`: delete the `# MACHINE-TRANSLATED` header line and set
     `Last-Translator` to the reviewer.

Until then Settings says the language is a machine translation, under the
picker.

## Not in string files yet

- **Screens:** the app shell (navigation, layout switcher), sign-in, the
  emailed-link page, the invite page and Settings are done. The rest of the
  screens still have English in the code: the invite form, Tasks (list, card, filter
  bar, detail, edit form, assign panel, comments, media, import), Jobs and
  Earnings, Chores, Pool, Projects, Work Days, Calendar, Team, Roadmap,
  Patterns, Matrix, Checklist and the Assistant, plus `components/badge-ui`,
  `urgency-ui` and `install-prompt` and the labels in `lib/` (statuses,
  priorities, urgency, recurrence, weather, quick-add hints).
- **Dates and money** are still formatted for English (`date-fns` and `$`
  helpers in `lib/`), not for the chosen locale.
- **Messages Stax sends** (invite and sign-in emails, push notifications) are
  English: they go to a person whose language Stax doesn't know yet.
- **The assistant's own replies** (the scripted demo assistant, the fallback
  "I've drafted N tasks" line) and the default chat title are English.
- **Overrides:** sane-core's translation_overrides table reaches the API's
  messages, not the screens' files.
