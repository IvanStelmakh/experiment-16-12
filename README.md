# Education Format Experiment

About 30 students study the longread «Векторные пространства» on this platform, with step-by-step exercises and two AI assistants, while a control group takes the same topic as a lecture; the groups are compared outside the platform. Django + HTMX + PostgreSQL, OpenAI through the Responses API.

- `SPEC.md`: the specification and the build order.
- `CLAUDE.md`: working rules and commands.
- `content/`: the longread and its exercises (source of truth, imported into the database; from step 2).
- `course materials/`: the LaTeX source and PDF the content is made from (reference only).

## Local setup

Requirements: [uv](https://docs.astral.sh/uv/) and Docker (Docker Desktop on macOS).

```bash
cp .env.example .env              # then set SECRET_KEY (and OPENAI_API_KEY for the AI features)
uv sync                           # creates .venv with Python 3.12 and all dependencies
docker compose up -d --wait       # PostgreSQL 17 on localhost:5434
uv run python manage.py migrate
uv run python manage.py import_content content/
uv run python manage.py createsuperuser   # your admin account (Django admin at /admin/)
uv run python manage.py create_students 3 # a few student accounts to try it
uv run python manage.py runserver 8010
```

Open http://127.0.0.1:8010/. The style guide is at `/styleguide/` (staff only).

## Trying the exercises

Open [Section 1](http://127.0.0.1:8010/materials/1/) as a student. Read the theory and select «Перейти к упражнениям» at the bottom. Do this once per section. A bookmarked exercise opens after that step on your first visit and directly on later visits. «Введение» and «Заключение» are available at any time and do not count toward progress.

The [Section 1 file](content/problems/1.md), exercise buttons and links use the same numbering.

1. [Properties of operations](http://127.0.0.1:8010/materials/1/exercises/1/) has four parts. The third pairs equations with property numbers and shows a table of names after success or a solution reveal.
2. [Shifted addition](http://127.0.0.1:8010/materials/1/exercises/2/) begins with two calculations and a Да/Нет question graded together. The fourth part asks for a distributivity counterexample in five fields.
3. [Arithmetic mean](http://127.0.0.1:8010/materials/1/exercises/3/) starts with two numeric examples. AI grades explanations in parts 2, 4 and 6. Students can copy ⊕ beside the answer field. The server checks a counterexample in part 3 and two numbers in part 5. The conclusion appears when part 5 is complete.

[Section 2](http://127.0.0.1:8010/materials/2/exercises/1/) also accepts text, formulas and photos. Enter a proof with `$…$` to preview the math. Set `OPENAI_API_KEY` in the local `.env` and restart the server to grade proofs. The automated tests mock the client.

Each step allows three graded attempts. Incorrect and partially correct answers use one attempt each. A repeated answer within 30 seconds counts once. Invalid input and unavailable grading leave the counter unchanged. After the third unsuccessful attempt, the solution appears automatically. «Решение понятно» confirms understanding and unlocks the next step. A correct third answer still counts as independent work.

The browser saves drafts per student and step, excluding photos. Submitted work, including any photo, is stored in the course database. For free-form grading, the server sends the work and relevant course material to OpenAI with `store=false`. Students can open only their own submitted photos.

## Student accounts

`create_students N` creates `student01` … `studentNN` (N up to 99, so logins always have two digits) with random 8-character passwords, without characters that are easy to confuse (0/O, 1/l/I), and prints the new ones as CSV once all of them are created (a failed run creates none):

```bash
uv run python manage.py create_students 30 > students.csv
```

Hand the logins and passwords out and keep the file safe: passwords are not stored in clear anywhere and are printed only once. Running the command again with a larger N adds the missing accounts and leaves the existing ones alone. A forgotten password is reset in the Django admin. Students are identified by login only; no names or emails are stored.

After ten failed logins for one login from one address, logging in to it from that address is refused for 15 minutes. Behind the reverse proxy the address is the last entry of `X-Forwarded-For` (`TRUST_PROXY_HEADERS`).

## Commands

| Task | Command |
| --- | --- |
| Tests | `uv run pytest` |
| Tests including reader navigation, answering and solution confirmation (requires Chrome) | `uv run --with playwright pytest` |
| Lint and format | `uv run ruff check --fix . && uv run ruff format .` |
| Migrations | `uv run python manage.py makemigrations` then `uv run python manage.py migrate` |
| Student accounts | `uv run python manage.py create_students 30` |

## Environment variables

All configuration comes from environment variables (a local `.env` is read if present). `.env.example` lists them with comments.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | (required) | Django secret key |
| `DEBUG` | `false` | Debug mode; never on in production |
| `ALLOWED_HOSTS` | (empty) | Comma-separated host names (spaces are ignored) |
| `CSRF_TRUSTED_ORIGINS` | (empty) | Comma-separated origins with scheme (spaces are ignored) |
| `DATABASE_URL` | (required) | PostgreSQL URL, e.g. `postgres://efe:efe@localhost:5434/efe` |
| `DB_CONN_MAX_AGE` | `60` | Persistent database connections, seconds |
| `POSTGRES_PORT` | `5434` | Docker Compose: host port for PostgreSQL (bound to 127.0.0.1 only) |
| `TIME_ZONE` | `Europe/Moscow` | Time zone |
| `LOG_LEVEL` | `INFO` | Root log level |
| `OPENAI_API_KEY` | (empty) | OpenAI API key for the assistants and grading |
| `ASSISTANT_MODEL` | `gpt-6.1-terra` | Model of both assistants |
| `GRADER_MODEL` | `gpt-6.1-terra` | Model that grades free-form answers |
| `GRADER_RATES_USD` | Built-in [GPT-6.1 Terra rates](https://developers.openai.com/api/docs/models/gpt-6.1-terra) | Four comma-separated USD prices per million tokens for input, cache reads, cache writes and output. Set all four for another model. Grading stays disabled without known prices. |
| `ASSISTANT_DAILY_MESSAGES` | `100` | Assistant messages per student per day (both assistants) |
| `GRADING_DAILY_LIMIT` | `60` | Free-form answers graded per student per day |
| `AI_MONTHLY_BUDGET_USD` | `50` | Spending cap for all AI calls per month, USD |
| `SEED_PASSWORD` | (empty) | Password of the demo accounts (step 7); `demo` when empty and `DEBUG=true` |
| `SECURE_SSL_REDIRECT` | `false` | Redirect HTTP to HTTPS |
| `TRUST_PROXY_HEADERS` | `true` | Trust `X-Forwarded-Proto` and `X-Forwarded-For` from the reverse proxy (HTTPS, and the client address for the login lockout); `false` when nothing sits in front |
| `SECURE_HSTS_SECONDS` | `0` | HSTS max-age; 0 disables it |
| `SECURE_COOKIES` | `not DEBUG` | Session and CSRF cookies over HTTPS only |
| `WEB_CONCURRENCY` | `3` | gunicorn workers (Docker image) |
| `GUNICORN_THREADS` | `8` | Threads per worker; each streamed assistant reply holds one |
| `PORT` | `8000` | Port gunicorn listens on (Docker image) |
| `GUNICORN_TIMEOUT` | `120` | gunicorn worker timeout, seconds |

## Deployment

The `Dockerfile` builds the production image (uv, gunicorn with threaded workers, WhiteNoise for static files). On every deploy run `python manage.py migrate` as a release step (and, from step 2, `python manage.py import_content content/`). Create the admin once with `python manage.py createsuperuser`, then the students with `create_students`. `/healthz/` answers `ok` for the server's health check.

## Third-party assets

Vendored into `static/`, no CDNs: HTMX (`static/js/htmx.min.js`), KaTeX (`static/vendor/katex/`, MIT, see its `LICENSE` and `VERSION`), the Graphik fonts and the Central University logos (from the university design kit, via ai-edu-exp).

## Editing the home glossary

Edit [content/definitions.md](content/definitions.md). Use `#` for a topic and
`##` for each expandable entry, followed by its text and formulas from the longread.
The home page follows file order and numbers the topics automatically.
Run `uv run python manage.py import_content content/` to refresh it.

## Adding exercises

Edit `content/problems/1.md` for section 1 or `content/problems/2.md` for section 2.
The other sections follow the same layout. To add an exercise, append a block with
the next number, for example `## Упражнение 4. Название`. Separate blocks with
`---` on its own line. File order controls display order. The number in each heading
is used for links and saved progress. A section with no exercises has an
empty problem file. The answer formats and step structure are in [SPEC.md](SPEC.md#content).

For new questions use `### Пункт N. Title`. Existing `## Задача` and `### Шаг` headings still work.

Section 1 demonstrates an optional private `#### Критерий` for AI grading, labelled
numeric fields and a `#### Вывод` shown after completion. Changing a step's answer
type archives its old prompt and attempts and gives students a fresh set of attempts.

Apply the changes with `uv run python manage.py import_content content/`.
