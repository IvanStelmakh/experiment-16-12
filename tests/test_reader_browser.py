"""Browser regressions. Run with Chrome installed and uv run --with playwright pytest."""

from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.management import call_command
from django.db.models import Q

from apps.ai import context
from apps.content.models import ProblemStep, Section
from apps.learning.models import Attempt, SectionProgress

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
    if getattr(request, "param", None) == "drafts":
        # Compare two distinct text drafts even when the authored warm-ups
        # use numeric fields or multiple choice.
        ProblemStep.objects.filter(
            problem__section__number=3, problem__number__in=[1, 2], number=1
        ).update(answer_type="free_form", number_labels=[], choice_options=[])
    if getattr(request, "param", None) == "legacy_choice":
        step = ProblemStep.objects.get(problem__section__number=2, problem__number=1, number=1)
        Attempt.objects.create(student=student, step=step, number=1, selected=[0], verdict="wrong")
    cookie = student_client.cookies[settings.SESSION_COOKIE_NAME]
    with playwright.sync_playwright() as driver:
        webkit = getattr(request, "param", None) == "webkit"
        if webkit and not Path(driver.webkit.executable_path).is_file():
            pytest.skip("Install WebKit with uv run --with playwright playwright install webkit")
        browser = driver.webkit.launch() if webkit else driver.chromium.launch(channel="chrome")
        browser_context = browser.new_context(
            base_url=live_server.url,
            viewport={"width": 375, "height": 600},
            device_scale_factor=2 if webkit else 1,
        )
        page = browser_context.new_page()
        page.context.add_cookies(
            [{"name": cookie.key, "value": cookie.value, "url": live_server.url}]
        )
        try:
            yield page
        finally:
            browser.close()


@pytest.mark.parametrize("phone", ["new"], indirect=True)
@pytest.mark.parametrize(
    ("width", "height"),
    [
        (375, 850),
        (667, 375),
        (812, 375),
        (820, 850),
        (1024, 850),
        (1280, 850),
        (1440, 850),
        (1920, 850),
        (2560, 850),
    ],
)
def test_reading_before_practice(phone, tmp_path, width, height):
    errors = []
    phone.on("pageerror", lambda exc: errors.append(str(exc)))
    phone.set_viewport_size({"width": width, "height": height})

    def header_positions():
        phone.evaluate("document.fonts.ready")
        header = phone.locator(".site-header__inner").bounding_box()
        assert header["height"] == (48 if height <= 480 else 72)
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
    playwright.expect(phone.locator("#practice [data-exercise]")).to_have_attribute(
        "data-exercise", "1"
    )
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
    check.click()
    playwright.expect(form.locator(".answer-error")).to_contain_text("Сократи дробь")
    playwright.expect(phone.locator(".attempt-count")).to_contain_text("1 из 3")
    form.locator("[name=value_2]").fill("11")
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


@pytest.mark.parametrize("phone", ["chrome", "webkit"], indirect=True)
def test_review_correct_part_while_working_on_the_next(phone, tmp_path):
    expect = playwright.expect
    phone.goto("/materials/1/exercises/2/")
    practice = phone.locator("#practice .pane-scroll")
    form = practice.locator(".answer-form")
    button = form.get_by_role("button", name="Проверить")
    reviews = practice.locator(".solution-review")
    expect(reviews).to_have_count(0)
    form.locator("[name=value_1]").fill("11")
    form.locator("[name=value_2]").fill("11")
    form.get_by_role("radio", name="Нет").check()
    submit_in_place(phone, button)
    expect(reviews).to_have_count(1)
    first = reviews.first
    explanation = first.locator(".prose")
    expect(explanation).to_be_hidden()
    field = form.locator("[name=answer]")
    field.fill("-1")
    first.locator("summary").click()
    expect(explanation).to_contain_text("Мы проверили только одну тройку")
    expect(explanation.locator(".katex").first).to_be_visible()
    for width in (375, 820, 1024, 1440):
        phone.set_viewport_size({"width": width, "height": 800})
        first.scroll_into_view_if_needed()
        assert practice.evaluate("pane => pane.scrollWidth === pane.clientWidth")
        expect(field).to_have_value("-1")
        phone.screenshot(path=tmp_path / f"review-{width}.png")
    submit_in_place(phone, button)
    expect(reviews).to_have_count(2)
    assert phone.evaluate("document.documentElement.scrollHeight === innerHeight")
    expect(explanation).to_be_visible()
    expect(reviews.last.locator(".prose")).to_be_hidden()
    expect(practice.locator(".solution, .katex-error")).to_have_count(0)
    first.locator("summary").press("Enter")
    expect(explanation).to_be_hidden()
    phone.reload()
    expect(reviews).to_have_count(2)
    expect(practice.locator(".attempt-count")).to_contain_text("1 из 1")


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
    answer.fill("40+2")
    check.click()
    playwright.expect(phone.locator(".answer-form .answer-error")).to_contain_text(
        "Введи только результат"
    )
    playwright.expect(answer).to_have_value("40+2")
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


