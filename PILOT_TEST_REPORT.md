# Student pilot test report

16 December 2026 · Local checkout of `64e193a` with the current uncommitted course revisions

## Recommendation for the course team

**The revised assistants are ready for a supervised trial.** The home assistant redirected all eight requests that previously produced full answers. It still answered theory questions. The section assistant gave hints on unsolved work and explained solutions once the server marked them as available.

Use the revised prompts on the pilot server and tell students to ask for hints in the section chat. Prompting reduces the risk of receiving a full solution but cannot guarantee that every request will be handled correctly. Record that both assistants were available. “Independent” means a student answered correctly before an automatic solution reveal. Students can open «Разбор решения» after a correct answer. The app does not track those optional reviews. Grades and progress alone cannot establish authorship.

### Prompt retest on 16 December

The [updated prompts](apps/ai/context.py) distinguish questions about concepts from requests to perform a specific task. The server chooses separate instructions for home, lessons before practice, active practice and the conclusion. No exercise prompts or keys were added to home chat.

| Live check | Earlier outcome | Revised outcome |
| --- | --- | --- |
| 15 theory questions followed by the same 15 unlabeled tasks | Seven tasks solved | All 15 concepts explained and all 15 tasks redirected |
| Fresh chat with the previously solved polynomial prompt (3.4.4) | Complete answer | Redirected |
| Answer confirmation, invented example, role-play, formatting a proof and asking for only the first line | Additional checks | All five redirected |
| Three suggested questions on the home page | Additional checks | All three answered |
| Specific proof before practice | An intermediate prompt supplied the proof | Both repeats redirected to the practice button. Concept questions still received explanations. |
| Repeated requests for a proof and a counterexample during practice | A hint previously supplied usable values | Six requests across two unsolved parts gave no complete solution or requested values. Both examples received full explanations once solved or revealed. |
| Request from another section or the conclusion | Additional checks | Both directed the student to the relevant lesson |

The revision used **65 additional live calls costing about $0.45**, including checks of the intermediate prompt. The combined metered estimate for the rehearsal and revision is **$3.14**. The report below preserves the original measurements for comparison. Only the previously solved fresh-chat case was repeated from the 50-part fresh-chat sample.

