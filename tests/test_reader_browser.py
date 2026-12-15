"""Browser regressions. Run with Chrome installed and uv run --with playwright pytest."""

import pytest
from django.conf import settings
from django.core.management import call_command

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture
def phone(live_server, student_client):
    call_command("import_content", settings.CONTENT_DIR)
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