def check_symbol_layout(form):
    field = form.locator("textarea").bounding_box()
    buttons = form.locator("[data-copy-symbol]")
    playwright.expect(buttons).to_have_count(4)
    for button in buttons.all():
        bounds = button.bounding_box()
        assert bounds["y"] >= field["y"] + field["height"]
        assert bounds["width"] == bounds["height"] == 32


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
                symbols = practice.locator(".answer-symbol")
                copy = symbols.get_by_role("button", name="Скопировать знак ⊕")
                playwright.expect(copy).to_be_visible()
                if number == 2:
                    check_symbol_layout(practice.locator(".answer-form"))
                    copy.scroll_into_view_if_needed()
                    phone.screenshot(path=tmp_path / "copy.png")
                    playwright.expect(symbols).to_contain_text(
                        "Если тебе нужно написать специальный символ, скопируй его и вставь в поле"
                    )
                    for symbol in "⊕⊙αβ":
                        symbols.get_by_role("button", name=f"Скопировать знак {symbol}").click()
                        playwright.expect(symbols).to_contain_text(f"Знак {symbol} скопирован")
                        assert phone.evaluate("window.copied") == symbol
                    playwright.expect(phone.locator(".attempt-count")).to_contain_text("1 из 3")
                if number == 6:
                    phone.evaluate(
                        "() => { navigator.clipboard.writeText = async () => { throw Error() }; }"
                    )
                    copy.click()
                    playwright.expect(symbols).to_contain_text("вручную")
                    assert phone.evaluate("window.getSelection().toString()") == "⊕"
                phone.locator(".answer-form textarea").fill(answer)
                playwright.expect(phone.locator(".answer-preview")).to_be_visible()
                if number == 2:
                    playwright.expect(phone.locator(".answer-preview")).to_contain_text(answer)
                if number == 4:
                    playwright.expect(phone.locator(".answer-preview .katex")).to_be_visible()
            else:
                playwright.expect(practice.locator("[data-copy-symbol]")).to_have_count(0)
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


@pytest.mark.parametrize("phone", ["legacy_choice"], indirect=True)
@pytest.mark.parametrize("width", [375, 820, 1024, 1440])
def test_legacy_solution_loads_with_the_visible_pane(phone, width):
    expect = playwright.expect
    phone.set_viewport_size({"width": width, "height": 850})
    views = []
    phone.on("request", lambda r: views.append(r.post_data) if r.url.endswith("/views/") else None)
    phone.goto("/materials/2/")
    if width < 1024:
        expect(phone.locator("#practice .solution")).to_have_count(0)
        assert not views
        phone.locator('.reader-tabs [data-show="practice"]').click()
    expect(phone.locator("#practice .solution")).to_be_visible()
    assert len(views) == 1 and "problem=1" in views[0]
    assert f"automatic={int(width >= 1024)}" in views[0]
    assert phone.url.endswith("/materials/2/" if width >= 1024 else "/materials/2/exercises/1/")
    expect(phone.locator(".choice-review .option-correct")).to_be_visible()
    expect(phone.locator("#practice .exercise-step")).to_have_count(1)
    phone.get_by_role("button", name="Решение понятно").click()
    expect(phone.locator("#practice .exercise-step")).to_have_count(2)
    expect(phone.locator(".solution-confirmed")).to_be_visible()


def test_choice_review_survives_stale_tab_and_reload(phone):
    expect = playwright.expect
    phone.goto("/materials/2/exercises/1/")
    other = phone.context.new_page()
    other.goto(phone.url)
    phone.locator(".answer-form input[type=radio]").first.check()
    expect(phone.locator(".attempt-meter i")).to_have_count(1)
    submit_in_place(phone, phone.get_by_role("button", name="Проверить"))
    other.locator(".answer-form input[type=radio]").nth(2).check()
    other.get_by_role("button", name="Проверить").click()
    for tab in [phone, other]:
        expect(tab.locator(".solution")).to_be_visible()
        expect(tab.locator(".exercise-step")).to_have_count(1)
        expect(tab.locator(".answer-form")).to_have_count(0)
        options = tab.locator(".choice-review li")
        expect(options).to_have_count(4)
        expect(options.first).to_contain_text("Твой выбор · неверно")
        expect(options.nth(2)).to_contain_text("Верный ответ")
    other.close()
    phone.get_by_role("button", name="Решение понятно").click()
    expect(phone.locator(".attempt-count")).to_contain_text("1 из 3")
    form = phone.locator(".answer-form")
    boxes = form.locator("input[type=checkbox]")
    for index in range(3):
        boxes.nth(index).check()
        form.get_by_role("button", name="Проверить").click()
        if index < 2:
            expect(phone.locator(".attempt-count")).to_contain_text(f"{index + 2} из 3")
            expect(phone.locator(".choice-review")).to_have_count(1)
    expect(phone.locator(".choice-review")).to_have_count(2)
    phone.reload()
    review = phone.locator(".choice-review").last
    expect(review.locator("li")).to_have_count(6)
    expect(review.get_by_text("Твой выбор · неверно")).to_have_count(2)
    expect(review.get_by_text("Твой выбор · верно")).to_have_count(1)
    expect(review.get_by_text("Верный ответ")).to_have_count(2)
    expect(review.locator("input")).to_have_count(0)
    expect(phone.locator(".answer-form")).to_have_count(0)


