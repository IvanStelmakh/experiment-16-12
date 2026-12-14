# CLAUDE.md

Education Format Experiment (prototype): about 30 students study the longread «Векторные пространства» with exercises and two AI assistants, while a control group takes a lecture; the comparison happens outside the platform. Django + HTMX + PostgreSQL, OpenAI through the Responses API.

- **SPEC.md** is the full specification. Its build order is the plan.
- **content/** holds the longread and its exercises; its formats are in SPEC.md → "Content".
- **course materials/** holds the source (`materials.tex`, `materials.pdf`): read-only reference, not used by the app.
- **../ai-edu-exp** is the sibling project many pieces are copied from (SPEC.md → "What is copied from ai-edu-exp"). Copy, adapt and trim; never link to it or import from it.

## Workflow

- **Read SPEC.md before each new step** of the build order, and re-read the sections the step touches.
- If something in SPEC.md is unclear or contradictory, ask before writing code. Show a plan for each step and wait for approval.
- Decisions the user makes during a step that change the spec go into SPEC.md in the same step, so the spec always matches the code. Tick off each step in the build order when the user confirms it.
- The user reviews by trying things in the browser: keep the dev server running and the demo data seeded, and give the demo logins.
- **Never commit or push without the user's explicit approval.** When a step is done, with tests and lint passing, leave the changes uncommitted and summarise them for review. One commit per completed step.

## Environment: uv

Everything Python goes through **uv**:

- The project's virtual environment is `.venv`, managed by uv (`uv sync`). Never install anything globally, never call `pip`, never call a bare `python`: always `uv run …`.
- Python is pinned in `.python-version` (3.12); dependencies live in `pyproject.toml` and `uv.lock` (commit both, never `.venv`).
- Add dependencies with `uv add <pkg>` / `uv add --dev <pkg>`; one-off tools with `uv run --with <pkg> …`.

## Commands

Set up in step 1; keep this list current.

- Start PostgreSQL (localhost:5434, Docker Desktop must be running): `docker compose up -d --wait`
- Dev server (port 8010, so it doesn't clash with ai-edu-exp on 8000): `uv run python manage.py runserver 8010`, or the `django` configuration in `.claude/launch.json`
- Tests: `uv run pytest` (one file: `uv run pytest tests/test_x.py`, one test: `-k name`)
- Lint and format: `uv run ruff check --fix . && uv run ruff format .`
- Migrations: `uv run python manage.py makemigrations` then `uv run python manage.py migrate`. Committed migrations are never edited.
- Student accounts: `uv run python manage.py create_students 30` (prints `login,password` CSV; existing accounts are left alone)
- Import content (step 2): `uv run python manage.py import_content content/`
- Demo data (step 7): `uv run python manage.py seed_demo`
- Export for analysis (step 7): `uv run python manage.py export_data <folder>`

Before committing: `uv run ruff check . && uv run ruff format --check . && uv run pytest`.

**Never cut pytest output to the summary** (no `tail`, no `-q` piping): ai-edu-exp had a flaky test whose details were lost that way. When anything fails, report the test name and the error to the user before rerunning.

## Content

- `content/` is the source of truth; the database is filled from it by `import_content` only. Content is not edited in the Django admin.
- Don't change content to make code work. If a file doesn't parse or the import reports a problem, report it to the user, quoting the file and line.
- Section texts are the longread word for word; never reword, shorten or "fix" them. Problem statements and solutions come from the longread's worked examples; point out mistakes, don't silently correct them.
- Math is LaTeX inside markdown, rendered with KaTeX in the browser. Keep `$…$` / `$$…$$` intact through markdown rendering and sanitising.
- Render content markdown only with the `markdown` template filter; render text written by students or the AI with `user_markdown` (no images, ids or classes, not cached). Put the result inside a `[data-math]` element so KaTeX renders it.

## Language rules

- The interface is **Russian**, and student-facing copy addresses the user as «ты». Strings go directly in templates and Python (no translation files).
- Code, identifiers, comments, commit messages and docs are in **English**.
- Dates and numbers in the Russian format (14.12.2026, decimal comma).

## Design

- The design kit is copied from ai-edu-exp: `static/css/tokens.css`, the generic parts of `static/css/base.css`, the Graphik fonts, the ЦУ logos.
- All colours, fonts, spacing and radii are CSS variables in `tokens.css`; components use only these variables. Add every new component to the style guide page (`/styleguide/`).
- Layouts are mobile-first and must work at 375px without horizontal scrolling.
- Everything is self-hosted: HTMX, KaTeX and fonts are vendored into `static/`. No CDNs.

## AI

- The OpenAI Responses API through the official OpenAI Python SDK. The API key (`OPENAI_API_KEY`), model names and limits come from environment variables.
- `.env` holds local secrets and is never committed; every variable is listed in `.env.example` and the README.
- Tests never call the real API: mock the client.
- The section assistant gives hints, not answers, on unsolved exercises. The general assistant never sees the exercises' answers or solutions.
- Store every conversation and grading call, with tokens and cost: the experiment's analysis depends on it.

## Privacy

- Students are identified only by generated logins (`student01` …). Don't add fields for names or emails, and keep exports keyed by login.

## Conventions

- Configuration only through environment variables (django-environ).
- Apps live in `apps/<name>/` with `name = "apps.<name>"`.
- Server-rendered templates with HTMX; partials for HTMX swaps go in `templates/<app>/partials/`.
- Tests: pytest + pytest-django in `tests/`. Every feature gets tests, including `import_content` against the real `content/` folder.
