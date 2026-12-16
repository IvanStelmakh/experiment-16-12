# Education Format Experiment — Specification

Updated 16 December 2026 · Steps 1–6 implemented on `main` · Step 7 awaits a plan and approval

## Handoff

**Start here in a new chat.** Read [AGENTS.md](AGENTS.md), check the working tree and recent commits, then follow the user's current request. The [build order](#build-order) and [next work](#next-work) describe the remaining pilot work.

The app teaches «Векторные пространства» to a planned cohort of about 30 students. The course team compares outcomes with a lecture group outside the app. At handoff the local database was for testing and the pilot had no live students.

| Area | Decisions to preserve |
| --- | --- |
| Reader | Students open practice once per section with «Перейти к упражнениям». Respect exercise bookmarks and both scroll positions. «Введение» and «Заключение» are ungraded. |
| Exercises | 11 exercises with 51 parts. Section 1 has 3 exercises and 14 parts. Section 2 has a quiz and proofs with 7 parts in total. Section 3 has 6 exercises and 30 parts. Section 4 is the conclusion. |
| Answers | Written work is text only. Keep the four small copy buttons below text areas. Accept final numeric values and validate exact grouped answers at import. Allow one attempt for standalone single-choice questions and three for all other parts. Invalid input costs no attempt. After the last unsuccessful attempt, require «Решение понятно». |
| Assistants | The home chat sees only the longread and its own history. The section chat gives hints on unsolved work. Keep one bottom-right launcher and a movable bottom-left window on larger screens. Use full screen on phones. |
| Recovery | Keep separate histories. Use submission IDs to recover replies after navigation and protect drafts in other tabs. Retry failed questions only on a deliberate send. |

**Course revision on 16 December.** Sections 1–3 and the home glossary follow the revised Overleaf source. Axioms 3 and 4 use $e$ for the additive identity. Section 2 explains why $\mathbf{e} = \mathbf{0}$ for ordinary vector addition. The exercises are unchanged.