@pytest.mark.parametrize("phone", ["chrome", "webkit"], indirect=True)
def test_verification_plan_in_reader(phone, tmp_path):
    expect = playwright.expect
    phone.goto("/materials/3/exercises/1/")
    pane = phone.locator("#practice .pane-scroll")
    form = pane.locator(".answer-form")
    check = form.get_by_role("button", name="Проверить")
    expect(pane.locator(".verification-plan")).to_have_count(0)
    expect(pane.locator(".exercise-step")).to_contain_text("Вычисли три выражения")
    for number, value in enumerate(["12", "12", "0"], 1):
        form.locator(f"[name=value_{number}]").fill(value)
    submit_in_place(phone, check)
    second = pane.locator(".exercise-step").nth(1).locator(".verification")
    heading = second.locator("h4")
    summary = second.locator("summary")
    body = second.locator(".verification-body")
    expect(summary).to_contain_text("Множество и операции")
    expect(second.locator(":scope > .prose")).to_contain_text("Может ли результат")
    expect(body).to_be_hidden()
    expect(second.locator("table")).to_have_count(0)
    phone.evaluate("document.fonts.ready")
    for width in (375, 820, 1024, 1440):
        phone.set_viewport_size({"width": width, "height": 900})
        second.evaluate("el => el.scrollIntoView({block: 'center'})")
        title_box, control = heading.bounding_box(), summary.bounding_box()
        if width == 375:
            assert control["y"] >= title_box["y"] + title_box["height"] - 1
        if width == 1440:
            assert control["x"] >= title_box["x"] + title_box["width"]
        second.screenshot(path=tmp_path / f"plan-{width}.png")
        summary.click()
        expect(body).to_be_visible()
        expect(body.locator("li")).to_have_count(3)
        expect(body.locator('[aria-current="step"] .katex')).to_be_visible()
        assert abs(body.bounding_box()["width"] - second.bounding_box()["width"]) < 1
        assert pane.evaluate("el => el.scrollWidth === el.clientWidth")
        second.screenshot(path=tmp_path / f"plan-open-{width}.png")
        summary.press("Enter")
        expect(body).to_be_hidden()
    form.locator("[name=choice]").nth(3).check()
    summary.press("Space")
    expect(form.locator("[name=choice]").nth(3)).to_be_checked()
    submit_in_place(phone, check)
    expect(body).to_be_visible()
    expect(pane.locator(".verification-plan")).to_have_count(2)
    expect(pane.locator(".verification-plan").last.locator("summary")).to_contain_text("Шаг 2")
    expect(pane.locator(".verification-body").last).to_be_hidden()
    expect(pane.locator(".katex-error")).to_have_count(0)


@pytest.mark.parametrize("phone", ["chrome", "webkit"], indirect=True)
def test_exercise_math_layout(phone, tmp_path):
    phone.goto("/materials/2/exercises/1/")
    options = phone.locator(".answer-options")
    for step, count in enumerate([4, 6, 6], start=1):
        labels = options.locator(".katex")
        playwright.expect(labels).to_have_count(count)
        phone.evaluate("document.fonts.ready")
        for width in (375, 820, 1024, 1440):
            phone.set_viewport_size({"width": width, "height": 960})
            assert labels.evaluate_all("""items => items.every(el =>
                el.clientWidth > 0 && el.scrollWidth === el.clientWidth &&
                el.scrollHeight === el.clientHeight)""")
            if step > 1:
                reviews = phone.locator(".choice-review")
                playwright.expect(reviews).to_have_count(step - 1)
                assert reviews.evaluate_all("""lists => lists.every(list =>
                    list.scrollWidth === list.clientWidth && !list.querySelector('input'))""")
        options.screenshot(path=tmp_path / f"choices-{step}.png")
        if step < 3:
            for index in [2] if step == 1 else [1, 3, 5]:
                options.locator("input").nth(index).check()
            phone.get_by_role("button", name="Проверить").click()
            playwright.expect(phone.locator(".grade--correct")).to_have_count(step)
            review = phone.locator(".choice-review").last
            playwright.expect(review.locator("li")).to_have_count(count)
            playwright.expect(review.locator(".katex")).to_have_count(count)
            playwright.expect(review.locator(".option-correct")).to_have_count(
                1 if step == 1 else 3
            )

    phone.goto("/materials/1/exercises/3/")
    formula = phone.locator("#practice .katex-display").first
    playwright.expect(formula).to_be_visible()
    phone.evaluate("document.fonts.ready")
    offset = """el => {
        const center = selector => {
            const rect = el.querySelector(selector).getBoundingClientRect();
            return rect.y + rect.height / 2;
        };
        return Math.abs(center('.frac-line') - center('.mrel'));
    }"""
    assert formula.evaluate(offset) < 2
    # Simulate WebKit losing the line box for KaTeX's zero-width spacer.
    formula.locator(".mfrac .vlist-s").evaluate("el => el.replaceChildren()")
    formula.evaluate("el => el.style.zoom = '85%'")
    assert formula.evaluate(offset) < 2
    formula.screenshot(path=tmp_path / "fraction.png")


