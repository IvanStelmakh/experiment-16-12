"""Student simulations for concurrent grading, interrupted replies and multiline input."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from django.db import connections
from django.test import Client

from apps.ai.models import AIUsage, AssistantReservation, GradingReservation, Message
from apps.content.models import Section
from apps.learning.models import Attempt, SectionProgress
from tests import test_answers as answers
from tests import test_assistant as assistant
from tests import test_reader_browser as browser

course = assistant.course
provider = assistant.provider
grader = answers.grader
phone = browser.phone
expect = browser.playwright.expect
assistant_stream = browser.assistant_stream


@pytest.mark.django_db(transaction=True)
def test_grading_during_chat(course, student, student_client, grader, settings, provider):
    """Two tabs share grading slots and assistant slots, but their quotas are separate."""
    settings.GRADING_DAILY_LIMIT = settings.ASSISTANT_DAILY_MESSAGES = 1
    section = Section.objects.get(number=2)
    SectionProgress.objects.create(student=student, section=section, practice_started=True)
    first, second = section.problems.get(number=2).steps.all()
    grading, release = Event(), Event()

    def delayed(**kwargs):
        data = json.loads(kwargs["input"][0]["content"][0]["text"])
        assert data["current_step"]["title"] == first.title
        assert second.prompt not in str(data)
        assert not kwargs["store"]
        grading.set()
        assert release.wait(timeout=15)
        return answers.graded("partial")

    grader.side_effect = delayed
    tab = Client()
    tab.force_login(student)

    def send():
        try:
            return answers.send(tab, first, 1, answer="A partial proof.")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(send)
        try:
            assert grading.wait(timeout=10)
            assert "недоступна" in answers.send(student_client, first, 1, answer="Second proof.")
            assert not Attempt.objects.exists()
            assert GradingReservation.objects.count() == 1
            reply = student_client.post(assistant.OTHER, {"text": "Подскажи", "problem": "2"})
            assert b"event: delta" in next(iter(reply.streaming_content))
            assert AssistantReservation.objects.count() == 1
            material = json.loads(assistant.payload(provider)["input"][0]["content"])
            (step,) = material["exercises"][1]["steps"]
            assert step["attempts"] == []
            assert "Дождись" in assistant.ask(student_client, assistant.HOME)[-1][1]
            reply.close()
            assert not AssistantReservation.objects.exists()
        finally:
            release.set()
        assert "Попытка 2 из 3" in future.result(timeout=15)
    assert "недоступна" in answers.send(student_client, first, 2, answer="New proof.")
    assert "завтра" in assistant.ask(student_client, assistant.HOME)[-1][1]
    assert not GradingReservation.objects.exists()
    assert grader.call_count == provider.call_count == 1
    assert AIUsage.objects.count() == Message.objects.count() == 2
    assert Attempt.objects.get().verdict == "partial"


class DuplicateReply(AssertionError):
    """The same restored draft produced two calls and two saved replies."""


@pytest.mark.parametrize(
    "failed_polls",
    [
        2,
        pytest.param(
            4,
            marks=pytest.mark.xfail(
                strict=True,
                raises=DuplicateReply,
                reason="Retrying after all status checks fail bills a completed exchange twice",
            ),
        ),
    ],
)
def test_recover_after_lost_reply(phone, assistant_stream, failed_polls):
    """Let Django save the exchange, then lose the reply and several status checks."""
    phone.goto("/")
    box = phone.locator(".chat-input textarea")
    question = "Подскажи, как начать?"
    lost = []

    def interrupted(route):
        if len(lost) > failed_polls:
            return route.continue_()
        if route.request.method == "POST":
            assert route.fetch().status == 200
        lost.append(route.request.method)
        route.abort()

    phone.route("**/assistant/**", interrupted)
    box.fill(question)
    box.press("Enter")
    if failed_polls == 4:
        expect(phone.locator("[data-chat] [role=alert]")).to_contain_text(
            "прервался", timeout=10000
        )
        expect(box).to_have_value(question)
        assistant_stream.__iter__.assert_called_once()
        box.press("Enter")
    expect(phone.locator(".chat-log strong")).to_be_visible(timeout=10000)
    assert lost == ["POST"] + ["GET"] * failed_polls
    expect(phone.locator("article[data-message-id]")).to_have_count(2)
    history = phone.request.get("/assistant/?after=0").json()["html"]
    if assistant_stream.__iter__.call_count == 2 and history.count("<article") == 4:
        raise DuplicateReply("Two calls and four messages for one question and a manual retry")
    assistant_stream.__iter__.assert_called_once()
    assert history.count("<article") == 2


class RejectedLineBreak(AssertionError):
    """A multiline question at the advertised limit was rejected before grading."""


@pytest.mark.xfail(
    strict=True,
    raises=RejectedLineBreak,
    reason="Multipart submission adds a carriage return for each textarea line feed",
)
def test_maximum_multiline_question(phone, assistant_stream):
    phone.goto("/materials/2/exercises/2/")
    phone.locator(".chat-open").click()
    box = phone.locator(".chat-input textarea")
    question = "а" * 999 + "\n" + "б" * 1000
    box.fill(question)
    assert len(box.input_value()) == 2000
    with phone.expect_response("**/materials/2/assistant/") as response:
        box.press("Enter")
    if response.value.status == 400 and "до 2000" in response.value.json()["error"]:
        expect(box).to_have_value(question)
        assistant_stream.__iter__.assert_not_called()
        raise RejectedLineBreak("A 2,000-character question was rejected as too long")
    assert response.value.status == 200
    expect(phone.locator(".chat-log strong")).to_be_visible()
    assistant_stream.__iter__.assert_called_once()


def test_maximum_multiline_proof(phone, grader):
    grader.return_value = answers.graded("partial")
    phone.goto("/materials/2/exercises/2/")
    proof = "а" * 4999 + "\n" + "б" * 5000
    phone.locator(".answer-form textarea").fill(proof)
    phone.get_by_role("button", name="Проверить").click()
    expect(phone.locator(".attempt-count")).to_contain_text("Попытка 2 из 3")
    grader.assert_called_once()
    data = json.loads(grader.call_args.kwargs["input"][0]["content"][0]["text"])
    assert data["student_answer"] == proof


@pytest.mark.parametrize("phone", ["webkit"], indirect=True)
def test_recover_slow_reply_in_webkit(phone, assistant_stream):
    release = Event()
    delta, done = assistant_stream.__iter__.return_value

    def slow_response():
        yield delta
        if release.wait(timeout=25):
            yield done

    assistant_stream.__iter__.side_effect = slow_response
    path = "/materials/2/exercises/2/"
    phone.goto(path)
    phone.locator(".chat-open").click()
    box = phone.locator(".chat-input textarea")
    box.fill("Откуда берётся равенство?")
    try:
        box.press("Enter")
        expect(phone.locator(".chat-pending")).to_contain_text("Подумай")
        box.press("Enter")
        phone.goto("/")
        phone.goto(path)
        phone.locator(".chat-open").click()
        for _ in range(5):
            with phone.expect_response("**/assistant/?after=*", timeout=5000) as response:
                pass
            assert response.value.json()["pending"]
        expect(box).not_to_be_editable()
    finally:
        release.set()
    expect(phone.locator(".chat-log strong")).to_be_visible(timeout=7000)
    expect(phone.locator("article[data-message-id]")).to_have_count(2)
    assistant_stream.__iter__.assert_called_once()
