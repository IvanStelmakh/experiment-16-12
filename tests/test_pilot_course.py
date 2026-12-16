"""Walk the imported pilot course in Chrome using only student controls."""

import pytest

from tests import test_answers as answers
from tests import test_reader_browser as browser

phone = browser.phone
grader = answers.grader
expect = browser.playwright.expect

# Use independently calculated results for structured answers. Option numbers are
# zero-based. Only the proof verdicts are mocked.
ROUTE = (
    (
        ((1,), (2,), "7 8 5 6", (3,)),
        ("11 11", "−1,00", (2,), "1/2 2 −1 1 1,5"),
        ("+8 0,50", None, "0 0 1/2 0,25 1/8", None, "5 7", None),
    ),
    (
        ((2,), (1, 3, 5), (1, 2, 5), (1,), (2,)),
        (None, None),
    ),
    (
        ("12 12 0", (3,), "0 −7 +7", (0,), "27 15", (2,)),
        ((0, 2, 3, 4), None, None, "0 0 -3 -6", (1,), (0,)),
        ("2 5 4 5", (3,), (2,), "-1 -2 -3 -4", None, (1,)),
        ((0, 1, 2, 3, 5), None, None, None, None),
        ((3,), None, None),
        (None, None, None, None),
    ),
)


def enter(form, answer, mistake=0):
    if isinstance(answer, tuple):
        options = form.locator("[name=choice]")
        if mistake:
            if len(answer) == 1:
                wrong = [i for i in range(options.count()) if i not in answer]
                answer = [wrong[mistake - 1]]
            else:
                for box in form.locator("input:checked").all():
                    box.uncheck()
                answer = [mistake - 1]
        for i in answer:
            options.nth(i).check()
    elif answer is None:
        form.locator("textarea").fill(rf"Рассмотрю $x_{mistake} \in \mathbb R$.")
    else:
        fields = form.locator("input[type=text]").all()
        for field, value in zip(fields, answer.split(), strict=True):
            field.fill(str(100 + mistake) if mistake else value)
        if form.get_attribute("data-kind") == "numbers_choice":
            form.locator("[name=choice]").nth(0 if mistake else 1).check()


def complete_step(page, answer, assisted, provider):
    form = page.locator(".answer-form")
    limit = 1 if isinstance(answer, tuple) and len(answer) == 1 else 3
    mistakes = limit if assisted else 0
    step = page.locator(".exercise-step").last
    step_id = step.get_attribute("data-step")
    current = page.locator(f'.exercise-step[data-step="{step_id}"]')
    expect(current.locator(".attempt-count")).to_contain_text(f"1 из {limit}")
    option_count = form.locator("[name=choice]").count()
    for i in range(1, mistakes + 1):
        enter(form, answer, mistake=i)
        provider.return_value = answers.graded("partial" if i == 2 else "wrong")
        form.locator('button[type="submit"]').click()
        if i < limit:
            expect(current.locator(".attempt-count")).to_contain_text(f"{i + 1} из 3")
            expect(current.locator(".solution")).to_have_count(0)
            expect(current.locator(".choice-review")).to_have_count(0)
    if assisted:
        expect(current.locator(".solution")).to_be_visible()
        expect(form).to_have_count(0)
        page.reload()
        current.get_by_role("button", name="Решение понятно").click()
        expect(current.locator(".solution-confirmed")).to_be_visible()
    else:
        provider.return_value = answers.graded("correct")
        enter(form, answer)
        form.locator('button[type="submit"]').click()
        expect(current.locator(".grade--correct")).to_be_visible()
    assert current.locator(".answer-form").count() == 0
    if option_count:
        expect(current.locator(".choice-review li")).to_have_count(option_count)
        expect(current.locator(".choice-review")).to_contain_text("Твой выбор")
    assert not page.evaluate("Object.keys(localStorage).some(k => k.startsWith('practice:'))")