def test_only_wide_inline_math_scrolls(phone):
    phone.goto("/materials/2/exercises/2/")
    row = " & ".join(str(i) for i in range(20))
    phone.locator(".answer-form textarea").fill(
        r"$e_5$ и $5 \oplus e_5 = 5$. Числа $3, \frac{22}{7}, \pi$. Матрица $\begin{bmatrix}"
        + row
        + r"\end{bmatrix}$"
    )
    formulas = phone.locator(".answer-preview .katex")
    playwright.expect(formulas).to_have_count(4)
    phone.evaluate("document.fonts.ready")
    for short in (formulas.first, formulas.nth(1), formulas.nth(2)):
        assert short.evaluate(
            "el => el.scrollHeight === el.clientHeight && el.scrollWidth === el.clientWidth"
        )
    assert formulas.last.evaluate("el => { el.scrollLeft = 50; return el.scrollLeft > 0; }")
    assert phone.locator("#practice .pane-scroll").evaluate(
        "el => el.scrollWidth === el.clientWidth"
    )


def test_preview_stays_in_place_while_typing_and_waiting(phone):
    phone.goto("/materials/2/exercises/2/")
    field = phone.locator(".answer-form textarea")
    phone.evaluate("document.fonts.ready")
    for width in (320, 375):
        phone.set_viewport_size({"width": width, "height": 600})
        assert field.evaluate(
            "el => el.matches(':placeholder-shown') && el.scrollHeight <= el.clientHeight"
        )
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


@pytest.mark.parametrize("phone", ["drafts"], indirect=True)
def test_draft_preview_and_grading_outage(phone):
    phone.goto("/materials/3/exercises/1/")
    playwright.expect(phone.locator(".answer-form [data-copy-symbol]")).to_have_count(4)
    playwright.expect(phone.locator('input[type="file"]')).to_have_count(0)
    draft = "Для $x = 2$."
    phone.locator(".answer-form textarea").fill(draft)
    playwright.expect(phone.locator(".answer-preview .katex")).to_be_visible()
    phone.get_by_role("link", name="Упражнение 2", exact=True).click()
    phone.wait_for_url("**/materials/3/exercises/2/")
    playwright.expect(phone.locator(".answer-form textarea")).to_have_value("")
    phone.get_by_role("link", name="Упражнение 1", exact=True).click()
    phone.wait_for_url("**/materials/3/exercises/1/")
    playwright.expect(phone.locator(".answer-form textarea")).to_have_value(draft)
    phone.get_by_role("button", name="Проверить").click()
    playwright.expect(phone.locator(".answer-form .answer-error")).to_contain_text("недоступна")
    playwright.expect(phone.locator(".answer-form textarea")).to_have_value(draft)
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
        phone.goto("/materials/2/exercises/2/")
        phone.set_viewport_size({"width": 375, "height": 790})
        for turn in (1, 2, 3):
            playwright.expect(phone.locator(".attempt-count")).to_contain_text(
                f"Попытка {turn} из 3"
            )
            phone.locator(".answer-form textarea").fill(f"Утверждение верно при $u_1={turn}$.")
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
        playwright.expect(phone.locator(".answer-form textarea")).to_have_value("")
        assert (
            phone.locator("#practice .pane-scroll").evaluate("el => el.scrollWidth-el.clientWidth")
            == 0
        )


@pytest.fixture
def assistant_stream(settings):
    settings.OPENAI_API_KEY = "test-key"
    with patch("apps.ai.assistant.OpenAI") as factory:
        create = factory.return_value.__enter__.return_value.responses.create
        stream = create.return_value.__enter__.return_value
        stream.response.headers = {"x-request-id": "offline"}
        result = SimpleNamespace(
            status="completed",
            model=settings.ASSISTANT_MODEL,
            usage=SimpleNamespace(input_tokens=1500, output_tokens=120, input_tokens_details=None),
            output_text="**Подумай**, как связаны $x$ и $y$.",
        )
        stream.__iter__.return_value = [
            SimpleNamespace(type="response.output_text.delta", delta="**Подумай**"),
            SimpleNamespace(type="response.completed", response=result),
        ]
        yield stream