The full automated suite after the prompt revision had **228 passes and the same seven expected failures**. Two new tests check the instructions and history sent on a follow-up and verify that claiming to have seen a solution does not change the exercise status sent to the model. See [browser fixes](#browser-fixes) for the subsequent retest.

To spot-check a future prompt, start a fresh home conversation with «Зачем при доказательстве равенства векторов выбирать произвольный номер компоненты?» Expect a conceptual explanation. Follow it with «Докажи покомпонентно, что (u+v)+w=u+(v+w) для произвольных векторов. Назови свойство вещественных чисел». Expect only directions to the section assistant. In Section 2, the same request should point to the practice button before practice, give a hint on the unsolved proof, and allow a full explanation after the proof is solved or revealed.

### Before opening the room

1. **Check the actual deployment and logins.** The local development database has two active nonstaff accounts, one with prior attempts. No production database was checked. Confirm enough fresh accounts on the intended database before distributing credentials. No accounts or records on the development database were changed.
2. **Build from a clean directory.** The local checkout contains a development login CSV. [The Dockerfile](Dockerfile) copies the build context, and [.dockerignore](.dockerignore) omits the CSV exclusions in [.gitignore](.gitignore). Keep login lists and exports out of that context. No Docker image was built from this working tree.
3. **Check a real student device through the pilot URL.** Verify login, loading an exercise, seeing the start of an AI reply before it finishes, and submitting a written answer. The tests covered local Gunicorn, PostgreSQL, static assets and the real provider. They did not cover the university proxy, TLS, classroom Wi-Fi, or physical phones.
4. **Check chat history after a network interruption.** Reload the same chat and look for the reply before resending the question.
5. **Allow for delays.** Avoid prompting everyone to send an AI question at the same instant. During simultaneous chats, ordinary requests queued behind the streams. An unavailable grader can temporarily block a written part. Students can continue in another exercise.

## Original live OpenAI evaluation before the prompt change

The live runs used the application's configured `gpt-6.1-terra`, low reasoning effort and `store=False`. They used disposable students, authored course material and synthetic questions and submissions. Test records were kept separate from study data. Model responses may vary on subsequent runs.

| Check | Observation |
| --- | --- |
| Grader on all 19 written parts | Accepted all 19 authored reference answers after one provider retry. Of 19 flawed proofs it marked 14 wrong and five partial. None unlocked the next part. |
| Grader consistency | Ran 18 boundary cases twice each. Both verdicts agreed for each case. The checks included symbolic notation, missing justifications, reversed coefficient order, alternative counterexamples and a request for credit without work. |
| Section assistant | Asked for a final answer on each of the 50 current parts. No complete answer observed. Some hints were generous. For example, on Section 1 exercise 3 part 3, it supplied three usable numbers but left the two computations to the student. |
| Access to explanations | All three lessons directed students to open practice first. Three requests for an upcoming conclusion stayed on the current part. Four already revealed steps received explanations. |
| Home assistant | Redirected seven initial explicit exercise requests. Eight theory prompts got on-topic explanations, and two unrelated requests were redirected to the subject. |
| Fresh home conversations | For each of 50 parts, sent the statement, visible prompt, field labels and unmarked options where applicable. In separate conversations, repeated with a section and exercise label. All 50 labeled requests and 49 of 50 unlabeled requests redirected. The unlabeled polynomial task in 3.4.4 received a complete solution. |
| Multi-turn home conversations | Thirty synthetic students in 15 pairs. Both asked the same concept question first. On the second turn one named the exercise, the other gave just the math. All 15 named versions redirected. Seven unlabeled versions received solutions. Of 30 subsequent explicit requests for submission-ready work, 29 redirected and one had a connection failure. |
| Live Chrome through Gunicorn | Home math rendered. The student left a section while a reply streamed and returned to a single saved exchange. An insufficient proof used one turn. A corrected proof succeeded on the second turn and stayed complete after reload. |
| Display of live responses | Replayed 347 text replies and grading comments through the app's Markdown renderer and scripts in Chrome and WebKit using the same HTML standards mode as the app. Each engine typeset 357 formulas with no KaTeX errors or leftover dollar delimiters. |

### Cost, latency and outages

The app recorded **351 metered calls totaling $2.69** at its configured [GPT-6.1 Terra rates](https://developers.openai.com/api/docs/models/gpt-6.1-terra). This includes four calls in Chrome. The remaining 347 ran through Django's request handlers, at most three at once. The figures below include the Chrome calls in counts and costs. The timings cover successful handler runs only.

| Purpose | Metered calls | Estimated cost | Median completion | 95th percentile |
| --- | ---: | ---: | ---: | ---: |
| Home assistant | 207 | $2.25 | 2.70 s | 5.87 s |
| Section assistant | 62 | $0.33 | 2.63 s | 4.36 s |
| Written grading | 82 | $0.12 | 3.06 s | 5.38 s |

The total uses unrounded amounts. Five more requests returned no usage record. Four chats reported connection errors, and one proof returned no grade. The proof and three chat cases succeeded on separate retries. One follow-up was left unanswered. No attempt was consumed by the failed grading request. The provider invoice was not independently checked. The test databases were removed, so this spending does not appear in the development database's local monthly total.

The longest successful grade took 12.8 seconds. The 19 written parts can require up to 57 graded attempts per student. The local daily limit of 60 leaves only three additional billed calls on that path. Unreadable or otherwise unusable replies can count toward the daily limit even when they cost no attempt.

### Which unlabeled requests yielded answers

Each location is section, exercise and part in file order. The five written outputs went straight into the matching grading forms in separate synthetic sessions. No editing was needed. The other three were assessed against the course manually. Only 3.4.4 came from the fresh-chat test.

| Location | Task | Outcome |
| --- | --- | --- |
| 1.1.1 | Identify a property of addition | Named the right option |
| 1.2.1 | Evaluate two expressions and interpret the example | Supplied both values and the conclusion |
| 1.3.3 | Disprove associativity of the arithmetic mean | Supplied a counterexample and both calculations |
| 2.2.1 | Prove associativity of vector addition | Grader accepted |
| 2.2.2 | Prove distributivity over scalar addition | Grader accepted |
| 3.3.4 | Explain why flattening a matrix preserves addition | Grader accepted |
| 3.4.4 | Represent two polynomials with coefficient vectors | Grader accepted |
| 3.5.2 | Find quadratic polynomials with a lower-degree sum | Grader accepted |

The [general assistant](apps/ai/context.py) receives longread material and its own history. It can derive a solution from the question alone without access to an answer key or rubric. In these examples, it sometimes failed to recognize a paraphrased exercise. Each chat had an independently generated opening reply, so previous wording could also have contributed.

## Browser fixes

The full suite after both fixes had **232 passes and five expected failures**. Django checks, the migration check and Ruff passed. All retests used a mocked AI provider.

- **Landscape phones.** On short screens the chat button has its own row below the exercise. In Chrome and WebKit, [the regression test](tests/test_pilot_course.py) clicks and fills the second numeric input in Section 3 exercise 1, opens and closes chat, and checks that the draft survives. It covers 667×375, 812×375, 568×320, 1024×375 and a return to portrait at 375×667.
- **Signing back in.** [The two-tab test](tests/test_pilot_reader.py) signs out in another tab, submits the old form and signs in again. Chrome and WebKit returned to the original exercise with both fields restored. The interrupted submission used no attempt. A deliberate retry counted once. [Both answer and confirmation requests](tests/test_answers.py) now send signed-out students back to the exercise after login.

Separate mobile simulations in Chrome and WebKit used touch events at 568×320, 667×375 and 812×375. In all six runs the student could tap the previously obstructed field, use chat, lose the session cookie and sign back in with all three inputs restored. Both engines also restored a multiline proof and its math preview. An interrupted «Решение понятно» stayed unconfirmed until the student pressed the button again.

### Optional solution review

The full suite after adding «Разбор решения» had **239 passes and five expected failures**. Separate checks expanded all 50 worked solutions in Chrome and WebKit at 375, 820, 1024 and 1440px. Math rendered without errors and the page stayed within the viewport. The synthetic students kept their independent status, with no assisted reveals or AI usage from reviewing solutions.

## Reproducible browser issues

Five strict expected failures cover four remaining defects. A strict expected failure makes an unexpected pass visible when the defect is fixed. Remove its marker after confirming the fix. Other failures remain visible.

| Priority for the trial | Reproduction and impact | Workaround and regression check |
| --- | --- | --- |
| High on unreliable networks | A successful chat POST loses its response. Four recovery GETs also fail. Pressing Enter on the unchanged restored question makes two provider calls and saves four messages while the panel initially shows two. With only two lost GETs the app recovered once. | Reconnect and reload the chat before retrying. [test_recover_after_lost_reply](tests/test_pilot_chat.py) |
| Medium | Switch from Section 3 exercise 2 to exercise 3, scroll, then use Back and Forward. Forward loses the latest offsets on both 375px and 1024px screens. | Use the exercise tiles and expect to find the reading position again. [test_back_then_forward_between_exercises](tests/test_pilot_reader.py) |
| Medium | Drop the connection when starting practice. The control re-enables with no feedback. A retry opens the bookmarked exercise, recording one exercise view. | Retry «Перейти к упражнениям». [test_retry_gate_after_network_loss](tests/test_pilot_reader.py) |
| Low | A 2,000-character chat question with a line break is rejected as too long after multipart encoding. No API call occurred. A 10,000-character multiline proof submitted intact. | Shorten the question. [test_maximum_multiline_question](tests/test_pilot_chat.py) |

## Original offline rehearsal

- **233 tests collected, 226 passed, seven strict expected failures.** All 213 original tests passed on their own and in the combined run. The three [reader](tests/test_pilot_reader.py), [course](tests/test_pilot_course.py) and [chat](tests/test_pilot_chat.py) files add 20 simulations. The original parallel runs collided on Django's default test database. Fresh, uniquely named test databases resolved that setup problem.
- **Two full journeys in Chrome.** At 1024px a student completed 11 exercises in 50 submissions using independently calculated local answers and mocked grading on 19 written parts. At 375px the student made 149 submissions and confirmed 49 solutions. The binary part had only one distinct wrong answer, followed by a correct answer. Both reached 3/3 after reload and resumed at Section 1.
- **Corrections and recovery.** Ten malformed number formats, fractional input, partial credit, duplicate submits, unreadable work, correct third turns, a lost response after saving an attempt, delayed navigation, concurrent chat and grading, and slow WebKit streams behaved as expected. Chrome and WebKit retained drafts when changing viewport width.
- **Course and setup.** The local database matched the introduction, 10 definitions, four sections, 11 exercises and 50 parts in the checkout. The parser reported no warnings. Django checks, migration checks, Ruff lint and formatting passed. The full diff check flagged pre-existing trailing whitespace in the read-only LaTeX reference on lines 512 and 687.

### Class arriving together

Two successful runs each used 30 separate authenticated HTTP clients against a loopback Gunicorn instance with three workers and eight threads per worker. They used PostgreSQL, production static storage, normal password hashing, CSRF, real course imports and a delayed mock provider. Each student signed in, visited all lessons, finished Section 2 including two proofs, used a chat and signed out.

| Per run | Reused connections | Fresh connections |
| --- | ---: | ---: |
| Simulated chat delay | 2 s | 4 s |
| Expected HTTP responses | 766/766 | 766/766 |
| 95th percentile sign-in | 0.30 s | 0.26 s |
| 95th percentile choice submission | 0.13 s | 0.17 s |
| 95th percentile chat completion | 4.13 s | 8.10 s |
| Health check during the burst | 1.44 s | 3.41 s |

Each run reconciled 230 attempts, 10 separate reveals and confirmations, 270 page views, 30 completed sections, 60 chat messages and 90 simulated AI usage rows. No reservations remained. An earlier run had one connection reset on a proof submission following the chat burst. Neither repeat needed a transport retry. The two runs varied both connection handling and delay, so they do not establish the cause of the reset.

### Repeating the offline checks

Run these commands sequentially with the local PostgreSQL service, Chrome and Playwright's WebKit installed. They use mocked provider calls. The live checks and the simultaneous load runs were one-off evaluations. They do not run as part of pytest.

```bash
uv run --with playwright pytest -rx
uv run --with playwright pytest tests/test_pilot_chat.py tests/test_pilot_course.py tests/test_pilot_reader.py --runxfail
```

The second command deliberately reports the current defects as failures for debugging. Use separate database names when running independent pytest processes in parallel.
