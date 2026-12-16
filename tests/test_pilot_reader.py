"""Student simulations using a disposable live_server course."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connections

from apps.learning.models import Attempt, PageView, SectionProgress
from tests import test_reader_browser as browser

phone = browser.phone
expect = browser.playwright.expect


class PilotIssue(AssertionError):
    """Only mark the observed symptom as expected. Other failures must still surface."""


def database_snapshot():
    # Use a separate connection outside Playwright's event loop.
    def read():
        try:
            return (
                SectionProgress.objects.filter(practice_started=True).count(),
                PageView.objects.filter(page="exercise").count(),
                Attempt.objects.count(),
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(1) as pool:
        return pool.submit(read).result()


def solve_warmup(page):
    page.locator('[name="value_1"]').fill("8")
    page.locator('[name="value_2"]').fill("1/2")


def tile(page, number):
    return page.get_by_role("link", name=f"Упражнение {number}", exact=True)


def check_button(page):
    return page.get_by_role("button", name="Проверить")


def test_lost_grade_acknowledgement_and_manual_retry(phone):
    """Simulate a Wi-Fi drop after the server saves a successful submission."""
    phone.goto("/materials/1/exercises/3/")
    solve_warmup(phone)

    def lose_response(route):
        assert route.fetch().ok
        route.abort()

    phone.route("**/attempt/1/", lose_response, times=1)
    check_button(phone).click()
    expect(phone.locator("#practice .answer-error")).to_contain_text("соединение")
    expect(phone.locator('[name="value_2"]')).to_have_value("1/2")
    check_button(phone).click()
    expect(phone.locator("#practice textarea")).to_be_visible()
    phone.reload()
    expect(phone.locator("#practice .grade--correct")).to_have_count(1)
    assert database_snapshot()[2] == 1


def test_grade_received_while_loading_another_exercise(phone):
    phone.goto("/materials/1/exercises/3/")
    solve_warmup(phone)
    grade, exercise = [], []
    phone.route("**/attempt/1/", lambda r: grade.append(r))
    phone.route("**/materials/1/exercises/1/", lambda r: exercise.append(r))
    with phone.expect_request("**/attempt/1/"):
        check_button(phone).click()
    with phone.expect_request("**/materials/1/exercises/1/"):
        tile(phone, 1).click()
    grade[0].continue_()
    expect(phone.locator("#practice .grade--correct")).to_have_count(1)
    exercise[0].continue_()
    phone.wait_for_url("**/materials/1/exercises/1/")
    expect(tile(phone, 1)).to_have_attribute("aria-current", "page")
    expect(phone.locator("#practice .grade")).to_have_count(0)
    expect(tile(phone, 3)).to_have_attribute("data-status", "started")
    assert database_snapshot()[2] == 1


@pytest.mark.xfail(strict=True, raises=PilotIssue, reason="Offline practice gate fails silently")
@pytest.mark.parametrize("phone", ["new"], indirect=True)
def test_retry_gate_after_network_loss(phone):
    phone.goto("/materials/3/exercises/3/")
    start = phone.get_by_role("button", name="Перейти к упражнениям")
    phone.route("**/materials/3/exercises/3/", lambda r: r.abort(), times=1)
    with phone.expect_event("requestfailed"):
        start.click()
    expect(start).to_be_enabled()
    assert database_snapshot() == (0, 0, 0)
    phone.wait_for_load_state("networkidle")
    alert = phone.locator("[data-start-practice] [role=alert]").is_visible()
    start.click()
    expect(tile(phone, 3)).to_have_attribute("aria-current", "page")
    assert database_snapshot() == (1, 1, 0)
    if not alert:
        raise PilotIssue("No retry message when the start request failed")


@pytest.mark.parametrize("phone", ["chrome", "webkit"], indirect=True)
def test_return_to_exercise_after_signing_in_again(phone, student):
    path = "/materials/1/exercises/3/"
    phone.goto(path)
    solve_warmup(phone)
    second = phone.context.new_page()
    second.goto("/")
    second.get_by_label("Меню аккаунта").click()
    second.get_by_role("button", name="Выйти").click()
    second.wait_for_url("**/login/")
    second.close()
    check_button(phone).click()
    phone.wait_for_url("**/login/**")
    expect(phone.locator("[name=next]")).to_have_value(path)
    phone.locator("[name=username]").fill(student.username)
    phone.locator("[name=password]").fill("pass12345")
    with phone.expect_response(
        lambda r: r.request.is_navigation_request() and r.request.method == "GET"
    ) as dest:
        phone.get_by_role("button", name="Войти").click()
    assert database_snapshot()[2] == 0
    assert dest.value.ok and dest.value.url.endswith(path)
    expect(phone.locator('[name="value_1"]')).to_have_value("8")
    expect(phone.locator('[name="value_2"]')).to_have_value("1/2")
    expect(phone.locator(".attempt-count")).to_contain_text("1 из 3")
    check_button(phone).click()
    expect(phone.locator("#practice .grade--correct")).to_have_count(1)
    assert database_snapshot()[2] == 1


@pytest.mark.parametrize("phone", ["chrome", "webkit"], indirect=True)
def test_tablet_rotation_while_editing_and_history(phone):
    errors = []
    phone.on("pageerror", lambda e: errors.append(str(e)))
    phone.goto("/materials/3/exercises/6/")
    draft = phone.locator("#practice textarea")
    draft.fill("Проверю $x+y$.")
    expect(phone.locator("#practice .answer-preview .katex")).to_be_visible()
    phone.locator('[aria-controls="sections"]').click()
    expect(phone.locator(".section-drawer")).to_be_visible()
    for width in [820, 1024, 1440, 1023, 768, 767, 320, 375]:
        phone.set_viewport_size({"width": width, "height": 667})
        expect(phone.locator(".section-drawer")).to_be_hidden()
        expect(phone.locator(".theory")).to_be_visible(visible=width >= 1024)
        expect(draft).to_have_value("Проверю $x+y$.")
        expect(tile(phone, 6)).to_be_in_viewport()
        assert phone.evaluate("document.documentElement.scrollWidth") == width
    tile(phone, 2).click()
    phone.wait_for_url("**/materials/3/exercises/2/")
    phone.go_back()
    expect(draft).to_have_value("Проверю $x+y$.")
    phone.go_forward()
    expect(tile(phone, 2)).to_have_attribute("aria-current", "page")
    assert not errors


def test_impatient_next_then_previous_while_preview_in_flight(phone):
    phone.goto("/materials/1/exercises/3/")
    slow = []
    phone.route("**/practice/preview/", lambda r: slow.append(r), times=1)
    with phone.expect_request("**/practice/preview/"):
        solve_warmup(phone)
    pending = []
    phone.route("**/materials/1/exercises/1/", lambda r: pending.append(r))
    with phone.expect_request("**/materials/1/exercises/1/"):
        tile(phone, 1).click()
    tile(phone, 2).click()
    phone.wait_for_url("**/materials/1/exercises/2/")
    pending[0].continue_()
    slow[0].continue_()
    expect(tile(phone, 2)).to_have_attribute("aria-current", "page")
    expect(phone.locator(".answer-preview")).to_be_hidden()
    phone.locator('[name="value_1"]').fill("11")
    phone.locator('[name="value_2"]').fill("11")
    phone.get_by_role("radio", name="Нет").check()
    tile(phone, 3).click()
    expect(phone.locator('[name="value_2"]')).to_have_value("1/2")
    expect(phone.locator(".answer-preview .katex").first).to_be_visible()
    phone.go_back()
    expect(phone.get_by_role("radio", name="Нет")).to_be_checked()
    expect(phone.locator('[name="value_2"]')).to_have_value("11")
    assert database_snapshot()[2] == 0


@pytest.mark.parametrize("phone", ["new"], indirect=True)
def test_glossary_and_repeat_home(phone):
    phone.goto("/")
    phone.emulate_media(reduced_motion="reduce")
    phone.locator(".course-intro [type=submit]").click()
    expect(phone.locator(".course-intro summary")).to_be_focused()
    expect(phone.locator(".course-intro__body")).to_be_hidden()
    phone.reload()
    expect(phone.locator(".course-intro__body")).to_be_hidden()
    phone.locator(".course-intro summary").click()
    expect(phone.locator(".course-intro__body")).to_be_visible()
    phone.locator("[data-intro-close]").click()
    definitions = phone.locator("details.definition > summary").all()
    assert definitions
    for definition in definitions:
        definition.click()
    expect(phone.locator(".katex-error")).to_have_count(0)
    assert phone.evaluate("document.documentElement.scrollWidth") == 375
    for target in ["intro", "1", "2", "3", "4"]:
        phone.goto(f"/materials/{target}/")
        expect(phone.locator(".katex-error")).to_have_count(0)
        assert phone.evaluate("document.documentElement.scrollWidth") == 375
    assert database_snapshot() == (0, 0, 0)


@pytest.mark.xfail(
    strict=True, raises=PilotIssue, reason="Forward forgets the latest reading position"
)
@pytest.mark.parametrize("width", [375, 1024])
def test_back_then_forward_between_exercises(phone, width):
    phone.set_viewport_size({"width": width, "height": 768})
    phone.goto("/materials/3/exercises/2/")
    panes = phone.locator(".reader-panes .pane-scroll")

    def offsets():
        return panes.evaluate_all("panes => panes.map(el => el.scrollTop)")

    panes.last.evaluate("el => el.scrollTop = 160")
    if width >= 1024:
        panes.first.evaluate("el => el.scrollTop = 300")
    first = offsets()
    tile(phone, 3).click()
    phone.wait_for_url("**/materials/3/exercises/3/")
    if width >= 1024:
        panes.first.evaluate("el => el.scrollTop = 640")
    panes.last.evaluate("el => el.scrollTop = 250")
    second = offsets()
    assert second[1] > 0
    phone.go_back()
    expect(tile(phone, 2)).to_have_attribute("aria-current", "page")
    phone.wait_for_load_state("networkidle")
    assert first == offsets()
    phone.go_forward()
    expect(tile(phone, 3)).to_have_attribute("aria-current", "page")
    phone.wait_for_load_state("networkidle")
    if offsets() != second:
        raise PilotIssue(f"Expected {second}, restored {offsets()} after Forward")