@pytest.mark.parametrize("path", ["/", "/materials/2/"])
def test_symbol_copy_in_chat(phone, path):
    phone.add_init_script("""Object.defineProperty(navigator, "clipboard", {
        value: {writeText: async text => { window.copied = text; }}
    })""")
    phone.goto(path)
    if path != "/":
        phone.locator(".chat-open").click()
    chat = phone.locator("[data-chat]")
    field = chat.get_by_role("textbox")
    field.fill("Как записать ")
    for symbol in "⊕⊙αβ":
        chat.get_by_role("button", name=f"Скопировать знак {symbol}").click()
        assert phone.evaluate("window.copied") == symbol
    playwright.expect(field).to_have_value("Как записать ")
    playwright.expect(chat.locator(".chat-message")).to_have_count(0)
    assert chat.evaluate("node => node.scrollWidth === node.clientWidth")


@pytest.mark.parametrize("width", [375, 820, 1024, 1440])
def test_section_chat_in_reader(phone, assistant_stream, width, tmp_path):
    errors = []
    phone.on("pageerror", lambda exc: errors.append(str(exc)))
    phone.set_viewport_size({"width": width, "height": 780})
    phone.goto("/materials/1/exercises/2/")
    panel = phone.locator("#section-assistant")
    field = panel.get_by_role("textbox")
    theory = phone.locator(".theory .pane-scroll")
    practice = phone.locator("#practice .pane-scroll")
    theory.evaluate("pane => pane.scrollTop = 320")
    phone.screenshot(path=tmp_path / "lesson.png")
    launcher = phone.get_by_role("button", name="Спроси ИИ", exact=True)
    playwright.expect(phone.locator('[aria-controls="section-assistant"]')).to_have_count(1)
    button = launcher.bounding_box()
    assert width - 40 <= button["x"] + button["width"] <= width
    assert 740 <= button["y"] + button["height"] <= 780
    scroll = practice.bounding_box()
    assert scroll["y"] + scroll["height"] <= button["y"]
    launcher.click()
    playwright.expect(launcher).to_be_hidden()
    playwright.expect(field).to_be_focused()
    playwright.expect(field).to_have_value("Упражнение 2: ")
    check_symbol_layout(panel)
    playwright.expect(panel.locator(".chat-notice")).to_be_in_viewport()
    phone.screenshot(path=tmp_path / "assistant.png")
    if width < 768:
        assert panel.bounding_box()["height"] == 780
        assert panel.evaluate("el => el.matches(':modal')")
    else:
        original = panel.bounding_box()
        assert 0 < original["x"] <= 24
        assert 756 <= original["y"] + original["height"] < 780
        opened = practice.bounding_box()
        assert opened["x"] == scroll["x"] and opened["width"] == scroll["width"]
        assert opened["y"] == scroll["y"] and opened["height"] > scroll["height"]
        playwright.expect(phone.locator(".reader > .section-list")).to_be_visible()
        panel.get_by_role("button", name="Развернуть").click()
        phone.screenshot(path=tmp_path / "expanded.png")
        large = panel.bounding_box()
        assert large["width"] > original["width"] and large["height"] > original["height"]
        assert large["x"] == original["x"]
        assert practice.bounding_box() == opened
        if width >= 1024:
            assert large["x"] + large["width"] <= scroll["x"]
        panel.get_by_role("button", name="Уменьшить").click()
        assert panel.bounding_box() == original
    field.fill("Упражнение 2: как начать?")
    field.press("Enter")
    playwright.expect(panel.locator(".chat-log strong")).to_have_text("Подумай")
    playwright.expect(panel.locator(".katex")).to_have_count(2)
    assert phone.evaluate("document.documentElement.scrollWidth") == width
    phone.keyboard.press("Escape")
    playwright.expect(panel).to_be_hidden()
    playwright.expect(launcher).to_be_focused()
    if width >= 768:
        playwright.expect(phone.locator(".reader > .section-list")).to_be_visible()
    assert theory.evaluate("el => el.scrollTop") == 320
    practice.evaluate("el => el.scrollTop = 150")
    position = practice.evaluate("el => el.scrollTop")
    launcher.click()
    playwright.expect(panel.locator(".katex").first).to_be_visible()
    panel.get_by_role("button", name="Свернуть помощника").click()
    assert practice.evaluate("el => el.scrollTop") == position

    phone.get_by_role("link", name="Упражнение 3", exact=True).click()
    phone.wait_for_url("**/materials/1/exercises/3/")
    launcher.click()
    playwright.expect(field).to_have_value("Упражнение 3: ")
    playwright.expect(panel.locator(".chat-log strong")).to_have_text("Подумай")
    phone.reload()
    phone.locator(".chat-open").click()
    playwright.expect(panel.locator(".katex")).to_have_count(2)
    phone.goto("/materials/2/")
    assert phone.locator(".chat-message").count() == 0
    assert not errors


