# Agent guide for Education Format Experiment

This Django app teaches «Векторные пространства» to about 30 students through a Russian longread and practice exercises. The course team compares them with a lecture group outside the app. There is no exam, teacher dashboard or custom content editor in the pilot.

## Start here

1. In a new chat, read the [handoff](SPEC.md#handoff), [next work](SPEC.md#next-work) and [build order](SPEC.md#build-order). The handoff records the last verified state. Check it against the current checkout and the user's latest request.
2. Check `git status --short --branch` and `git log -3 --oneline` in this checkout. The default branch is `main` in [IvanStelmakh/experiment-16-12](https://github.com/IvanStelmakh/experiment-16-12). Preserve local edits, especially changes the author has made in `content/problems/` since the last import.
3. Use [README.md](README.md) for setup and smoke tests. Read [SPEC.md](SPEC.md) before a new build step and revisit the relevant sections for smaller changes. For a new step, propose a plan and wait for approval. Surface unresolved conflicts before coding. Continue already approved work without repeating the approval process.
4. Keep decisions and status in the spec during the same change. Mark a step complete when the user confirms it. Keep this guide focused on working practices. Update the README and `.env.example` when setup or configuration changes.
5. Run checks, summarise changes and leave them uncommitted for review. Commit or push only on explicit request. Aim for one commit per completed step.

**Deferred by the user.** Step 4 review finding 1 concerned an earlier version of Section 3. Keep the [safeguard for «Вывод» questions](SPEC.md#deferred-review-finding) and leave the authored solutions alone until the user reopens the issue. Findings 2–4 were fixed in `2a088a4`.

## Run locally

Use `uv` for all local Python work. Python 3.12 is pinned in `.python-version`. Use `uv sync` for `.venv`, `uv add` or `uv add --dev` for dependencies, and `uv run --with <package>` for one-off tools. Keep `pyproject.toml` and `uv.lock` together. Never use global installs, `pip` or bare `python`.

Check [health](http://127.0.0.1:8010/healthz/) before starting another server. On a new machine follow [local setup](README.md#local-setup). On a configured checkout, use the commands below as needed.

```bash
docker compose up -d --wait
uv run python manage.py migrate
uv run python manage.py import_content content/
uv run python manage.py runserver 8010
```

- Docker Compose runs PostgreSQL 17 on `127.0.0.1:5434`. Django runs on the host. Apply migrations before imports and repeat the import after **any** course Markdown edit. Avoid importing over a different database when switching environments.
- Leave the development server available for browser review. Share live Django URLs such as [home](http://127.0.0.1:8010/), [Section 1, exercise 3](http://127.0.0.1:8010/materials/1/exercises/3/) or [Section 3](http://127.0.0.1:8010/materials/3/). Opening a template file displays raw Django markup.
- Use a student login for the real exercise flow. Staff can preview the material and [style guide](http://127.0.0.1:8010/styleguide/) but cannot submit answers. `student01` is the usual local test account. See [student accounts](README.md#student-accounts) for generation and recovery. Keep credentials, `.env`, student photos, answers and exports out of commits, screenshots and logs.
- Reset progress only when requested, scoped to the intended students and database. A full fresh start covers `IntroAcknowledgement`, `SectionProgress`, `Attempt` and `SolutionView`. An exercise-only reset leaves the introduction acknowledgement in place. Preserve accounts, page views, conversations and AI usage. Browser drafts are separate. The previous pre-pilot reset was a one-time action.

## Where to work

| Area | Start with |
| --- | --- |
| Routes, settings, login | `config/urls.py`, `config/settings.py`, `apps/accounts/` |
| Course files and imports | `apps/content/parsing.py`, `importing.py`, `models.py`, `rendering.py` |
| Reader, views and completion | `apps/learning/views.py`, `progress.py`, `models.py` |
| Submissions and local checking | `apps/learning/answers.py`, `checking.py`, `apps/content/numbers.py` |
| OpenAI grading and accounting | `apps/ai/grading.py`, `usage.py`, `models.py` |
| Assistant context, streaming and panels | `apps/ai/context.py`, `assistant.py`, `views.py`, `templates/ai/partials/`, `static/js/assistant.js` |
| Pages and HTMX fragments | `templates/core/`, `templates/learning/partials/`, `static/js/home.js`, `reader.js`, `answers.js`, `app.js` |
| University design kit | `static/css/tokens.css`, `static/css/base.css`, `apps/styleguide/` |

Use `apps/<name>/` with `name = "apps.<name>"` for Django apps. Keep HTMX fragments in `templates/<app>/partials/`. The sibling `../ai-edu-exp` is reference material. Copy, adapt and trim useful patterns as described in the spec. Never link to the sibling or import it at runtime.

## Editing the course

- [Content formats](SPEC.md#content) define the source of truth in `content/`. Use `import_content` to update the database. Admin content is read-only. Keep `course materials/materials.tex` and `materials.pdf` as read-only references. Preserve the wording of `content/1.md` through `4.md`. Flag source mistakes and report parser errors or warnings with file and line. Never change course text to work around a parser failure.
- Edit the shared introduction in `content/intro.md` and the grouped glossary in `content/definitions.md` (`# Topic`, `## Entry`). Keep the eight vector properties aligned with Section 2. The dot product stays in the lesson.
- Edit exercises in `content/problems/<section>.md`. Use `## Упражнение N. Title`, `### Пункт N. Title` and `---` between exercises. Older `Задача` and `Шаг` headings still parse. Follow [Section 1](content/problems/1.md) for mixed answer formats and [Section 2](content/problems/2.md) for proofs.
- File order determines display order. Preserve existing numbers for URLs and progress. When prepending a warm-up, shift the previous step numbers only and keep every other field identical. Changing answer type retires the old step and retains its history. Reusing the same number and answer type can attach old attempts to a replacement question. Removing items can delete linked attempts. See [import rules](SPEC.md#content-import) before restructuring content.
- Keep `Критерий` private to the grader. Show `Вывод` only after completion. Check full pages **and** HTMX responses for future prompts, correct choices, solutions and private criteria.

## Behaviour to preserve

- Write student-facing copy in Russian using «ты» in Python and templates. Use Russian dates and decimal commas. Write code, identifiers, comments, documentation and commit messages in English.
- Use the existing ЦУ tokens for colours, type, spacing and radii. Add new components to the style guide. Self-host Graphik, logos, HTMX and KaTeX. No CDNs. Keep the header aligned across screens, home content capped at 1200px and materials full width.
- Use `markdown` for trusted course text and `user_markdown` for student or AI text. The latter strips images, IDs and classes and bypasses the cache. Preserve `$…$` and `$$…$$` inside `[data-math]`. Short formulas must not acquire scrollbars. Wide formulas and tables scroll locally.
- «Понятно» only folds the home description into «О лонгриде». «Введение» and «Заключение» remain neutral. Only sections with exercises count. Gate practice on «Перейти к упражнениям» once per student and lesson. Preserve bookmarked exercises and enforce the gate server-side.
- Preserve both scroll positions, browser history and the mounted theory pane when swapping `#practice`. Keep the preview visible during edits. Hold the reading position through feedback and confirmation. Ignore stale navigation, preview and grading responses. Save exercise drafts per student and step.
- Keep written answers and chats text only. Put compact ⊕, ⊙, α and β copy buttons below text areas. Accept final numeric values in student fields. Keep the richer grammar for reference answers and reject grouped targets that cannot be entered exactly.
- Use `student_steps` for state. Allow one graded attempt for standalone single-choice questions and three for all other parts, including calculations with a choice. A correct final attempt is independent. A final unsuccessful attempt reveals the solution. Keep all options visible after grading ends. Only «Решение понятно» completes an assisted step. Keep reveal and confirmation times separate. Invalid input, duplicate submissions within 30 seconds and grader outages cost no attempt.
- Record only successful student views. Distinguish automatic and deliberate views. Render inside the progress transaction, including `submission` and `confirmation`. Keep remote calls outside database transactions. A failed render rolls back progress while `billable_result` retains the cost.

## AI and study data

- Use the official OpenAI Python SDK and Responses API with `store=False`. Both chats share `ASSISTANT_MODEL` and a daily limit. Grading has its own `GRADER_MODEL` and limit. Reserve against the shared monthly budget before each provider request. Match rates to the configured model and count billable calls even when the response is unusable. Mock the provider in tests.
- Follow the [assistant requirements](SPEC.md#ai-assistants). Keep future prompts, private criteria and unrevealed answers for unsolved work out of assistant input. The general assistant receives only longread content and its own conversation. Preserve separate histories, the study notice and usage records.
- Keep the single section launcher and movable panel. Recover streamed replies without resubmitting questions. Match drafts by student, conversation and submission ID. A newer message from another tab must leave this tab's draft intact. Test disconnects, manual retry and two-tab recovery.
- Identify students by generated login only. Keep names and emails out of the study data. Key future exports by login. Never send a login to the grader.

## Verify before handoff

```bash
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run ruff check .
uv run ruff format --check .
uv run --with playwright pytest
git diff --check
```

- Add pytest and pytest-django coverage in `tests/` for each feature. Test imports against the real `content/` as well as edited copies. Use `uv run pytest tests/test_answers.py -k failed_render` for a focused run. `uv run pytest` skips the browser module when Playwright is absent. The full command above requires Chrome and includes `tests/test_reader_browser.py`.
- Keep full pytest output. Do not pipe it through `tail` or use quiet output. Report a failing test's name and error to the user before rerunning it.
- For UI changes check 375px, tablet and desktop layouts including the 1024px split. See the [smoke checks](README.md#browser-smoke-checks). For schema changes generate a new migration with `uv run python manage.py makemigrations` and apply it locally. Never edit committed migrations.