**Local verification on 16 December.** The [health endpoint](http://127.0.0.1:8010/healthz/) returned `ok`. Applying `content.0006_align_matrix_steps` to the updated local course preserved all 51 part IDs and saved progress. A separate upgrade from the five-part matrix exercise in `64e193a` preserved attempts and confirmations on their original questions. The full suite passed 255 tests with five expected failures, including coverage of the first solution reveal on tab switches and split screens. The earlier exercise reset was a one-time action. Check [import rules](#content-import) before restructuring exercises.

**OpenAI.** Local settings and the latest usage record for each of the two assistants and the grader show `gpt-6.1-terra`. All three use low reasoning effort and `store=False`. Chat shares a limit of 100 billable calls per student per day, grading has 60, and the total monthly budget is USD 50. These are configurable local values. See [settings](README.md#environment-variables) and [AI safeguards](#ai-assistants).

**Checks.** All 213 original tests passed, including WebKit math rendering and two-tab recovery. The glossary and lesson tables matched in Chrome at 375, 820, 1024 and 1440px. Django checks, migration checks, Ruff and `git diff --check -- content SPEC.md` passed. The suite uses a mocked provider.

**Pilot rehearsal on 16 December.** See the [student pilot test report](PILOT_TEST_REPORT.md) for the live OpenAI evaluation, two 30-student load runs and classroom workarounds. Both full-course journeys finished. Of the original six browser issues, the landscape launcher overlap and return after sign-in are fixed. Five strict expected failures cover the four remaining issues. Before the prompt change, home chat supplied full solutions for seven of 15 unlabeled tasks in paired conversations and one of 50 unlabeled tasks in fresh chats. The grader accepted all five written solutions tested.

**Assistant prompt revision.** The server now selects theory-only instructions for home, lessons before practice and the conclusion. In live testing the revised home prompt redirected all 15 unlabeled follow-ups and the previously solved fresh-chat case. It answered all 15 opening theory questions. These are sample results. Independent completion means the student answered correctly before an automatic solution reveal. This cannot establish authorship.

**Review after grading.** Each independently solved part offers the course author's worked solution under «Разбор решения». Reading it is optional and has no effect on credit or study records. Once a choice question closes, all options remain visible with the student's final selection and the correct options marked.

**Choice verification on 16 December.** Both full-course walkthroughs passed with the new limits. Chrome and WebKit kept the options visible at 375, 820, 1024 and 1440px. A stale second tab could not replace a single-choice answer. The full suite passed 243 tests with the five previously recorded expected failures.

### Deferred review finding

**Step 4 finding 1 remains deferred by user request.** In the original Section 3, three worked solutions stated the verdict of the next «Вывод» question. A student could read that verdict after three unsuccessful attempts, before seeing the question.

The [revised exercises](content/problems/3.md) ask for the conclusion in part 6 of exercises 1 and 2 and part 3 of exercise 5. The preceding solutions now show a calculation, explain inherited properties or give a counterexample. Leave the authored text unchanged unless the user reopens this issue. If reopened, check the current solutions in both full pages and HTMX responses before and after confirmation.

The section assistant still withholds the worked solution immediately preceding each «Вывод» question until the student solves that question or sees its solution. The reader keeps its usual reveal and confirmation rules.

**Findings 2–4 were resolved in Step 4.** Removing unfinished work rechecks completion for each student. A failed result render preserves the turn, reveal and confirmation state while retaining billable AI usage. The original image validation was superseded when the user disabled uploads. The regression tests are in [test_answers.py](tests/test_answers.py).

### Next work

**Step 7 is the next planned build step.** If the user wants to proceed, propose a plan and wait for approval before implementation. Continue requested fixes to existing features independently.

1. Plan [CSV exports](#recording-for-the-experiment) keyed by generated login. Include page views, attempts, messages and AI usage. Decide where to put solution reveal and confirmation times so analysis can distinguish them.
2. Plan [demo seeding](#deployment) with a fresh account and a partially completed account. Use synthetic work and conversations without calling OpenAI.
3. Check the Docker build context for credentials and exports, streaming through the reverse proxy, model rates and pilot limits. See [deployment notes](README.md#deployment).
4. Run the [student smoke checks](README.md#browser-smoke-checks), including mobile layouts. Evaluate section hints, home redirection and grading on representative proofs before a small trial.

## Overview

The planned experiment compares two groups. About 30 students study one longread with exercises and two AI assistants. A control group takes the same topic as a lecture. The course team compares the groups **outside the platform** using its own test. The app delivers the learning experience and records activity for analysis.

The topic is «Векторные пространства»: one longread (`course materials/materials.tex`, compiled as `materials.pdf`) that moves from real numbers to $n$-dimensional vectors to abstract vector spaces.

The student journey:

1. **Main screen («Главная»).** Students read **Контекст** and **Задача лонгрида**, check their progress, review definitions by topic and resume the course with «К материалам». The general assistant sits between the introduction and the glossary.
2. **Materials screen («Материалы»).** Students can choose «Введение», any lesson or «Заключение». Each lesson starts with theory. After students open the exercises, they practise alongside the theory on desktop or switch tabs without losing their place on smaller screens. The **section assistant** offers hints on the current material.

Guiding principles:

1. **Simple.** Two screens, no exam, no skills, no levels, no teacher view. Analysis happens on exported data.
2. **Practice only.** Each student has one graded attempt on a standalone single-choice question and up to three on other steps. After exhausting the attempts the student reads the solution and confirms understanding. Exercises carry no exam grade.
3. **AI provider.** Free-form grading and both assistants use the OpenAI Responses API.
4. **Guided practice.** On an unsolved exercise the section assistant should give hints and ask questions. The general assistant should direct exercise questions to the relevant section.
5. **Content lives in markdown files.** The files in `content/` are the source of truth; the database is filled from them by `import_content`.
6. **Study records.** Record page views, graded attempts, solution reveals, confirmations, conversations and AI usage with times.

### Glossary: code terms and interface names

| Term in this spec and in code | Interface (Russian) |
| --- | --- |
| Main screen | Главная |
| Section (`Section`): one portion of the longread | Раздел |
| Definition (`Definition`): a key definition on the main screen | Ключевые определения |
| Problem (`Problem`), an exercise belonging to a section | Упражнение |
| Step (`ProblemStep`), a prompt and answer that unlock when the previous step is complete | Пункт |
| General assistant | Спроси ИИ (on the main screen) |
| Section assistant | Спроси ИИ (on a section's pages) |

## Roles

| Role | Who | Can do |
| --- | --- | --- |
| Student | One of the ~30 students of the experimental group | Read, solve exercises and use both assistants. |
| Admin | The developer / course team | Manage accounts, inspect read-only content and preview the course. Data export is planned for Step 7. |

Accounts are login + password pairs, generated by a management command and handed out to students; there is no self-registration. Logins are short and neutral (`student01` … `student30`), so the exported data needs no personal details. After ten failed logins for one login from one address, logging in to it from that address is refused for 15 minutes («Слишком много неудачных попыток…»). Behind the reverse proxy the address is the one the proxy reports.

## Content

All content lives in `content/`, in Russian, markdown with LaTeX formulas (rendered with KaTeX). It is produced from `course materials/materials.tex` in step 2 and is then the source of truth.

```
content/
  intro.md          the longread's title and opening box (Контекст, Задача лонгрида)
  definitions.md    the key definitions shown on the main screen
  1.md … 4.md       one file per section: the section's text
  problems/
    1.md … 4.md     exercises for each section, with a matching раздел: N line
  img/              figures (SVG), converted from the TikZ pictures
```

### Intro (`intro.md`)

`# Title` («Векторные пространства»), then the opening box from the longread: **Контекст** and **Задача лонгрида**, word for word.

### Definitions (`definitions.md`)

Use `# Topic` for each group, then one `## Name` per expandable entry followed by its text (Markdown with LaTeX). Both topics and entries appear in file order. Each topic needs at least one entry. Older files containing only `## Name` entries still produce a single untitled list.

The glossary groups selected longread excerpts by topic. Keep the text and tables in each excerpt identical to the lesson.

1. **Действительные числа** — the number line definition and the eight properties of addition and multiplication used in section 1.
2. **Векторы** — n-мерный вектор, ℝⁿ, сумма векторов, произведение вектора на скаляр, нулевой вектор, аксиомы операций над векторами. Use the eight numbered properties of addition and scalar multiplication from section 2. The dot product stays in the closing comment of that lesson only.
3. **Векторные пространства** — the definition with all eight axioms and the three-step algorithm from section 3, including when to stop.

### Sections (`1.md` … `4.md`)

- `# Section title` followed by the longread's text, word for word, converted from LaTeX. Subsections (`\subsection`, `\paragraph`) are `##` / `###`.
- The four sections: 1 Действительные числа, 2 n-мерные векторы, 3 Векторные пространства, 4 Заключение (no exercises).
- Definitions, examples and notes are blockquotes that start with a bold label (`> **Определение 3.**`, `> **Пример 2.**`, `> **Замечание.**`), styled as callouts; definitions are highlighted.
- Tables are markdown tables; figures are `![](img/…)` with an italic caption line `*Рисунок N. …*`.
- Coloured text in the LaTeX (`\colora{…}`, `\textcolor`) becomes bold, unless the colour carries meaning (then a note to the user before deciding).
- **Splitting examples from exercises.** In the LaTeX, the exercises are worked examples (`Ex`) with their solutions. The worked examples that become exercises leave the section text; their solutions go to the corresponding file in `content/problems/`, cut into **steps** that follow the solution's own course, so the student solves the problem bit by bit instead of facing it whole. Some examples stay in the text, so students see the method before trying it. The split and the steps are proposed in step 2 and approved by the user before the import. The approved split:
  - Section 1 has three exercises. The Markdown headings, navigation buttons and exercise URLs all use 1, 2 and 3 in that order.
    1. **Properties of operations** (four parts). Identify properties of addition, match multiplication identities with the numbered axioms for operations on real numbers, and identify a counterexample to commutativity. After a successful match or a solution reveal, show the four equations with property numbers 7, 8, 5 and 6 and their names in a compact table.
    2. **Shifted addition** (four parts). For $x\oplus y=x+y+1$, compute both parenthesizations using 2, 3 and 4, then choose whether that one example proves associativity. Both values are 11 and the choice is «Нет». Find the neutral element, select the opposite of 5 and give a five-field counterexample to distributivity.
    3. **Arithmetic mean** uses the operation $x \oplus y = \frac{x+y}{2}$ in six steps. First, evaluate $6 \oplus 10$ and $(-3) \oplus 4$ in two fields checked together. Second, prove commutativity with an equation connecting $x\oplus y$ and $y\oplus x$. Justify it by citing commutativity of ordinary addition or showing the intermediate equalities. Accept [+] for ⊕. Naming the property alone or writing only $x+y=y+x$ earns partial credit. Third, read the associativity axiom and enter a counterexample with three numbers and both computed sides. Fourth, justify whether zero is neutral. Fifth, find the values that leave 5 and 7 unchanged separately. After completion, show why those values rule out a common neutral element. Sixth, explain whether an opposite element can be defined. AI grades steps 2, 4 and 6. Steps 4 and 6 need a reason.
  - Section 2 opens with a five-question quiz on dimension, valid operations, scalar results, componentwise addition and circular reasoning. After completion, students see a componentwise proof of commutativity. The quiz is exercise 1 and the two proofs form exercise 2. Each part names an axiom by its number in the lesson and glossary (2 and 8) and shows the identity. Students compare the corresponding components for an arbitrary index and identify the property of real numbers that justifies the equality.
  - Section 3 uses post-completion «Вывод» notes at algorithm transitions. Exercise 2, part 5 covers axioms 1, 2, 5, 7 and 8 together and leaves the final verdict to part 6. Exercise 4 joins steps 2 and 3, exercise 5 leaves the stopping decision to the student, and exercise 6 establishes step 1 in the statement. Section 3 keeps the worked interval example and six exercises with 6, 6, 6, 5, 3 and 4 parts. Students check squared scalar multiplication, prove closure on a line, transfer operations between matrices and vectors, construct a coefficient representation for polynomials, disprove closure for exact quadratics and investigate shifted arithmetic. Exercise 3 uses the original matrix definitions and checks both operations in part 2. Part 5 compares addition in both representations. Part 6 illustrates scalar multiplication and asks students to choose why the remaining axioms transfer. The post-completion explanation demonstrates the argument using commutativity. Exercise 4, part 2 asks for all three coefficients of the sum and why cancellation of the quadratic term preserves membership. Exercise 4, part 4 recalls the matrix correspondence and asks students to construct their own reversible coefficient representation in any consistent order. The final advanced part uses an invertible change of coordinates. It follows the usual completion rules.
  - The course team may add more problems later; the format allows it.

### Problems (`problems/1.md` … `problems/4.md`)

Each section has an editable Markdown file. Put problems in display order, separated by `---`. A section without exercises has an empty file. To add exercises, append or insert blocks with unused positive numbers in that section, then rerun the import. Keep existing problem and step numbers stable to preserve progress.

```
## Упражнение 3. Проверка аксиом

раздел: 3

### Условие
Рассмотрим множество $V=\mathbb{R}$, на котором сложение стандартное,
а умножение на скаляр задаётся операцией $\alpha\odot x=\alpha^2x$.
Проверь по шагам, является ли $V$ векторным пространством.

### Пункт 1. Операции сложения и умножения
Выводят ли операции сложения и умножения на скаляр за пределы $V$?

#### Ответ
тип: выбор
- [ ] выводят
- [x] не выводят

#### Решение
По определению в результате получается число.

### Пункт 2. Проверь аксиому 8
Выполняется ли $(\alpha+\beta)\odot x=\alpha\odot x+\beta\odot x$? Обоснуй.

#### Ответ
тип: развёрнутый
Не выполняется: при $\alpha=\beta=1$, $x=3$ получаем $12 \ne 6$.

#### Решение
...

### Пункт 3. Вывод
...
```

- **Exercise headings** use `## Упражнение N` with an optional short title after a period for the editor. The importer also accepts `## Задача N`. The number identifies the exercise in URLs and progress records. The `раздел: N` line must match the section number in the filename. Problems are shown in file order.
- **One answer or steps.** A problem has either one `### Ответ` (with `### Решение`) or steps `### Пункт 1. Title`, `### Пункт 2. Title`, … numbered in order. The importer also accepts the existing `### Шаг N. Title` spelling. The student sees «Пункт N из M» in either case. Each step has its own prompt (markdown with LaTeX), `#### Ответ` and `#### Решение`. A new step appears when the previous one is complete. Earlier steps stay visible with the student's answers and any revealed solutions. A problem with one answer has the same attempt limit as a single step.
- **Answer types** (as in ai-edu-exp, without the vector board):
  - `тип: число`: checked automatically. Reference answers use a restricted subset of SymPy syntax with real numbers, arithmetic and powers, `pi`, `sqrt`, `Rational`, `sin`, `cos` and `tan`. Write reference decimals with a point. Examples include `23/14`, `sqrt(61)` and `Rational(1, 2)`.
  - `тип: вектор`: components separated by «;» (`(8; 4)`); checked automatically.
  - `тип: числа` supplies two or more labelled fields, each written as `- label | number` on its own line. Labels support inline math. Use the same reference grammar as for a single number. For both grouped formats, import stops at the offending file and line if a reference cannot simplify to an exact integer, decimal or reduced fraction that fits the 200-character field. For matching properties, write every row as `- equation | positive integer | property name`. Withhold the mapping until a correct answer or solution reveal. In narrow panes show the number and name below each equation.
  - `тип: числа и выбор` combines numeric fields with a single choice. After the numeric rows add `? question` and at least two checklist options, exactly one checked. The fields and choice form one attempt. Require all values and a selection before grading, and give partial credit for a partially correct answer.
  - `тип: контрпример для среднего` supplies five fields for $x,y,z$, the left side and the right side. The reference is an example in Markdown for the solution reveal. Accept any real triple whose two computed sides $(x+y+2z)/4$ and $(2x+y+z)/4$ match the submitted values and differ from each other.
  - `тип: контрпример для дистрибутивности` asks for $\alpha,x,y$ and both sides of the distributive law for $x\oplus y=x+y+1$. Check the exact values $\alpha(x+y+1)$ and $\alpha x+\alpha y+1$ locally and require them to differ. The example in the Markdown appears only on a solution reveal.
  - `тип: выбор`: options as a checklist, the correct ones ticked; checked automatically.
  - `тип: развёрнутый`: explanations and proofs; graded by the AI against the reference answer and the solution. A short reference answer follows the type line.
- An optional **`Критерий`** between `Ответ` and `Решение` sets the standard for a sufficient free-form answer on that step. Only the grader receives it. Never render it, even on a solution reveal.
- **`Решение`** supplies the worked solution for the grader and section assistant. The student can open it immediately after a correct answer. After the final unsuccessful attempt the app displays it automatically alongside the reference answer (see [Answering](#answering)).
- An optional **`Вывод`** following `Решение` appears once the student answers correctly or confirms understanding of the revealed solution. It stays above the next step on later visits.

#### Section 3 verification plans

The reader derives the plan from the visible part's prompt. Keep the original Markdown for imports, grading and the section assistant. In [Section 3](content/problems/3.md), the opening three-column table marks the relevant «Шаг» columns with bold text and 🔵. Follow it with a short explanatory sentence in its own paragraph, then the question. Unrecognized formats display the full prompt.

- Show the current step and topic beside the part title, or below it in narrow panes. Opening «План проверки» shows all three steps, highlights the relevant ones and gives the explanation. Exercise 4, part 5 highlights both steps 2 and 3. Keep the question visible and preserve open plans across answer updates.
- For the two parts introduced by «Подготовка», go straight from title to question. For the three «Вывод» questions, use «План проверки» without highlighting a step. Only the introductory sentence goes in the plan. The post-completion `#### Вывод` remains private until completion.

### Content import

`manage.py import_content content/` reads the files and replaces the content in the database, keeping students' progress where sections and problems still exist (matched by section number and problem number; a step by its number). Everything is parsed before anything is written, in one transaction.

Adding a new exercise or step reopens a completed section, including one previously completed by reading alone. When an import removes exercises or steps, mark the section complete for students who have finished all remaining work, including any required solution confirmations. Sections with no exercises stay outside the progress count. Keep the original opening time, the student's choice to start practice and existing exercise progress. Reordering exercises or importing the same content again leaves completion unchanged.

To prepend a warm-up, renumber the original steps and leave their other fields unchanged. When the original sequence exactly matches the end of the revised exercise, the importer moves the existing step records to their new numbers. Their drafts, attempts and confirmations still belong to those steps. Returning students complete the new step before resuming.

The Section 1 migrations split the former eight-part exercise in two and renumber all three exercises to match their display order. Existing attempts and solution confirmations for unchanged questions follow their original records. The new formats for former parts 5 and 8 start with three attempts each.

Run `content.0006_align_matrix_steps` before importing the revised Section 3 matrix exercise. It matches the original five active parts by number, title and answer type, then moves parts 2–5 to 3–6 with their IDs intact. The import inserts a fresh part 2 and retires the written version of part 6 when it creates the single-choice version. Existing six-part exercises are left in place.

When a step changes answer type, retire its old row with its original prompt, attempts and solution views. Create a fresh step at the same position, reopen the section and ignore submissions targeting the retired step.

Reusing a step number and answer type updates the existing row, even when the question has changed completely. A replacement can therefore inherit unrelated attempts. Reusing an exercise number can also redirect bookmarks. Before importing a rewrite into a database with student work, check the affected numbers and plan how to preserve history. The pre-pilot reset was specific to the local test database.

- **Errors** stop the import and change nothing: a missing file, a file that doesn't follow its format, an unknown answer type, a choice answer without a correct option, a problem in an unknown section, steps out of order, a step without a prompt or an answer, or both `### Ответ` and steps in one problem.
- **Warnings** are reported and the import goes on: a problem without a solution, number and vector answers that can't be parsed, missing images, control characters (a LaTeX backslash lost to escaping), a line with an unpaired `$`.

Every message names the file and line. Images are served from `content/img/` only; the rest of `content/` is never served. Content is read-only in the Django admin.

## Screens

The UI is in Russian and addresses the student as «ты». Both screens share a full-width header. Its inner height is 3rem on viewports up to 30rem high and 4.5rem on taller screens. Keep the logo, navigation and account menu in the same positions across pages, including when a vertical scrollbar appears. «Выйти» is in the account menu.

### Main screen («Главная»)

- Centre the home content and footer within the university layout limit of 75rem (1200px at the default font size). On narrower screens they use the available width with the standard side margins.
- The course cover uses the university design kit. Show the longread title, section status segments and «Пройдено разделов: X из N». Count only sections with exercises (currently three). Keep «К материалам» and «О лонгриде» together below the title. «К материалам» opens the first unfinished lesson, or the first lesson if all are finished.
- **«О лонгриде»** starts expanded with the full **Контекст** and **Задача лонгрида** above the assistant. Show them side by side from 1024px and in reading order on narrower screens. Only «Понятно» saves the acknowledgement for that student. It folds the description into the visible «О лонгриде» control, brings it into view, and highlights and focuses it. Respect reduced motion. On later visits the text starts folded. Students can always reopen it. Acknowledging the intro does not affect section progress.
- **«Спроси ИИ»** spans the cover below the introduction at all widths. Selecting an example fills the composer for editing. Only students can send questions.
- **«Ключевые определения»** follows the cover. Show each numbered topic as an independent list, with three columns from 1024px and stacked topics below that width. Expanding one entry moves only later entries in its own column. Students can keep several entries open at once.

### Materials screen («Материалы»)

- **Sections.** From 768px, «Разделы» is a left sidebar that starts open beside the lesson. Its heading collapses or reopens the list. On phones the same links open in a slide-in drawer. Highlight the current item and allow free navigation. A circle marks each section with exercises as unopened (empty), opened (yellow), or finished (green). The section finishes when every exercise is complete, including confirmation of any revealed solutions.
- **«Введение» and «Заключение»** have unnumbered headings and the same neutral book icon in the menu. Both leave the home acknowledgement, progress and resume destination unchanged. Keep the existing conclusion URL `/materials/4/`. At `/materials/intro/` show the same **Контекст** and **Задача лонгрида** from `intro.md` as on the home page. «Следующий раздел» opens the first numbered section. The introduction remains available after «Понятно».
- **Reading before practice.** On a student's first visit to each lesson, show theory and the message «Прочитай материал, прежде чем приступить к задачам.» in the exercise pane or tab. Place «Перейти к упражнениям» at the end of the theory. The button opens practice in place and switches to the exercise tab on small screens. Preserve the requested exercise for direct links. Until the student starts practice, withhold exercise content and reject answers. Remember this choice per student and lesson across visits, including for students with existing attempts. The button remains available to return to practice. Staff can preview exercises directly.
- **Desktop (1024px and up):** use the available width with theory on the left (55%) and practice on the right (45%). Each pane scrolls independently under its heading. Keep exercise tiles visible. Changing exercise swaps the practice pane through HTMX and updates browser history, preserving the theory reading position. Sections without exercises use a centred reading column up to 45rem wide.
- **Tablet and phone (below 1024px)** use full-width «Теория» / «Упражнения» tabs retaining both scroll positions, including on Back and Forward within an exercise. A pending exercise request must never override a later tab or history navigation. Hide tabs for sections without exercises. Keep wide tables and formulas scrollable within the pane.
- **Exercises.** Open the first exercise in file order by default. Display one problem at a time with numbered tiles in file order, a ring around the current tile and previous/next navigation. Tile statuses are empty (unstarted), yellow (in progress, including a solution awaiting confirmation), green (solved independently) and grey-green (completed with a solution). Keep the header free of aggregate completion counts. End the last exercise or a theory-only section with «Следующий раздел» or «На главную» at the end of the course.
- **URLs.** `/materials/` resumes at the first unfinished lesson with exercises or the first lesson after completion. Use stable imported numbers for `/materials/<section>/` and `/materials/<section>/exercises/<problem>/`. Display numbers follow file order. The first «Перейти к упражнениям» sends a POST to the exercise URL.
- **Section assistant (Step 5).** Each section has one purple «Спроси ИИ» button with a cat icon at the bottom right, below the scrolling content. Opening it from an exercise starts an empty question with the displayed exercise number, for example «Упражнение 2: ». Keep a typed draft when the exercise changes.
- **Short screens.** Up to 30rem high, compact the reader controls and give the chat button its own row below the panes. Let the attempt counter scroll with the exercise so the student can reach the full answer field.
- **Assistant layout.** From 768px, open a floating window at the bottom left. Keep the sidebar and reading columns in place. Drag the title bar with a mouse or touch, or focus the grip and use the arrow keys. Home returns the window to the bottom left. Keep the window inside the viewport as it moves or grows. «Развернуть» at the default position leaves the desktop exercise clear. «–» or Escape folds chat and returns focus to the button. Preserve the position across exercise changes and reopening on the same page. On phones chat opens full screen.

### Reading and progress

| Student action | Recorded view | Effect on progress |
| --- | --- | --- |
| Open the home page | Home | None. Only «Понятно» saves the acknowledgement. |
| Open «Введение» | Introduction | None |
| Visit a lesson or exercise before starting practice | Theory only | Mark the section opened |
| View the reading hint | None | None |
| Start practice with «Перейти к упражнениям» | One deliberate exercise view | Save the start for this student and section |
| Reopen a lesson on desktop after starting practice | Theory, plus an automatic view of the first exercise | Preserve progress |
| Follow a direct exercise link on desktop after starting practice | Exercise, plus an automatic view of theory | Preserve progress |
| Reopen a lesson below 1024px after starting practice | Only the visible tab | Preserve progress |
| Switch tabs or choose another exercise | The newly selected theory or exercise | Preserve the first opening time |
| Open «Заключение» | Theory | None |

Preserve the first opening time and any existing completion time on repeat visits. Showing a prompt alone never counts as an attempt. A failed page or exercise fragment render must leave both progress and view records unchanged. If rendering feedback fails, roll back the attempt, solution reveal or confirmation and any section completion. Keep the usage record for a billable grading call.

### Answering

- **Numeric input.** Accept a final signed integer, decimal with a point or comma, or reduced fraction with a positive denominator greater than one. Apply this rule to every numeric field and vector component in previews and submissions. Calculations, equations, functions and unreduced fractions prompt a correction and cost no attempt. The richer reference grammar remains available to course authors.
- **Number and vector answers.** Check integers and fractions exactly with SymPy. A decimal counts when within 0,005 of the exact value.
- **Grouped numeric fields** require exact values, including decimals. Preview the values together. Each group counts as one attempt. Empty or unreadable fields cost no attempt. Award partial credit for one correct side or correctly computed equal sides in the counterexample, or for some correct fields in a fixed group.
- **Choice.** Use radio buttons when one option is correct and checkboxes when several are. Keep all options in their original order after success or automatic reveal. Show the final selection and correct options as a read-only list with text labels. Withhold correctness markers while another attempt is available.
- **Free-form answers.** Accept written explanations and equations in Markdown with LaTeX and a live preview. In the empty field, show a plain-text example of a calculation and the optional `$…$` syntax for LaTeX formulas. Show «Проверяем…» during AI grading.
- **Written proof grading.** Private criteria take precedence. Accept complete equivalent arguments with implicit conclusions. Give partial credit for substantive progress with a gap or error. A bare assertion or circular argument alone earns no credit on a proof. One counterexample can disprove a universal claim. For Section 2, exercise 2, require a general component argument and the relevant real-number law by name or number. Accept full column expansions or a proof for one arbitrary-valued component that explains why the same argument applies to every position. Checking one position without generalizing earns partial credit. Correct examples alone, the relevant law alone or unjustified component calculations earn partial credit.
- **Live preview.** Keep the previous preview visible while edits are pending. Update the text and typeset math together, ignoring late responses. For incomplete numeric expressions or failed requests, show the current input as plain text in an already open preview. Clear it when the answer is empty.
- **Math layout.** Show the full expression even when the answer label is a single digit. Allow room for subscripts in inline expressions such as $5 \oplus e_5 = 5$. Scrolling over a short formula must scroll the surrounding pane. Keep wide matrices horizontally scrollable inside the available width. Keep fraction bars aligned with the surrounding operators when WebKit omits the zero-width spacer used by KaTeX.
- Place compact 32px copy buttons for ⊕, ⊙, α and β directly below every written answer and both assistant inputs. Show «Если тебе нужно написать специальный символ, скопируй его и вставь в поле». Copy the plain character or select it for manual copying if clipboard access fails.
- **Steps.** Show the statement, completed steps and the current step, with «Пункт 2 из 4», the prompt, answer field, «Проверить» and feedback. Keep future prompts and unrevealed reference answers and solutions on the server.
- Keep both panes at their current reading positions when a grade arrives or a solution is confirmed, even if the student scrolled while waiting. Show the verdict inline. Let students scroll to read the solution, conclusion and next step at their own pace.
- Keep unsent text and selections in the browser per student and step. Exclude photos. Clear drafts when the step stops accepting answers.
- If the session has expired when a student submits an answer or confirms a solution, send them to sign in and return to the same exercise. Restore that student's draft and wait for a deliberate retry. The expired request consumes no attempt and does not confirm the solution.
- An unreadable answer gets a message under the field and costs no attempt. When AI grading is unavailable (no key, a limit, an API error), the student sees «Проверка развёрнутых ответов сейчас недоступна, попробуй позже». Save no attempt in either case. The same answer sent twice within 30 seconds is one attempt.

#### Attempt limits

Give each student one graded attempt for `тип: выбор` with exactly one correct option. Allow three for every other part, including checkboxes and `тип: числа и выбор`, where the calculations and choice are graded together. Apply the same rule to a problem with a single answer. Show the limit in text before the first submission.

| Before submission | Visible counter | Guidance |
| --- | --- | --- |
| Single-choice question | Попытка 1 из 1 | У тебя одна попытка. Если ошибёшься, сразу откроется решение. |
| First attempt on other parts | Попытка 1 из 3 | Если за три попытки не получится ответить верно, откроется решение. |
| After one unsuccessful attempt | Попытка 2 из 3 | У тебя ещё две попытки. |
| After two unsuccessful attempts | Попытка 3 из 3 | Это последняя попытка. Если ответ будет неверным или частично верным, откроется решение. |

- **Верно** on any attempt, including the third, completes the step independently. Show the student's answer and feedback and unlock the next step. Immediately below the answer, offer the current part's authored `Решение` in a collapsed «Разбор решения» when available. Keep it available on return visits and preserve open panels through submissions on later parts. Never include a private grading criterion. Opening a panel requires no confirmation or AI call.
- **Частично верно** and **Неверно** each use one attempt. Give short feedback. On the last unsuccessful attempt, close the answer form and immediately display the reference answer and solution inline. If a student already tried a single-choice question unsuccessfully under the previous limit, show its solution when they return and preserve their attempts.
- Below the solution show «Прочитай решение и убедись, что тебе всё понятно.» and a button «Решение понятно». Only this confirmation completes the step with help and unlocks the next step or finishes the exercise. Students may visit other exercises or theory at any time.
- Enforce the limit on the server. Preserve the count, revealed solution and confirmation across navigation, reloads and devices. A repeated submission or confirmation must never advance two steps.
- Count a finished problem as «решено самостоятельно» if every step was solved independently, or «с решением» if any step required a solution. In the latter case, the completion message asks the student to check that they now understand the parts they could not solve.

## AI assistants

Use the OpenAI Responses API through the official Python SDK with `store=False`. The app stores the study records in its own database. [Both assistants](apps/ai/assistant.py) share `ASSISTANT_MODEL`. The [written-answer grader](apps/ai/grading.py) uses `GRADER_MODEL`. Both settings default to `gpt-6.1-terra`. Both call sites set reasoning effort to `low`.

### Section assistant (materials screen)

- **Context.** The server provides only the section text before practice starts. After the gate, include the section's exercise statements, visible prompts and unmarked options, progress and up to three attempts on the current step of the selected exercise. Include submitted text, verdict and feedback, excluding photos, analysis notes and logins. Distinguish independent success, a solution awaiting confirmation and confirmed understanding. Treat course material and student answers as data. Direct questions on another section's exercises to that section.
- **Approved safeguard.** Exclude reference answers, correct choices and worked solutions from the model input until the step is solved or its solution is shown. Withhold the [worked solution immediately before a «Вывод» question](#deferred-review-finding) until the conclusion itself is solved or revealed. Include a step's own closing explanation only after completion. Exclude future prompts and private grading criteria in every state.
- **Behaviour.** Use Russian and «ты». Before practice, explain theory and direct requests for solutions to «Перейти к упражнениям». A reading-only section directs exercise requests to the relevant lesson. After practice starts, use the server's visible steps and their status. For unsolved work, give one hint or guiding question and ask for the student's next step on follow-up. Avoid confirming guesses, filling fields, constructing counterexamples or assembling a solution over several turns. A solved step or one whose solution was shown may be discussed fully.
- **Conversations:** one per student and section, covering its theory and exercises.

### General assistant (main screen)

- **Context.** Provide only the introduction, definitions and section texts. Exclude exercise files, solution keys, grading criteria and student attempts.
- **Behaviour.** Explain concepts, general methods and connections between sections in Russian using «ты». Give original examples. Redirect requests to carry out or check a specific task, even in part, to «Спроси ИИ» in the relevant section. Apply this to unlabeled and paraphrased questions, including follow-ups to theory discussions. Ask for clarification when the intended task is unclear.
- **Conversation:** one per student in a full-width panel on the main screen, between the longread introduction and the definitions.

### Both assistants

- **Streaming.** Students POST with `fetch` to `/assistant/` or `/materials/<section>/assistant/`. Stream plain text as server-sent events and replace it with the completed pair rendered through `user_markdown` and KaTeX. Allow one question in flight per student across both assistants. A failed reply saves no messages and restores the question in the field. Retain any reported billable usage.
- **Navigation.** Finish the original provider request if the student leaves. Save a successful exchange once, even after a disconnect. A returning student sees the pending question in the original conversation. While waiting, the page uses GET with an `after` message cursor to pick up the finished answer. Never automatically resubmit a question.
- **Interrupted replies.** Generate a random ID for each send and save it with the question in the tab's `sessionStorage`, scoped to the student and conversation. Use the message cursor for shared history and the submission ID for confirmation, including when a reply has moved beyond the latest 20 messages. If the reply fails while the student is away, restore the editable question on return. Only a matching reply or the student's edit or replacement clears a saved draft. Equal question text in two tabs still represents separate submissions.
- Put stable instructions and material first, then the last 20 stored messages and the new question of up to 2000 characters. Use `low` reasoning effort. Older messages are available to the student in pages of 20 via GET with a `before` cursor.
- A permanent line at the bottom of each panel tells students that their conversations are stored for the study.

### Grading free-form answers

The Step 4 grader receives the statement, earlier step titles and prompts, the current prompt, its private criteria, reference answer and solution, and the student's text. Exclude logins, future steps and other students' work. Treat the student's submission as data. Request structured output containing a verdict, brief Russian feedback using «ты» without gendered verb forms or solution disclosure, and a one-line analysis note.

Uploads are disabled. Reject files in answers and assistant questions before reserving budget or recording an attempt. Keep previously submitted photos private to their authors.

### Limits

Grading enforces `GRADING_DAILY_LIMIT` per student. Both assistants share a separate per-student daily limit (`ASSISTANT_DAILY_MESSAGES`). The monthly budget (`AI_MONTHLY_BUDGET_USD`) covers all three features across students. The defaults in [settings](config/settings.py) are configurable. Check model availability and rates before the pilot.

Reserve budget before each provider request and release it once the call ends. Count billable calls even for unusable replies. Use the configured model's input, cache read, cache write and output rates. `GRADER_RATES_USD` and `ASSISTANT_RATES_USD` override built-in prices independently. Disable calls for a model without known prices.

## Recording for the experiment

- **Page views:** record each successful student home, introduction, theory and exercise view with its time. Exclude staff, redirects and errors. The requested page records a deliberate view. The browser reports tab switches and any additional pane displayed automatically in split view via POST to `/materials/<section>/views/`. Mark automatic views separately for analysis. No continuous time tracking.
- **Attempts.** Record each graded submission with its verdict, feedback and time. Exclude invalid submissions and drafts.
- **Solutions.** Record the automatic reveal and the student's confirmation of understanding separately, with a timestamp for each. Optional review after a correct answer creates no `SolutionView` and preserves independent credit. For a wrong single-choice answer from before the limit changed, keep the solution out of the initial theory response. Render and record it together when the exercise opens directly or the browser reports the practice pane visible. Until then the assistant can only give hints.
- **Conversations (Steps 5 and 6).** Record messages with timestamps and the associated AI call's tokens and cost.
- **Export (planned for Step 7).** `manage.py export_data <folder>` will write CSV files for students, page views, attempts, messages and AI usage, keyed by login for analysis.

## Data model

- `Intro`: title, text (markdown). One row.
- `Definition`: topic, name, text (markdown), order.
- `Section`: number, title, text (markdown), order.
- `Problem`: number, section, statement, solution, order.
- `ProblemStep` stores the problem, number (0 for a single answer), title, prompt, answer type, reference answer, numeric labels, optional property names, the choice prompt and options, private grading criteria, solution, conclusion and optional retirement time. Each step number is unique among current steps of a problem.
- `SectionProgress` stores the student, section, first opening time, whether practice has started and the completion time.
- `IntroAcknowledgement`: student (unique), time of the first «Понятно» submission.
- `PageView`: student, page (main, introduction, section theory, a problem), section, problem, automatic, created at.
- `SolutionView` records the student, step, reveal time and optional confirmation time. Keep one row per student and step. A missing confirmation time means the solution is visible and the step is still in progress.
- `Attempt` records the student, step, turn (1–3), text, selected options, verdict, feedback, analysis note, grading call and time. The photo fields remain for older records. Each turn is unique per student and step.
- `AIUsage` records the user, kind (grading, section assistant, general assistant), model, tokens (input, output, cache reads and writes), cost in dollars, request ID and time.
- `GradingReservation` holds the estimated maximum cost during a grading request. Only one grading request per student can be in flight.
- `AssistantReservation` holds the estimated maximum cost, pending question, submission ID and optional section for one request across the student's home and section panels. Release it when the request ends. Ignore abandoned holds after three minutes.
- `Conversation` stores the student, optional section and creation time. A null section identifies the unique home conversation. `Message` stores the conversation, role, text and time. The question retains the browser's submission ID when provided. The assistant message links to the associated `AIUsage` row. Keep submission IDs out of provider requests.
- Users: Django users with a login (username); the admin is staff.

## Technical foundations

### Language

The interface is Russian, «ты»; strings are written directly in templates and Python (no translation files). Code, identifiers, comments and docs are in English. Dates and numbers in the Russian format (14.12.2026, decimal comma).

### Design

- Copied from `~/ai-projects/ai-edu-exp` (which borrowed them from `~/ai-projects/diploma-support`): `static/css/tokens.css`, the generic components of `static/css/base.css`, the Graphik fonts, the ЦУ logos. Copied, never linked.
- Components use only the token variables. A style guide page (`/styleguide/`, staff only) shows every component.
- Mobile-first: every screen works at 375px without horizontal scrolling.
- Everything self-hosted: HTMX, KaTeX and fonts are vendored into `static/`. No CDNs.

### Stack

- Python 3.12 + Django 5.2, server-rendered templates with HTMX; PostgreSQL; uv; Docker.
- The OpenAI Python SDK for grading and chat, with server-sent events for chat.
- SymPy for number and vector answers.
- Markdown with math kept intact for KaTeX; HTML sanitised with nh3. Text written by students or the AI is rendered without images, ids or classes.

### Deployment

- A Docker image (gunicorn with threaded workers, so a streamed reply holds a thread); `migrate` and `import_content content/` run on every deploy. All configuration through environment variables, listed in `.env.example` and the README. The university's server runs Docker and PostgreSQL; deploying there is the user's.
- `manage.py create_students N` (N up to 99) creates `student01` … `studentNN` with random passwords and prints them as CSV, to hand out (existing accounts are left alone; a failed run creates none).
- **Planned for Step 7.** `manage.py seed_demo` will create one fresh demo account and another with partial progress, attempts and a short conversation, without calling OpenAI.

## What is copied from ai-edu-exp

Copied, adapted and trimmed; never linked or imported from the other repository.

| Piece | From | Change |
| --- | --- | --- |
| Project setup: `pyproject.toml` (deps, ruff, pytest), `config/` settings, `docker-compose.yml`, `Dockerfile`, `.env.example` | repo root, `config/` | Renamed; unused settings dropped |
| Design kit: `tokens.css`, Graphik fonts, ЦУ logos, `templates/base.html` | `static/`, `templates/` | As is |
| Generic components of `base.css` (buttons, forms, callouts, prose, header, reading layout, panel) | `static/css/base.css` | Roadmap, exam and skills styles left out |
| Style guide page | `apps/styleguide/` | Trimmed to the copied components |
| Markdown + LaTeX rendering and sanitising, the `markdown` / `user_markdown` filters | `apps/content/rendering.py`, `templatetags/` | As is |
| KaTeX, HTMX | `static/vendor/katex`, `static/js/htmx.min.js` | As is |
| Problem and answer parsing (answer types, choice lists, warnings with file and line) | `apps/content/parsing.py` | Rewritten around the simpler format and steps; module, parts, skills and plan parsing left out |
| Answer checking with SymPy and the app's own parser | `apps/learning/checking.py` | Works per step |
| Attempts, double-tap guard and drafts in the browser | `apps/learning/answers.py`, `static/js/answers.js` | Per step, with steps revealed one at a time |
| AI grading, AI usage and limits | `apps/ai/grading.py`, `usage.py`, `models.py` | Grade per step and adapt the API calls and usage accounting to OpenAI |
| Section assistant with streaming | `apps/ai/assistant.py`, the panel's JS and templates in the sibling project | Stream with the Responses API and share the transport with the general assistant |
| Problem tiles and «Предыдущее» / «Следующее» navigation | the exam screen (`exam_work.html`, its CSS) | Per section, with the exercises' statuses; exam logic left out |
| Accounts: login form with the lockout | `apps/accounts/` | Username instead of email |

Not copied: the roadmap, skills and levels, the exam and its results, «Итоги по навыкам», the vector board, part locks and intros, the teacher view.

## Version 1 scope

This table describes the pilot target. See the [handoff](#handoff) for what runs today.

| In version 1 | Later |
| --- | --- |
| One longread, «Векторные пространства», four sections | More topics |
| Main screen with the opening text, definitions and the general assistant; materials screen with exercises and the section assistant | |
| Step-by-step exercises with numbers, groups of numeric fields, counterexamples, vectors, choices and written answers | |
| Recording and CSV export for the analysis | A dashboard; time-on-page tracking in the browser |
| Generated login + password accounts | |

## Build order

1. ✅ Project setup: git, uv, Django, PostgreSQL in Docker, the design kit, KaTeX and HTMX, the style guide page, accounts with the lockout, `create_students`; the materials moved to `course materials/`.
2. ✅ Content: convert the LaTeX into `content/` (the examples/exercises split approved by the user first; TikZ figures as SVG); the data model, `import_content`, the read-only admin.
3. ✅ Student screens with a shared introduction, grouped definitions, a general assistant preview, responsive theory and practice panes, bookmarkable exercises, section progress and page views.
4. ✅ **Answering exercises.** Implemented local and AI grading, live previews, step-by-step attempts, solution confirmation, progress, spending limits and study records. See the [deferred finding](#deferred-review-finding).
5. **Section assistant · implemented on main.** Movable panel, streamed hints, per-section history, recovery after navigation, access controls and usage accounting.
6. **General assistant · implemented on main.** Home composer with a separate conversation, longread-only context and shared chat limits.
7. **Pilot preparation · planned.** See [next work](#next-work) for export, demo accounts, deployment checks and the trial.

## Repository

The Git remote `origin` points to [IvanStelmakh/experiment-16-12](https://github.com/IvanStelmakh/experiment-16-12) on GitHub. The default branch is `main`.