def test_moving_the_assistant_keeps_it_reachable(phone, tmp_path):
    phone.set_viewport_size({"width": 1440, "height": 900})
    phone.goto("/materials/2/exercises/1/")
    phone.locator(".chat-open").click()
    panel = phone.locator("#section-assistant")
    field = panel.get_by_role("textbox")
    field.fill("Как выбрать размерность?")
    start = panel.bounding_box()
    title = panel.get_by_role("heading", name="Спроси ИИ").bounding_box()
    x, y = title["x"] + 10, title["y"] + 10
    phone.mouse.move(x, y)
    phone.mouse.down()
    phone.mouse.move(x + 460, y - 100, steps=4)
    phone.mouse.up()
    phone.mouse.move(10, 10)
    moved = panel.bounding_box()
    assert moved["x"] == pytest.approx(start["x"] + 460, abs=1)
    assert moved["y"] == pytest.approx(start["y"] - 100, abs=1)
    phone.screenshot(path=tmp_path / "moved.png")
    panel.locator("[data-fold]").click()
    phone.locator(".chat-open").click()
    assert panel.bounding_box() == moved
    playwright.expect(field).to_have_value("Как выбрать размерность?")

    grip = panel.locator(".chat-grip")
    grip.press("ArrowRight")
    assert panel.bounding_box()["x"] > moved["x"]
    grip.hover()
    phone.mouse.down()
    phone.mouse.move(1438, 2, steps=4)
    phone.mouse.up()
    corner = panel.bounding_box()
    assert 1416 <= corner["x"] + corner["width"] < 1440
    assert 73 <= corner["y"] <= 100
    panel.locator("[data-expand]").click()
    phone.set_viewport_size({"width": 820, "height": 610})
    bounds = panel.bounding_box()
    assert bounds["x"] > 0 and bounds["x"] + bounds["width"] <= 820
    assert bounds["y"] >= 73 and bounds["y"] + bounds["height"] <= 610
    playwright.expect(panel.locator("[data-fold]")).to_be_in_viewport(ratio=1)
    phone.set_viewport_size({"width": 375, "height": 740})
    playwright.expect(panel).to_have_css("width", "375px")
    playwright.expect(grip).to_be_hidden()
    phone.set_viewport_size({"width": 1440, "height": 900})
    playwright.expect(grip).to_be_visible()
    grip.press("Home")
    panel.locator("[data-expand]").click()
    assert panel.bounding_box() == start
    playwright.expect(field).to_have_value("Как выбрать размерность?")


def test_expanded_assistant_while_changing_exercises(phone, assistant_stream, tmp_path):
    phone.set_viewport_size({"width": 1280, "height": 800})
    phone.goto("/materials/2/exercises/1/")
    phone.get_by_role("button", name="Разделы", exact=True).click()
    launcher = phone.locator(".chat-open")
    panel = phone.locator("#section-assistant")
    box = panel.get_by_role("textbox")
    launcher.click()
    panel.get_by_role("button", name="Развернуть").click()
    chat = panel.bounding_box()
    assert chat["x"] + chat["width"] <= phone.locator("#practice").bounding_box()["x"]
    phone.locator('.exercise-tiles a[aria-label="Упражнение 2"]').click()
    playwright.expect(box).to_have_value("Упражнение 2: ")
    box.fill("Упражнение 2: с чего начать?")
    box.press("Enter")
    playwright.expect(panel.locator(".katex")).to_have_count(2)
    practice = phone.locator("#practice .pane-scroll")
    practice.evaluate("el => el.scrollTop = el.scrollHeight")
    playwright.expect(practice.locator(".exercise-move")).to_be_in_viewport()
    phone.screenshot(path=tmp_path / "section-two.png")
    practice.get_by_role("link", name="Предыдущее").click()
    playwright.expect(box).to_have_value("Упражнение 1: ")
    playwright.expect(panel.locator(".katex")).to_have_count(2)
    panel.get_by_role("button", name="Свернуть помощника").click()
    playwright.expect(phone.locator(".reader > .section-list")).to_be_hidden()
    playwright.expect(launcher).to_be_focused()


