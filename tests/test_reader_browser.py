"""Browser regressions. Run with Chrome installed and uv run --with playwright pytest."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.management import call_command
from django.db.models import Q

from apps.content.models import ProblemStep, Section
from apps.learning.models import SectionProgress

playwright = pytest.importorskip("playwright.sync_api")


def submit_in_place(page, button):
    """Measure from the actual click, after the student scrolls to the button."""
    pane = page.locator("#practice .pane-scroll")
    button.scroll_into_view_if_needed()
    before = pane.evaluate("""pane => {
        window.resultReady = false;
        const settled = event => {
            if (!event.detail.target.matches(".step-list, .answer-error")) return;
            pane.removeEventListener("htmx:afterSettle", settled);
            requestAnimationFrame(() => { window.resultReady = true; });
        };
        pane.addEventListener("htmx:afterSettle", settled);
        return pane.scrollTop;
    }""")
    button.click()
    page.wait_for_function("window.resultReady")
    assert pane.evaluate("pane => pane.scrollTop") == before
    result = pane.locator("[data-submitted]")
    if result.locator(".solution-confirmed").count() == 0:
        playwright.expect(result.locator(".grade > strong")).to_be_in_viewport(ratio=1)


@pytest.fixture
def phone(live_server, student_client, student, request):
    call_command("import_content", settings.CONTENT_DIR)
    if getattr(request, "param", None) != "new":
        SectionProgress.objects.bulk_create(
            SectionProgress(student=student, section=section, practice_started=True)
            for section in Section.objects.exclude(number=4)
        )
    if getattr(request, "param", None) == "number":
        # Allow three distinct mistakes without waiting for duplicate expiry.
        ProblemStep.objects.filter(
            Q(problem__section__number=1, problem__number=3)
            | Q(problem__section__number=3, problem__number=1),
            number=1,
        ).update(
            answer_type="number", reference_answer="42", solution=r"Получаем $6 \cdot 7 = 42$."
        )
    cookie = student_client.cookies[settings.SESSION_COOKIE_NAME]
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome")
        page = browser.new_page(base_url=live_server.url, viewport={"width": 375, "height": 600})
        page.context.add_cookies(
            [{"name": cookie.key, "value": cookie.value, "url": live_server.url}]
        )
        try:
            yield page
        finally:
            browser.close()


@pytest.mark.parametrize("phone", ["new"], indirect=True)
@pytest.mark.parametrize("width", [375, 820, 1024, 1280, 1440, 1920, 2560])
def test_reading_before_practice(phone, tmp_path, width):
    errors = []
    phone.on("pageerror", lambda exc: errors.append(str(exc)))
    phone.set_viewport_size({"width": width, "height": 850})

    def header_positions():
        phone.evaluate("document.fonts.ready")
        return phone.locator(
            ".site-header__logo, .site-header .nav a, .site-header__actions"
        ).evaluate_all("items => items.map(el => [el.offsetLeft, el.offsetTop, el.offsetWidth])")

    phone.goto("/")
    home_header = header_positions()
    available = phone.locator(".site-header").bounding_box()["width"]
    assert phone.locator(".site-header__inner").bounding_box()["width"] == available
    home = phone.locator("main").bounding_box()
    assert home["width"] == min(available, 1200)
    assert home["x"] == pytest.approx((available - home["width"]) / 2, abs=1)
    phone.screenshot(path=tmp_path / "home.png")
    phone.goto("/materials/2/")
    assert header_positions() == home_header
    assert phone.locator("main").bounding_box()["width"] == available
    assert phone.locator(".answer-form, .exercise-tiles").count() == 0
    theory = phone.locator(".theory .pane-scroll")
    if width < 1024:
        theory.evaluate("pane => pane.scrollTop = 300")
        phone.locator('.reader-tabs [data-show="practice"]').click()
    playwright.expect(phone.locator(".practice-hint")).to_be_in_viewport()
    phone.screenshot(path=tmp_path / "reading.png")
    if width < 1024:
        phone.locator('.reader-tabs [data-show="theory"]').click()
        assert theory.evaluate("pane => pane.scrollTop") == 300
    button = phone.get_by_role("button", name="Перейти к упражнениям")
    button.scroll_into_view_if_needed()
    position = theory.evaluate("pane => pane.scrollTop")
    phone.screenshot(path=tmp_path / "start.png")
    button.click()
    phone.wait_for_url("**/materials/2/exercises/1/", timeout=5000)
    playwright.expect(phone.locator(".exercise-tiles")).to_be_in_viewport()
    playwright.expect(phone.locator(".practice-hint")).to_have_count(0)
    if width < 1024:
        phone.go_back()
        playwright.expect(theory).to_be_visible()
    assert theory.evaluate("pane => pane.scrollTop") == position
    playwright.expect(phone.locator(".reader-end .btn:visible")).to_have_count(1)
    phone.goto("/materials/2/exercises/1/")
    playwright.expect(phone.locator(".exercise-tiles")).to_be_visible()
    phone.goto("/materials/3/exercises/2/")
    playwright.expect(theory).to_be_visible()
    phone.get_by_role("button", name="Перейти к упражнениям").click()
    playwright.expect(phone.locator(".exercise-tiles")).to_be_visible()
    assert phone.locator("[data-problem]").get_attribute("data-problem") == "2"
    assert phone.evaluate("document.documentElement.scrollWidth") == width
    assert not errors


@pytest.mark.parametrize("phone", ["new"], indirect=True)
@pytest.mark.parametrize("width", [375, 1024, 1440])
def test_section_one_properties_and_new_addition(phone, width, tmp_path):
    errors = []
    phone.on("pageerror", lambda exc: errors.append(str(exc)))
    phone.set_viewport_size({"width": width, "height": 850})
    phone.goto("/materials/1/")
    phone.get_by_role("button", name="Перейти к упражнениям").click()
    phone.wait_for_url("**/materials/1/exercises/1/")
    tiles = phone.locator(".exercise-tiles a")
    playwright.expect(tiles).to_have_count(3)
    practice = phone.locator("#practice .pane-scroll")
    check = phone.get_by_role("button", name="Проверить")
    form = phone.locator(".answer-form")

    def screenshot(element, name):
        element.evaluate("el => el.scrollIntoView({block: 'center'})")
        phone.screenshot(path=tmp_path / f"{name}-{width}.png")
        assert phone.evaluate("window.scrollY") == 0
        assert practice.evaluate("el => el.scrollWidth === el.clientWidth")
        assert phone.locator("#practice .katex-error").count() == 0

    playwright.expect(practice.locator("h3")).to_have_text("Упражнение 1")
    form.locator("[name=choice][value='1']").check()
    submit_in_place(phone, check)
    phone.reload()
    playwright.expect(phone.locator(".exercise-step")).to_have_count(2)
    form.locator("[name=choice][value='2']").check()
    submit_in_place(phone, check)
    for i, number in enumerate(["7", "8", "5", "6"], 1):
        form.locator(f"[name=value_{i}]").fill(number)
    screenshot(form, "property-fields")
    submit_in_place(phone, check)
    table = practice.locator(".grade--correct .property-table")
    playwright.expect(table.locator("tbody tr")).to_have_count(4)
    playwright.expect(table.locator(".katex")).to_have_count(4)
    screenshot(table, "property-table")
    form.locator("[name=choice][value='3']").check()
    submit_in_place(phone, check)
    playwright.expect(tiles.nth(0)).to_have_attribute("data-status", "solved")
    phone.get_by_role("link", name="Следующее →").click()
    phone.wait_for_url("**/materials/1/exercises/2/")
    playwright.expect(practice.locator("h3")).to_have_text("Упражнение 2")
    form.locator("[name=value_1]").fill("11")
    form.locator("[name=value_2]").fill("22/2")
    form.get_by_role("radio", name="Нет").check()
    phone.reload()
    playwright.expect(form.locator("[name=value_1]")).to_have_value("11")
    playwright.expect(form.locator("[name=value_2]")).to_have_value("22/2")
    playwright.expect(form.get_by_role("radio", name="Нет")).to_be_checked()
    playwright.expect(form.locator(".answer-preview .katex").first).to_be_visible()
    screenshot(form, "two-values")
    submit_in_place(phone, check)
    form.locator("[name=answer]").fill("-1")
    submit_in_place(phone, check)
    form.locator("[name=choice][value='2']").check()
    submit_in_place(phone, check)
    playwright.expect(form.locator("[data-number]")).to_have_count(5)
    for name, value in {"alpha": "1/2", "x": "2", "y": "-1", "lhs": "1", "rhs": "1,5"}.items():
        form.locator(f"[name={name}]").fill(value)
    playwright.expect(form.locator(".answer-preview .katex").first).to_be_visible()
    screenshot(form, "distributivity")
    submit_in_place(phone, check)
    playwright.expect(tiles.nth(1)).to_have_attribute("data-status", "solved")
    phone.get_by_role("link", name="Следующее →").click()
    phone.wait_for_url("**/materials/1/exercises/3/")
    playwright.expect(practice.locator("h3")).to_have_text("Упражнение 3")
    playwright.expect(practice.locator(".step-meta")).to_contain_text("Пункт 1 из 6")
    assert not errors


@pytest.mark.parametrize("navigation", ["tab", "back"])
def test_slow_exercise_cannot_override_newer_navigation(phone, navigation):
    phone.goto("/materials/3/")
    phone.locator('.reader-tabs [data-show="practice"]').click()
    pending = []
    url = "**/materials/3/exercises/2/"
    phone.route(url, lambda route: pending.append(route))
    with phone.expect_request(url):
        phone.get_by_role("link", name="Упражнение 2", exact=True).click()
    if navigation == "tab":
        phone.locator('.reader-tabs [data-show="theory"]').click()
    else:
        phone.go_back()
    pending[0].continue_()
    playwright.expect(phone.locator("#practice .htmx-request")).to_have_count(0)
    playwright.expect(phone.locator(".theory")).to_be_visible()
    assert phone.url.endswith("/materials/3/")
    assert phone.locator("[data-problem]").get_attribute("data-problem") == "1"

    # The next deliberate exercise change should still work.
    phone.locator('.reader-tabs [data-show="practice"]').click()
    phone.get_by_role("link", name="Упражнение 3", exact=True).click()
    phone.wait_for_url("**/materials/3/exercises/3/")


def test_history_preserves_both_mounted_scroll_positions(phone):
    phone.goto("/materials/3/exercises/3/")
    theory = phone.locator(".theory .pane-scroll")
    practice = phone.locator("#practice .pane-scroll")
    phone.locator('.reader-tabs [data-show="theory"]').click()
    theory.evaluate("pane => pane.scrollTop = 420")
    phone.go_back()
    playwright.expect(practice).to_be_visible()
    practice.evaluate("pane => pane.scrollTop = 100")
    phone.go_forward()
    playwright.expect(theory).to_be_visible()
    assert theory.evaluate("pane => pane.scrollTop") == 420
    phone.locator('.reader-tabs [data-show="practice"]').click()
    assert practice.evaluate("pane => pane.scrollTop") == 100


@pytest.mark.parametrize("phone", ["number"], indirect=True)
def test_three_attempts_and_confirmation_on_phone(phone):
    errors = []
    phone.on("pageerror", lambda exc: errors.append(str(exc)))
    phone.goto("/materials/1/exercises/3/")
    answer = phone.locator(".answer-form [name=answer]")
    check = phone.get_by_role("button", name="Проверить")
    for turn in (1, 2, 3):
        playwright.expect(phone.locator(".attempt-count")).to_contain_text(f"Попытка {turn} из 3")
        if turn == 3:
            playwright.expect(phone.locator(".attempt-warning")).to_be_visible()
        answer.fill(str(turn))
        if turn == 1:
            playwright.expect(phone.locator(".answer-preview .katex")).to_be_visible()
            phone.reload()
            playwright.expect(answer).to_have_value("1")
        playwright.expect(phone.locator(".answer-preview .katex")).to_be_visible()
        submit_in_place(phone, check)
    playwright.expect(phone.locator(".solution .katex")).to_be_visible()
    playwright.expect(check).to_have_count(0)
    playwright.expect(phone.locator(".exercise-step")).to_have_count(1)
    phone.locator("#practice .pane-scroll").evaluate("el => el.scrollTop = 0")
    playwright.expect(phone.locator("#practice h3")).to_be_in_viewport()
    phone.reload()
    submit_in_place(phone, phone.get_by_role("button", name="Решение понятно"))
    playwright.expect(phone.locator(".exercise-step")).to_have_count(2)
    playwright.expect(phone.locator(".attempt-count")).to_contain_text("Попытка 1 из 3")
    assert phone.evaluate("document.documentElement.scrollWidth") == 375
    assert not errors


@pytest.mark.parametrize("phone", ["number"], indirect=True)
def test_slow_grade_respects_reading_position_and_focus(phone):
    phone.set_viewport_size({"width": 1280, "height": 720})
    phone.goto("/materials/1/exercises/3/")
    practice = phone.locator("#practice .pane-scroll")
    theory = phone.locator(".theory .pane-scroll")
    prompt = practice.locator(".exercise-step h4").first
    phone.locator(".answer-form [name=answer]").fill("42")
    pending = []
    phone.route("**/attempt/1/", lambda route: pending.append(route))
    with phone.expect_request("**/attempt/1/"):
        phone.get_by_role("button", name="Проверить").click()
    # While the grade is pending the student scrolls back to the question
    # and switches focus to the theory. Neither pane should move on arrival.
    prompt.evaluate("el => el.scrollIntoView({block: 'center'})")
    theory.focus()
    theory.evaluate("pane => pane.scrollTop = 240")
    position = practice.evaluate("pane => pane.scrollTop")
    heading = prompt.bounding_box()["y"]
    pending[0].continue_()
    playwright.expect(practice.locator(".grade--correct")).to_be_visible()
    playwright.expect(practice.locator(".exercise-step")).to_have_count(2)
    playwright.expect(theory).to_be_focused()
    assert practice.evaluate("pane => pane.scrollTop") == position
    assert prompt.bounding_box()["y"] == pytest.approx(heading, abs=1)
    assert theory.evaluate("pane => pane.scrollTop") == 240


@pytest.mark.parametrize("phone", ["number"], indirect=True)
def test_slow_grade_cannot_replace_another_exercise(phone):
    phone.goto("/materials/3/exercises/1/")
    phone.locator(".answer-form [name=answer]").fill("42")
    pending = []

    def delay_grade(route):
        pending.append((route, route.fetch()))

    phone.route("**/attempt/1/", delay_grade)
    with phone.expect_request("**/attempt/1/"):
        phone.get_by_role("button", name="Проверить").click()
    phone.get_by_role("link", name="Упражнение 2", exact=True).click()
    phone.wait_for_url("**/materials/3/exercises/2/")
    route, response = pending[0]
    with phone.expect_response("**/attempt/1/"):
        route.fulfill(response=response)
    phone.wait_for_load_state("networkidle")
    assert phone.locator("[data-problem]").get_attribute("data-problem") == "2"
    assert phone.locator(".grade").count() == 0
    phone.get_by_role("link", name="Упражнение 1", exact=True).click()
    playwright.expect(phone.locator(".grade--correct")).to_have_count(1)


@pytest.mark.parametrize("width", [375, 1024, 1440])
def test_mean_exercise_in_reader(phone, settings, tmp_path, width):
    errors = []
    phone.on("pageerror", lambda exc: errors.append(str(exc)))
    phone.set_viewport_size({"width": width, "height": 800})
    # Exercise the copy action without touching the system clipboard.
    phone.add_init_script("""Object.defineProperty(navigator, "clipboard", {
        value: {writeText: async text => { window.copied = text; }}
    })""")
    path = "/materials/1/exercises/3/"
    phone.goto(path)
    theory = phone.locator(".theory .pane-scroll")
    practice = phone.locator("#practice .pane-scroll")
    if width >= 1024:
        playwright.expect(theory.locator(".katex").first).to_be_visible()
        theory.evaluate("pane => pane.scrollTop = 350")
    settings.OPENAI_API_KEY = "test-key"
    with patch("apps.ai.grading.OpenAI") as factory:
        grade = factory.return_value.__enter__.return_value.responses.create
        grade.return_value = SimpleNamespace(
            status="completed",
            model=settings.GRADER_MODEL,
            id="mock",
            usage=SimpleNamespace(input_tokens=1850, output_tokens=150, input_tokens_details=None),
            output_text='{"verdict":"correct","feedback":"Верное обоснование.","note":"test"}',
        )
        for number, answer in enumerate(
            [
                {"value_1": "8", "value_2": "0,5"},
                "x[+]y = (x+y)/2 = (y+x)/2 = y[+]x",
                {"x": "1", "y": "2", "z": "3", "lhs": "9/4", "rhs": "1,75"},
                "Нет, $4 ⊕ 0 = 2$.",
                {"value_1": "5", "value_2": "7"},
                "Нет, без нейтрального элемента это невозможно.",
            ],
            1,
        ):
            if isinstance(answer, str):
                copy = phone.get_by_role("button", name="Скопировать знак ⊕")
                playwright.expect(copy).to_be_visible()
                if number == 2:
                    copy.scroll_into_view_if_needed()
                    phone.screenshot(path=tmp_path / "copy.png")
                    copy.click()
                    playwright.expect(phone.locator(".answer-symbol")).to_contain_text("скопирован")
                    assert phone.evaluate("window.copied") == "⊕"
                    playwright.expect(phone.locator(".attempt-count")).to_contain_text("1 из 3")
                if number == 6:
                    phone.evaluate(
                        "() => { navigator.clipboard.writeText = async () => { throw Error() }; }"
                    )
                    copy.click()
                    playwright.expect(phone.locator(".answer-symbol")).to_contain_text("вручную")
                    assert phone.evaluate("window.getSelection().toString()") == "⊕"
                phone.locator("textarea").fill(answer)
                playwright.expect(phone.locator(".answer-preview")).to_be_visible()
                if number == 2:
                    playwright.expect(phone.locator(".answer-preview")).to_contain_text(answer)
                if number == 4:
                    playwright.expect(phone.locator(".answer-preview .katex")).to_be_visible()
            else:
                playwright.expect(phone.locator("[data-copy-symbol]")).to_have_count(0)
                for name, value in answer.items():
                    phone.locator(f"[name={name}]").fill(value)
                if number == 3:
                    playwright.expect(phone.locator(".answer-preview .katex").first).to_be_visible()
                    if width == 375:
                        phone.reload()
                        for name, value in answer.items():
                            playwright.expect(phone.locator(f"[name={name}]")).to_have_value(value)
                phone.locator(".exercise-step").last.locator("h4").evaluate(
                    "el => el.scrollIntoView({block: 'start'})"
                )
                phone.screenshot(path=tmp_path / f"fields-{number}.png")
                assert practice.evaluate("el => el.scrollWidth === el.clientWidth")
            submit_in_place(phone, phone.get_by_role("button", name="Проверить"))
            playwright.expect(phone.locator(".grade--correct")).to_have_count(number)
            if number == 5:
                phone.locator(".step-conclusion").scroll_into_view_if_needed()
                playwright.expect(phone.locator(".step-conclusion")).to_be_in_viewport()
                phone.screenshot(path=tmp_path / "conclusion.png")
        assert grade.call_count == 3
    tiles = phone.locator(".exercise-tiles a")
    playwright.expect(tiles.nth(2)).to_have_attribute("data-status", "solved")
    playwright.expect(phone.locator("#section-status-1")).to_have_attribute("aria-label", "Открыт")
    if width >= 1024:
        assert theory.evaluate("pane => pane.scrollTop") == 350
    assert phone.url.endswith(path)
    assert phone.evaluate("document.documentElement.scrollWidth") == width
    assert phone.locator("#practice .katex-error").count() == 0
    assert not errors


def test_only_wide_inline_math_scrolls(phone):
    phone.goto("/materials/3/exercises/1/")
    row = " & ".join(str(i) for i in range(20))
    phone.locator("textarea").fill(
        r"$e_5$ и $5 \oplus e_5 = 5$. Матрица $\begin{bmatrix}" + row + r"\end{bmatrix}$"
    )
    formulas = phone.locator(".answer-preview .katex")
    playwright.expect(formulas).to_have_count(3)
    phone.evaluate("document.fonts.ready")
    for short in (formulas.first, formulas.nth(1)):
        assert short.evaluate(
            "el => el.scrollHeight === el.clientHeight && el.scrollWidth === el.clientWidth"
        )
    assert formulas.last.evaluate("el => { el.scrollLeft = 50; return el.scrollLeft > 0; }")
    assert phone.locator("#practice .pane-scroll").evaluate(
        "el => el.scrollWidth === el.clientWidth"
    )


def test_preview_stays_in_place_while_typing_and_waiting(phone):
    phone.goto("/materials/3/exercises/1/")
    field = phone.locator("textarea")
    preview = phone.locator(".answer-preview")
    submit = phone.get_by_role("button", name="Проверить")
    field.fill("Ответ $x$.")
    playwright.expect(preview.locator(".katex")).to_be_visible()
    phone.evaluate("document.fonts.ready")
    top = submit.bounding_box()["y"]

    pending = []
    url = "**/practice/preview/"
    phone.route(url, lambda route: pending.append(route), times=1)
    with phone.expect_request(url):
        field.press_sequentially(" Текст")
        assert preview.is_visible()
    assert preview.locator(".katex").is_visible()
    assert "Текст" not in preview.inner_text()
    assert submit.bounding_box()["y"] == top
    pending[0].continue_()
    playwright.expect(preview).to_contain_text("Текст")
    assert preview.locator(".katex").is_visible()
    assert submit.bounding_box()["y"] == top

    phone.route(url, lambda route: route.abort(), times=1)
    field.fill("<em>Текст</em>")
    playwright.expect(preview.locator(".prose")).to_have_text("<em>Текст</em>")
    assert preview.locator("em").count() == 0
    field.clear()
    assert preview.is_hidden()


def test_preview_stays_open_during_fraction_edits(phone):
    phone.goto("/materials/1/exercises/3/")
    field = phone.locator("[name=value_1]")
    preview = phone.locator(".answer-preview")
    field.fill("1/2")
    playwright.expect(preview.locator(".katex").first).to_be_visible()
    phone.evaluate("document.fonts.ready")
    height = preview.bounding_box()["height"]
    field.fill("1/")
    playwright.expect(preview.locator(".prose")).to_have_text("1/; …")
    assert preview.bounding_box()["height"] == height
    field.fill("1")
    playwright.expect(preview.locator(".katex").first).to_be_visible()
    field.clear()
    assert preview.is_hidden()


def test_draft_preview_and_grading_outage(phone):
    phone.goto("/materials/3/exercises/1/")
    playwright.expect(phone.locator("[data-copy-symbol]")).to_have_count(0)
    draft = "Для $x = 2$."
    phone.locator("textarea").fill(draft)
    playwright.expect(phone.locator(".answer-preview .katex")).to_be_visible()
    phone.get_by_role("link", name="Упражнение 2", exact=True).click()
    phone.wait_for_url("**/materials/3/exercises/2/")
    playwright.expect(phone.locator("textarea")).to_have_value("")
    phone.get_by_role("link", name="Упражнение 1", exact=True).click()
    phone.wait_for_url("**/materials/3/exercises/1/")
    playwright.expect(phone.locator("textarea")).to_have_value(draft)
    phone.get_by_role("button", name="Проверить").click()
    playwright.expect(phone.locator(".answer-error")).to_contain_text("недоступна")
    playwright.expect(phone.locator("textarea")).to_have_value(draft)
    playwright.expect(phone.locator(".attempt-count")).to_contain_text("Попытка 1 из 3")


def test_free_form_reveal_and_progress_in_reader(phone, settings, tmp_path):
    settings.OPENAI_API_KEY = "test-key"
    with patch("apps.ai.grading.OpenAI") as factory:
        factory.return_value.__enter__.return_value.responses.create.return_value = SimpleNamespace(
            status="completed",
            model=settings.GRADER_MODEL,
            id="mock",
            usage=SimpleNamespace(input_tokens=1850, output_tokens=150, input_tokens_details=None),
            output_text='{"verdict":"partial","feedback":"Проверь координаты.","note":"test"}',
        )
        phone.goto("/materials/2/exercises/1/")
        phone.set_viewport_size({"width": 375, "height": 790})
        for turn in (1, 2, 3):
            playwright.expect(phone.locator(".attempt-count")).to_contain_text(
                f"Попытка {turn} из 3"
            )
            phone.locator("textarea").fill(f"Утверждение верно при $u_1={turn}$.")
            if turn == 3:
                phone.locator(".attempt-warning").scroll_into_view_if_needed()
                playwright.expect(phone.locator(".attempt-count")).to_be_in_viewport()
                phone.screenshot(path=tmp_path / "warning.png")
            playwright.expect(phone.locator(".answer-preview .katex")).to_be_visible()
            submit_in_place(phone, phone.get_by_role("button", name="Проверить"))
        solution = phone.locator(".solution")
        solution.locator("h4").scroll_into_view_if_needed()
        playwright.expect(solution.locator("h4")).to_be_in_viewport()
        playwright.expect(solution.locator(".katex").first).to_be_visible()
        phone.screenshot(path=tmp_path / "solution.png")
        submit_in_place(phone, phone.get_by_role("button", name="Решение понятно"))
        playwright.expect(phone.locator(".solution-confirmed")).to_be_in_viewport()
        playwright.expect(phone.locator("textarea")).to_have_value("")
        assert (
            phone.locator("#practice .pane-scroll").evaluate("el => el.scrollWidth-el.clientWidth")
            == 0
        )