@pytest.mark.parametrize("phone", ["new"], indirect=True)
@pytest.mark.parametrize(("width", "assisted"), [(1024, False), (375, True)])
def test_pilot_walkthrough(phone, grader, width, assisted):
    page = phone
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    page.set_viewport_size({"width": width, "height": 720})
    page.goto("/")
    page.get_by_role("button", name="Понятно", exact=True).click()
    expect(page.locator(".course-intro[open]")).to_have_count(0)
    page.locator(".course-start").click()
    for section, problems in enumerate(ROUTE, 1):
        page.wait_for_url(f"**/materials/{section}/")
        assert page.locator(".exercise-step").count() == 0
        page.get_by_role("button", name="Перейти к упражнениям").click()
        for number, steps in enumerate(problems, 1):
            page.wait_for_url(f"**/materials/{section}/exercises/{number}/")
            for n, answer in enumerate(steps, 1):
                expect(page.locator(".exercise-step")).to_have_count(n)
                complete_step(page, answer, assisted, grader)
                assert not page.locator(".katex-error").count()
                assert page.locator("#practice .pane-scroll").evaluate(
                    "el => el.scrollWidth <= el.clientWidth + 1"
                )
            tile = page.locator('.exercise-tiles [aria-current="page"]')
            status = "assisted" if assisted else "solved"
            expect(tile).to_have_attribute("data-status", status)
            page.reload()
            expect(tile).to_have_attribute("data-status", status)
            expect(page.locator(".answer-form")).to_have_count(0)
            page.locator(".exercise-move .btn--primary").click()
    page.wait_for_url("**/materials/4/")
    page.locator(".reader-end .btn").click()
    expect(page.locator(".course-progress")).to_contain_text("3 из 3")
    page.locator(".course-start").click()
    page.wait_for_url("**/materials/1/")
    assert grader.call_count == (54 if assisted else 18)
    assert not errors


def test_student_input_corrections(phone, grader):
    page = phone
    page.goto("/materials/1/exercises/3/")
    form = page.locator(".answer-form")
    second = form.locator("[name=value_2]")
    check = form.locator("button[type=submit]")
    form.locator("[name=value_1]").fill("8")
    for value in ("", "0,5,", "2/4", "3/-6", "0.5.", "1/0", "1/1", "2+2", "01/02/03", "1e-1"):
        second.fill(value)
        check.click()
        expect(form.locator(".answer-error")).to_be_visible()
        expect(page.locator(".attempt-count")).to_contain_text("1 из 3")
    second.fill("0.5000001")
    check.click()
    expect(page.locator(".grade--partial")).to_be_visible()
    check.click()
    expect(form.locator(".answer-error")).to_contain_text("уже проверен")
    expect(page.locator(".attempt-count")).to_contain_text("2 из 3")
    second.fill(" 1 / 2 ")
    check.click()
    expect(page.locator(".grade--correct")).to_be_visible()
    proof = form.locator("textarea")
    proof.fill("  ")
    check.click()
    expect(form.locator(".answer-error")).to_contain_text("Напиши решение")
    assert grader.call_count == 0
    proof.fill("Нет, потому что $x = y$.")
    grader.return_value = answers.graded("unreadable")
    check.click()
    expect(form.locator(".answer-error")).to_contain_text("Не удалось прочитать")
    expect(page.locator(".attempt-count")).to_contain_text("1 из 3")
    grader.return_value = answers.graded("wrong")
    check.click()
    expect(page.locator(".attempt-count")).to_contain_text("2 из 3")
    check.click()
    expect(form.locator(".answer-error")).to_contain_text("уже проверен")
    assert grader.call_count == 2
    proof.fill("Только если $x=y$.")
    grader.return_value = answers.graded("partial")
    check.click()
    expect(page.locator(".attempt-count")).to_contain_text("3 из 3")
    page.reload()
    proof.fill("Для всех действительных $x,y$ верно $x ⊕ y=(x+y)/2=(y+x)/2=y ⊕ x$.")
    grader.return_value = answers.graded("correct")
    check.click()
    expect(page.locator(".grade--correct")).to_have_count(2)
    expect(page.locator(".solution")).to_have_count(0)
    expect(form).to_have_attribute("data-kind", "mean_counter")
    assert grader.call_count == 4


@pytest.mark.parametrize("phone", ["chrome", "webkit"], indirect=True)
def test_landscape_answer_target(phone):
    phone.goto("/materials/3/exercises/1/")
    phone.evaluate("document.fonts.ready")
    field = phone.locator(".answer-form [name=value_2]")
    launcher = phone.locator(".chat-open")
    for width, height in [(667, 375), (812, 375), (568, 320), (1024, 375), (375, 667)]:
        phone.set_viewport_size({"width": width, "height": height})
        # The reader moves the sidebar on a media query change, reflowing the exercise.
        expect(phone.locator(".reader > .section-list")).to_have_count(1 if width >= 768 else 0)
        field.evaluate("el => el.scrollIntoView({block: 'center'})")
        pane = phone.locator("#practice .pane-scroll").bounding_box()
        assert pane["y"] + pane["height"] <= launcher.bounding_box()["y"]
        expect(field).to_be_in_viewport(ratio=1)
        field.click()
        expect(field).to_be_focused()
        field.fill("12")
        launcher.click()
        expect(phone.locator("#section-assistant")).to_be_visible()
        phone.keyboard.press("Escape")
        expect(launcher).to_be_visible()
        expect(field).to_have_value("12")