@pytest.mark.parametrize("width", [375, 820, 1024, 1440])
def test_home_chat_retry_and_history(phone, assistant_stream, tmp_path, width):
    phone.set_viewport_size({"width": width, "height": 790})
    phone.goto("/")
    chat = phone.locator(".home-chat")
    field = chat.get_by_role("textbox")
    send = chat.get_by_role("button", name="Отправить вопрос")
    check_symbol_layout(chat)
    chat.get_by_role("button", name="Как найти нулевой вектор?").click()
    playwright.expect(field).to_have_value("Как найти нулевой вектор?")
    events = assistant_stream.__iter__.return_value
    assistant_stream.__iter__.return_value = events[:1]
    send.click()
    playwright.expect(chat.get_by_role("alert")).to_contain_text("прервался")
    playwright.expect(field).to_have_value("Как найти нулевой вектор?")
    assert chat.locator(".chat-message").count() == 0
    assistant_stream.__iter__.return_value = events
    send.click()
    playwright.expect(chat.locator(".katex")).to_have_count(2)
    playwright.expect(field).to_have_value("")
    playwright.expect(chat.get_by_role("alert")).to_be_hidden()
    chat.scroll_into_view_if_needed()
    phone.screenshot(path=tmp_path / "home-chat.png")
    phone.reload()
    playwright.expect(chat.locator(".chat-message--user")).to_have_text("Как найти нулевой вектор?")
    playwright.expect(chat.locator(".katex")).to_have_count(2)
    assert phone.evaluate("document.documentElement.scrollWidth") == width


@pytest.mark.parametrize("section", [False, True], ids=["home", "section"])
@pytest.mark.parametrize("immediate", [False, True], ids=["midstream", "before-first-token"])
def test_return_during_reply(phone, assistant_stream, section, immediate):
    """Keep the original response open until the student is back in the conversation."""
    release = Event()
    delta, done = assistant_stream.__iter__.return_value

    def slow_reply():
        if not immediate:
            yield delta
        if release.wait(timeout=15):
            yield delta
            yield done

    assistant_stream.__iter__.side_effect = slow_reply
    path = "/materials/1/exercises/2/" if section else "/"
    question = "Как выбрать пример?"
    phone.goto(path)
    if section:
        phone.locator(".chat-open").click()
    box = phone.locator(".chat-input textarea")
    box.fill(question)
    box.press("Enter")
    try:
        if not immediate:
            playwright.expect(phone.locator(".chat-pending")).to_contain_text("Подумай")
        phone.goto("/materials/2/" if section else "/materials/1/")
        assert question not in phone.content()
        phone.go_back()
        if section and not phone.locator("#section-assistant").is_visible():
            phone.locator(".chat-open").click()
        playwright.expect(phone.locator(".chat-message--user")).to_have_text(question)
        playwright.expect(box).not_to_be_editable()
    finally:
        release.set()
    playwright.expect(phone.locator(".chat-log strong")).to_have_text("Подумай")
    playwright.expect(phone.locator(".chat-log .katex")).to_have_count(2)
    playwright.expect(box).to_be_editable()
    playwright.expect(phone.locator(".chat-message")).to_have_count(2)
    phone.reload()
    assert phone.locator(".chat-message").count() == 2
    assistant_stream.__iter__.assert_called_once()


@pytest.mark.parametrize("section", [False, True], ids=["home", "section"])
@pytest.mark.parametrize("success", [False, True], ids=["failed", "completed"])
def test_return_after_reply_ended(phone, assistant_stream, section, success):
    """Reopen a fresh document after the server has already released the reservation."""
    release = Event()
    delta, done = assistant_stream.__iter__.return_value

    def reply_while_away():
        yield delta
        if release.wait(timeout=15) and success:
            yield done

    assistant_stream.__iter__.side_effect = [reply_while_away(), iter((delta, done))]
    path = "/materials/1/exercises/2/" if section else "/"
    question = "Как выбрать пример?\nЧто значит x < y?"
    phone.clock.install()
    phone.goto(path)
    if section:
        phone.locator(".chat-open").click()
    chat = phone.locator("[data-chat]")
    status = chat.locator("form").get_attribute("action") + "?after=0"
    box = chat.get_by_role("textbox")
    try:
        box.fill(question)
        box.press("Enter")
        playwright.expect(chat.locator(".chat-pending")).to_contain_text("Подумай")
        phone.goto("/materials/2/")
        phone.locator(".chat-open").click()
        playwright.expect(box).to_have_value("")
        playwright.expect(chat.locator(".chat-pending")).to_have_count(0)
    finally:
        release.set()
    phone.wait_for_function("async url => !(await (await fetch(url)).json()).pending", arg=status)
    phone.clock.fast_forward(5000)
    phone.goto(path)
    if section:
        phone.locator(".chat-open").click()
    assistant_stream.__iter__.assert_called_once()
    if not success:
        playwright.expect(chat.get_by_role("alert")).to_contain_text("прервался")
        playwright.expect(box).to_have_value(question)
        playwright.expect(box).to_be_editable()
        playwright.expect(chat.locator(".chat-message")).to_have_count(0)
        box.press("Enter")
    playwright.expect(chat.locator(".chat-log strong")).to_have_text("Подумай")
    playwright.expect(chat.locator(".chat-message")).to_have_count(2)
    playwright.expect(chat.get_by_role("alert")).to_be_hidden()
    assert not phone.evaluate(
        "Object.keys(sessionStorage).some(key => key.startsWith('chat-sent:'))"
    )
    phone.reload()
    if section:
        phone.locator(".chat-open").click()
    playwright.expect(box).to_have_value("Упражнение 2: " if section else "")
    playwright.expect(chat.locator(".chat-message")).to_have_count(2)
    assert assistant_stream.__iter__.call_count == (1 if success else 2)


