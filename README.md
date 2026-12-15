# Education Format Experiment

Students read «Векторные пространства» and practise with step-by-step exercises. The pilot compares about 30 students using this format with a lecture group. The course team evaluates the two groups outside the app.

**Steps 1–4 are implemented.** Django, HTMX and PostgreSQL serve the reader and track progress. Structured answers are checked locally. OpenAI grades free-form answers and photos when configured. The section assistant is next for planning. The home assistant is a disabled preview until Step 6.

| Start here | What you will find |
| --- | --- |
| [Project handoff](SPEC.md#handoff) | Verified baseline, decisions, deferred Section 3 issue and next work |
| [AGENTS.md](AGENTS.md) | Working rules, code map and verification instructions for a fresh chat |
| [Specification](SPEC.md) | Student experience, exercise formats, study records and build order |
| [Course Markdown](content/) | Editable source for the database. The [original LaTeX and PDF](course%20materials/) are read-only references. |

## Local setup

Install [uv](https://docs.astral.sh/uv/) and Docker. Start Docker Desktop on macOS. Run commands from the repository root.

**First setup only.** Create the local configuration without overwriting an existing file. Set a private `SECRET_KEY` in `.env`. Set `OPENAI_API_KEY` there only if you want to test real free-form grading. Keep the key out of chat and source control.

```bash
cp -n .env.example .env
uv sync --locked
```

**Start the app.** Compose runs PostgreSQL 17 on `127.0.0.1:5434`. Django runs on the host. On a new setup, create a [student account](#student-accounts) after migrating. On a returning checkout, check [server health](http://127.0.0.1:8010/healthz/) before starting a second server. Apply migrations after schema changes and import again after editing Markdown.

```bash
docker compose up -d --wait
uv run python manage.py migrate
uv run python manage.py import_content content/
uv run python manage.py runserver 8010
```

Open the [home page](http://127.0.0.1:8010/) through Django. Opening a template directly shows its source. Use a student login to submit answers. An optional staff account created with `uv run python manage.py createsuperuser` can preview exercises, use the [style guide](http://127.0.0.1:8010/styleguide/) and manage accounts in [Django admin](http://127.0.0.1:8010/admin/).

## Browser smoke checks

1. On a fresh account, read «Контекст» and «Задача лонгрида». Select «Понятно» and reopen the text from «О лонгриде». Expand «Векторы» → «Аксиомы операций над векторами» in the glossary. All eight properties should appear without moving the other topic columns.
2. Follow a [direct exercise link](http://127.0.0.1:8010/materials/1/exercises/2/). On a first visit, read the lesson and select «Перейти к упражнениям». Exercise 2 should open. Switch exercises and use Back. The theory should stay in place.
3. Check at 375px, tablet width and 1024px or wider. Phones use a drawer, tablets start with the sidebar open and desktop shows both panes. On narrow screens each tab remembers its reading position.
4. On a test account, try three **different** incorrect answers to a numeric question. The solution should appear automatically on the third try. «Решение понятно» should unlock the next part. Reload to check progress. These submissions are saved.
5. Type a fraction or a proof using `$…$`. The preview should stay visible during edits, and a verdict should appear without moving the page. A real free-form submission can incur OpenAI charges. The automated suite uses mocked responses.

## Trying the exercises

Open [Section 1](http://127.0.0.1:8010/materials/1/) as a student. Read the theory and select «Перейти к упражнениям» at the bottom. Do this once per section. A bookmarked exercise opens after that step on your first visit and directly on later visits. «Введение» and «Заключение» are available at any time and do not count toward progress.

The [Section 1 file](content/problems/1.md), exercise buttons and links use the same numbering.

1. [Properties of operations](http://127.0.0.1:8010/materials/1/exercises/1/) has four parts. The third pairs equations with property numbers and shows a table of names after success or a solution reveal.
2. [Shifted addition](http://127.0.0.1:8010/materials/1/exercises/2/) begins with two calculations and a Да/Нет question graded together. The fourth part asks for a distributivity counterexample in five fields.
3. [Arithmetic mean](http://127.0.0.1:8010/materials/1/exercises/3/) starts with two numeric examples. AI grades explanations in parts 2, 4 and 6. Part 2 requires a justified equation connecting `x ⊕ y` and `y ⊕ x`. Students can copy ⊕ or type `[+]`. The server checks a counterexample in part 3 and two numbers in part 5. The conclusion appears when part 5 is complete.

[Section 2](http://127.0.0.1:8010/materials/2/exercises/1/) asks for four componentwise proofs of axioms 2, 5, 6 and 8. The numbers match the lesson and the home glossary. [Section 3](http://127.0.0.1:8010/materials/3/) has six vector-space exercises and one [deferred issue with revealed solutions](SPEC.md#deferred-review-finding). Restart the server after changing the local grading configuration.

Each step allows three graded attempts. Incorrect and partially correct answers use one attempt each. A repeated answer within 30 seconds counts once. Invalid input and unavailable grading leave the counter unchanged. After the third unsuccessful attempt, the solution appears automatically. «Решение понятно» confirms understanding and unlocks the next step. A correct third answer still counts as independent work.

The browser saves drafts per student and step, excluding photos. Submitted work, including any photo, is stored in the course database. For free-form grading, the server sends the work and relevant course material to OpenAI with `store=false`. Students can open only their own submitted photos.

## Student accounts

`student01` is the usual test login on the existing local setup. The owner keeps development credentials in an ignored `dev-logins.csv`. Do not overwrite that file. For a fresh database, run the following in a second terminal after migrations. The example creates three test accounts, restricts access to the output file and refuses to overwrite an existing one.

```bash
(
  umask 077
  set -C
  uv run python manage.py create_students 3 > "$HOME/experiment-16-12-logins.csv"
)
```

`create_students N` creates missing logins from `student01` through `studentNN`, up to 99. Use `30` for the planned cohort on its own database. The command generates random eight-character passwords and prints a CSV only for new accounts, after the transaction succeeds. Keep the file private and outside the build directory. Use a new filename for later batches. Existing passwords cannot be recovered from Django. Reset forgotten ones in the admin. Identify students by login alone.

After ten failed logins for one login from one address, logging in to it from that address is refused for 15 minutes. Behind the reverse proxy the address is the last entry of `X-Forwarded-For` (`TRUST_PROXY_HEADERS`).

## Commands

| Task | Command |
| --- | --- |
| System and model checks | `uv run python manage.py check` and `uv run python manage.py makemigrations --check --dry-run` |
| Tests without the optional browser dependency | `uv run pytest` |
| Full suite including reader navigation, answering and solution confirmation (requires Chrome) | `uv run --with playwright pytest` |
| Check lint and formatting | `uv run ruff check . && uv run ruff format --check .` |
| Lint and format | `uv run ruff check --fix . && uv run ruff format .` |
| Migrations | `uv run python manage.py makemigrations` then `uv run python manage.py migrate` |
| Refresh course content | `uv run python manage.py import_content content/` |

## Environment variables

All configuration comes from environment variables. Django reads a local `.env` if present. See [.env.example](.env.example) for development values. The defaults below describe the checked-in configuration. Verify model access and prices for the intended environment before enabling real calls.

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
| `OPENAI_API_KEY` | (empty) | Enables free-form grading when model rates and budget are configured |
| `ASSISTANT_MODEL` | `gpt-6.1-terra` | Reserved for Steps 5 and 6 |
| `GRADER_MODEL` | `gpt-6.1-terra` | Model that grades free-form answers |
| `GRADER_RATES_USD` | [Built-in rates](apps/ai/usage.py) | Four comma-separated USD prices per million tokens for input, cache reads, cache writes and output. Set all four for another model. Grading stays disabled without known prices. |
| `ASSISTANT_DAILY_MESSAGES` | `100` | Planned combined limit for both assistants per student per day |
| `GRADING_DAILY_LIMIT` | `60` | Free-form answers graded per student per day |
| `AI_MONTHLY_BUDGET_USD` | `50` | Spending cap for all AI calls per month, USD |
| `SEED_PASSWORD` | (empty) | Reserved for demo seeding in Step 7 |
| `SECURE_SSL_REDIRECT` | `false` | Redirect HTTP to HTTPS |
| `TRUST_PROXY_HEADERS` | `true` | Trust `X-Forwarded-Proto` and `X-Forwarded-For` from the reverse proxy (HTTPS, and the client address for the login lockout); `false` when nothing sits in front |
| `SECURE_HSTS_SECONDS` | `0` | HSTS max-age; 0 disables it |
| `SECURE_COOKIES` | `not DEBUG` | Session and CSRF cookies over HTTPS only |
| `WEB_CONCURRENCY` | `3` | gunicorn workers (Docker image) |
| `GUNICORN_THREADS` | `8` | Threads per worker; each streamed assistant reply holds one |
| `PORT` | `8000` | Port gunicorn listens on (Docker image) |
| `GUNICORN_TIMEOUT` | `120` | gunicorn worker timeout, seconds |

## Deployment

The [Dockerfile](Dockerfile) builds the production image with Gunicorn and WhiteNoise. Use a clean build context. The image copies the working directory, and [.dockerignore](.dockerignore) currently excludes `.env` but omits the login CSV patterns in [.gitignore](.gitignore). Keep local credentials and study exports outside the build context.

On each deploy run `python manage.py migrate` followed by `python manage.py import_content content/` inside the image. Its virtual environment is already on `PATH`. Provision accounts once. The health endpoint `/healthz/` returns `ok`. The course owner handles deployment. The `seed_demo` and `export_data` commands are planned for Step 7.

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