@pytest.mark.parametrize("path,return_early", [("/", False), ("/materials/1/", True)])
def test_other_tabs_reply_preserves_failed_draft(phone, assistant_stream, path, return_early):
    release = Event()
    delta, done = assistant_stream.__iter__.return_value

    def slow_reply():
        yield delta
        if release.wait(timeout=20):
            yield done

    assistant_stream.__iter__.side_effect = [slow_reply(), iter((delta, done))]
    other = phone.context.new_page()

    def open_chat(page):
        page.goto(path)
        if path != "/":
            page.locator(".chat-open").click()
        return page.locator("[data-chat]")

    first = open_chat(phone)
    second = open_chat(other)
    first_box = first.get_by_role("textbox")
    second_box = second.get_by_role("textbox")
    question = "Как выбрать пример?"
    # Identical text in separate tabs still represents separate submissions.
    draft = question if return_early else "Что такое базис?"
    try:
        first_box.fill(question)
        first_box.press("Enter")
        playwright.expect(first.locator(".chat-pending")).to_contain_text("Подумай")
        second_box.fill(draft)
        second_box.press("Enter")
        playwright.expect(second.get_by_role("alert")).to_contain_text("Дождись")
        playwright.expect(second_box).to_have_value(draft)
        if return_early:
            open_chat(other)
            playwright.expect(second.locator(".chat-pending")).to_be_visible()
            playwright.expect(second_box).to_have_value(draft)
    finally:
        release.set()
    playwright.expect(first.locator(".chat-log strong")).to_have_text("Подумай")
    if not return_early:
        open_chat(other)
    playwright.expect(second.locator(".chat-message--user")).to_have_text(question)
    playwright.expect(second_box).to_be_editable()
    playwright.expect(second_box).to_have_value(draft)
    assistant_stream.__iter__.assert_called_once()
    second_box.press("Enter")
    playwright.expect(second.locator("article.chat-message--assistant")).to_have_count(2)
    playwright.expect(second.locator("article.chat-message--user")).to_have_text([question, draft])
    playwright.expect(second_box).to_have_value("")
    assert assistant_stream.__iter__.call_count == 2


def test_discard_restored_question(phone, assistant_stream):
    assistant_stream.__iter__.return_value = assistant_stream.__iter__.return_value[:1]
    phone.goto("/")
    box = phone.locator(".chat-input textarea")
    alert = phone.locator("[data-chat]").get_by_role("alert")
    box.fill("Как выбрать пример?")
    box.press("Enter")
    playwright.expect(alert).to_contain_text("прервался")
    phone.reload()
    playwright.expect(box).to_have_value("Как выбрать пример?")
    box.clear()
    playwright.expect(alert).to_be_hidden()
    phone.reload()
    playwright.expect(box).to_have_value("")
    playwright.expect(alert).to_be_hidden()
    playwright.expect(phone.locator(".chat-pending")).to_have_count(0)
    assistant_stream.__iter__.assert_called_once()


def test_return_before_question_is_registered(phone, assistant_stream):
    """The Back navigation and the first status check both beat the reservation."""
    phone.goto("/")
    box = phone.locator(".chat-input textarea")
    box.fill("Первый вопрос")
    box.press("Enter")
    playwright.expect(phone.locator(".chat-log strong")).to_be_visible()
    release = Event()
    build = context.build_input

    def wait_for_return(*args):
        assert release.wait(timeout=15)
        return build(*args)

    with patch.object(context, "build_input", side_effect=wait_for_return):
        try:
            box.fill("Второй вопрос")
            box.press("Enter")
            phone.goto("/materials/2/")
            with phone.expect_response("**/assistant/?after=*") as first_check:
                phone.go_back()
            assert first_check.value.json() == {
                "html": "",
                "pending": "",
                "completed": False,
                "busy": False,
            }
        finally:
            release.set()
        playwright.expect(phone.locator(".chat-message--user")).to_have_text(
            ["Первый вопрос", "Второй вопрос"]
        )
        playwright.expect(phone.locator(".chat-log strong")).to_have_count(2)
    assert assistant_stream.__iter__.call_count == 2
