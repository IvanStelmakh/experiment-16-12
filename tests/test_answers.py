import json
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connections
from django.urls import reverse
from django.utils import timezone
from openai import OpenAIError

from apps.accounts.models import User
from apps.ai import context, usage
from apps.ai.models import AIUsage, GradingReservation
from apps.content.importing import replace_content
from apps.content.models import Intro, Problem, ProblemStep, Section
from apps.content.parsing import read_content
from apps.learning.models import Attempt, PageView, SectionProgress, SolutionView

HX = {"HX-Request": "true", "HX-Target": "practice"}
ASSISTED_MESSAGE = (
    "Некоторые пункты решить не удалось. Убедись, что теперь ты понимаешь как их сделать"
)


@pytest.fixture
def exercise(student):
    Intro.objects.create(title="Курс", text="Введение")
    section = Section.objects.create(number=1, title="Числа", order=1)
    SectionProgress.objects.create(student=student, section=section, practice_started=True)
    problem = section.problems.create(number=7, statement="Вычисли", order=1)
    problem.steps.create(
        number=1,
        title="Первый",
        prompt="Вычисли сумму",
        answer_type="number",
        reference_answer="41+1",
        solution="PRIVATE_SOLUTION",
    )
    problem.steps.create(
        number=2,
        title="Второй",
        prompt="FUTURE_PROMPT",
        answer_type="number",
        reference_answer="12",
        solution="SECOND_SOLUTION",
    )
    return problem


def endpoint(step, turn):
    return reverse("submit_answer", args=[step.problem_id, step.pk, turn])


def confirm(step):
    return reverse("confirm_solution", args=[step.problem_id, step.pk])


def send(client, step, turn, **data):
    response = client.post(endpoint(step, turn), data, headers=HX)
    assert response.status_code == 200
    return response.content.decode()


def test_server_enforces_turns_and_unlocks_only_after_confirmation(student_client, exercise):
    first, second = exercise.steps.all()
    client = student_client
    start = client.get("/materials/1/exercises/7/").content.decode()
    assert "Попытка 1 из 3" in start
    assert "PRIVATE_SOLUTION" not in start and "41+1" not in start and "FUTURE_PROMPT" not in start
    assert "FUTURE_PROMPT" not in send(client, second, 1, answer="12")
    send(client, first, 3, answer="42")
    client.post(confirm(first))
    assert not Attempt.objects.exists() and not SolutionView.objects.exists()
    html = send(client, first, 1, answer="1")
    assert "Попытка 2 из 3" in html and "PRIVATE_SOLUTION" not in html
    send(client, first, 1, answer="2")
    assert "уже проверен" in send(client, first, 2, answer="1")
    assert Attempt.objects.count() == 1
    html = send(client, first, 2, answer="2")
    assert "Попытка 3 из 3" in html and "Последняя попытка" in html
    assert "PRIVATE_SOLUTION" not in html
    assert "Деление на ноль" in send(client, first, 3, answer="1/0")
    assert not SolutionView.objects.exists()
    html = send(client, first, 3, answer="3")
    for result in [html, client.get("/materials/1/").content.decode()]:
        assert "PRIVATE_SOLUTION" in result and "41+1" in result
        assert "Разбор решения" not in result
        assert "Решение понятно" in result and "FUTURE_PROMPT" not in result
        assert "Проверить" not in result and 'data-status="started"' in result
    assert SolutionView.objects.get().confirmed_at is None
    send(client, first, 4, answer="42")
    send(client, second, 1, answer="12")
    assert Attempt.objects.count() == 3
    assert not SectionProgress.objects.get().finished_at
    html = client.post(confirm(first), headers=HX).content.decode()
    assert "FUTURE_PROMPT" in html and "Попытка 1 из 3" in html and "SECOND_SOLUTION" not in html
    time = SolutionView.objects.get().confirmed_at
    assert time
    client.post(confirm(first))
    assert SolutionView.objects.get().confirmed_at == time
    assert not SectionProgress.objects.get().finished_at
    result = send(client, second, 1, answer="12")
    assert 'data-status="assisted"' in result and ASSISTED_MESSAGE in result
    assert result.count("Разбор решения") == 1 and "SECOND_SOLUTION" in result
    assert result.count("PRIVATE_SOLUTION") == 1
    assert "С решением —" not in result
    assert SectionProgress.objects.get().finished_at
    assert "Пройдено разделов: 1 из 1" in client.get("/").content.decode()
    assert PageView.objects.count() == 3
    client.force_login(User.objects.create_user("other"))
    fresh = client.get("/materials/1/").content.decode()
    assert "PRIVATE_SOLUTION" not in fresh and "data-start-practice" in fresh
    assert client.post(confirm(first), headers=HX).status_code == 404
    assert client.post(endpoint(first, 1), {"answer": "42"}, headers=HX).status_code == 404
    start = client.post("/materials/1/exercises/7/", {"action": "start"}, headers=HX)
    assert "Попытка 1 из 3" in start.content.decode()
    assert "FUTURE_PROMPT" not in start.content.decode()


def test_third_correct_still_independent_and_requires_all_problems(student_client, exercise):
    first, second = exercise.steps.all()
    extra = exercise.section.problems.create(number=9, statement="Один ответ", order=2)
    single = extra.steps.create(number=0, answer_type="number", reference_answer="4")
    for turn, answer in enumerate(["1", "3", "42"], 1):
        html = send(student_client, first, turn, answer=answer)
    assert "FUTURE_PROMPT" in html and "PRIVATE_SOLUTION" in html
    assert "Разбор решения" in html and "Решение понятно" not in html
    assert "SECOND_SOLUTION" not in html
    assert not SolutionView.objects.exists()
    finished = send(student_client, second, 1, answer="12")
    assert finished.count("Разбор решения") == 2
    assert "Упражнение решено самостоятельно" in finished
    assert ASSISTED_MESSAGE not in finished
    assert not SectionProgress.objects.get().finished_at
    html = send(student_client, single, 1, answer="4")
    assert html.count('data-status="solved"') == 2 and "Пункт 0" not in html
    assert "Самостоятельно —" not in html
    assert "Разбор решения" not in html  # No authored solution for this single answer.
    assert SectionProgress.objects.get().finished_at


@pytest.mark.parametrize("turn", [1, 2, 3])
def test_correct_step_can_be_reviewed_without_assistance(student_client, exercise, grader, turn):
    first, second = exercise.steps.all()
    first.answer_type = "free_form"
    first.grading_criteria = "PRIVATE_RUBRIC"
    first.save()
    url = reverse("exercise", args=[exercise.section.number, exercise.number])
    for i in range(1, turn):
        grader.return_value = graded("partial")
        html = send(student_client, first, i, answer=f"Пробую вариант {i}")
        assert "Разбор решения" not in html and "PRIVATE_SOLUTION" not in html
    grader.return_value = graded("correct")
    result = send(student_client, first, turn, answer="Моё доказательство")
    for html in [
        result,
        student_client.get(url).content.decode(),
        student_client.get(url, headers=HX).content.decode(),
    ]:
        assert "Моё доказательство" in html and "FUTURE_PROMPT" in html
        assert html.count("Разбор решения") == html.count("PRIVATE_SOLUTION") == 1
        assert "PRIVATE_RUBRIC" not in html and "SECOND_SOLUTION" not in html
        assert "Решение понятно" not in html and confirm(first) not in html
    assert grader.call_count == turn
    assert Attempt.objects.count() == turn and not SolutionView.objects.exists()
    assert not SectionProgress.objects.get().finished_at
    result = send(student_client, second, 1, answer="12")
    assert 'data-status="solved"' in result and SectionProgress.objects.get().finished_at
    assert not SolutionView.objects.exists()


def test_single_answer_waits_for_confirmation(student_client, exercise):
    exercise.steps.all().delete()
    single = exercise.steps.create(number=0, answer_type="number", reference_answer="4")
    student_client.get("/materials/1/")
    for turn in (1, 2, 3):
        send(student_client, single, turn, answer=str(turn))
    assert not SectionProgress.objects.get().finished_at
    assert student_client.post(confirm(single)).url == "/materials/1/exercises/7/"
    assert SectionProgress.objects.get().finished_at


def test_failed_render_rolls_back_reveal_and_confirmation(student_client, exercise):
    exercise.steps.filter(number=2).delete()
    step = exercise.steps.get()
    for turn in (1, 2):
        send(student_client, step, turn, answer=str(turn))
    with (
        patch("apps.learning.views.render", side_effect=RuntimeError("template failed")),
        pytest.raises(RuntimeError, match="template failed"),
    ):
        send(student_client, step, 3, answer="3")
    assert Attempt.objects.count() == 2
    assert not SolutionView.objects.exists()

    assert "PRIVATE_SOLUTION" in send(student_client, step, 3, answer="3")
    with (
        patch("apps.learning.views.render", side_effect=RuntimeError("template failed")),
        pytest.raises(RuntimeError, match="template failed"),
    ):
        student_client.post(confirm(step), headers=HX)
    assert SolutionView.objects.get().confirmed_at is None
    assert SectionProgress.objects.get().finished_at is None
    assert student_client.post(confirm(step), headers=HX).status_code == 200
    assert SolutionView.objects.get().confirmed_at and SectionProgress.objects.get().finished_at


@pytest.mark.parametrize(
    ("kind", "reference", "answer", "verdict"),
    [
        ("number", "sqrt(8)", "2√2", None),
        ("number", "sqrt(8)", "2,828", "correct"),
        ("number", "-3/4", "−3/4", "correct"),
        ("number", "4", "2+2", None),
        ("vector", "(2; -1)", "(1+1; -1)", None),
        ("number", "1", "0,995", "correct"),
        ("number", "1", "1.0051", "wrong"),
        ("number", "1", "999/1000", "wrong"),
        ("vector", "(sqrt(2); Rational(1,2))", "(1,414; 0.5)", "correct"),
        ("vector", "(2; -1)", "(2; 1)", "wrong"),
        ("vector", "(2; -1)", "(2; 1; 0)", None),
        ("number", "1", "unknown(1)", None),
        ("number", "bad-reference", "1", None),
    ],
)
def test_local_checks(student_client, exercise, kind, reference, answer, verdict):
    step = exercise.steps.first()
    step.answer_type, step.reference_answer = kind, reference
    step.save()
    send(student_client, step, 1, answer=answer)
    assert list(Attempt.objects.values_list("verdict", flat=True)) == ([verdict] if verdict else [])


@pytest.fixture
def single_choice(exercise):
    step = exercise.steps.first()
    step.answer_type = "choice"
    step.reference_answer = ""
    step.choice_options = [
        {"text": "Вариант А", "correct": False},
        {"text": "Вариант Б", "correct": True},
        {"text": "Вариант В", "correct": False},
    ]
    step.save()
    return step


@pytest.mark.parametrize("solved", [True, False])
def test_single_choice_closes_on_first_valid_answer(student_client, single_choice, solved):
    step = single_choice
    url = "/materials/1/exercises/7/"
    for headers in ({}, HX):
        start = student_client.get(url, headers=headers).content.decode()
        assert start.count('type="radio"') == 3 and "Попытка 1 из 1" in start
        assert "У тебя одна попытка" in start and "три попытки" not in start
        assert "choice-review" not in start and "PRIVATE_SOLUTION" not in start
    send(student_client, step, 2, choice=1)
    for invalid in [[], ["0", "1"], ["1", "1"], ["3"]]:
        assert "Выбери вариант" in send(student_client, step, 1, choice=invalid)
    assert not Attempt.objects.exists() and not SolutionView.objects.exists()

    choice = 1 if solved else 0
    html = send(student_client, step, 1, choice=choice)
    for result in [
        html,
        student_client.get(url).content.decode(),
        send(student_client, step, 2, choice=1),
    ]:
        assert 'name="choice"' not in result and "PRIVATE_SOLUTION" in result
        review = result.split('class="choice-review"')[1].split("</ul>")[0]
        assert review.count("<li ") == 3 and review.count("Твой выбор") == 1
        assert review.index("Вариант А") < review.index("Вариант Б") < review.index("Вариант В")
        assert ("Твой выбор · верно" in review) == solved
        assert ("Верный ответ" in review) != solved
        assert ("Попытка использована" in result) != solved
        assert ("Решение понятно" in result) != solved
        assert ("Разбор решения" in result) == solved
        assert ("FUTURE_PROMPT" in result) == solved
    send(student_client, step, 1, choice=1 - choice)
    assert Attempt.objects.get().selected == [choice]
    if solved:
        assert not SolutionView.objects.exists()
    else:
        reveal = SolutionView.objects.get()
        assert reveal.confirmed_at is None
        confirmed = student_client.post(confirm(step), headers=HX).content.decode()
        assert "FUTURE_PROMPT" in confirmed and "Твой выбор · неверно" in confirmed
        reveal.refresh_from_db()
        assert reveal.confirmed_at >= reveal.created_at


def test_existing_wrong_single_choice_reveals_on_return(student_client, student, single_choice):
    step = single_choice
    Attempt.objects.create(student=student, step=step, number=1, verdict="wrong", selected=[0])
    with patch("apps.learning.views.render", side_effect=RuntimeError), pytest.raises(RuntimeError):
        student_client.get("/materials/1/exercises/7/")
    assert not SolutionView.objects.exists()
    html = send(student_client, step, 2, choice=1)
    assert "Решение понятно" in html and "FUTURE_PROMPT" not in html
    assert Attempt.objects.get().selected == [0]
    assert "FUTURE_PROMPT" in student_client.post(confirm(step), headers=HX).content.decode()


@pytest.mark.parametrize("automatic", [False, True])
def test_legacy_reveal_waits_for_visible_practice(
    student_client, student, single_choice, automatic
):
    step = single_choice
    Attempt.objects.create(student=student, step=step, number=1, verdict="wrong", selected=[0])

    def assistant_step():
        material = context.section_material(student, step.problem.section, "7")
        return material["exercises"][0]["steps"][0]

    html = student_client.get("/materials/1/").content.decode()
    assert "data-deferred-solution" in html
    assert "PRIVATE_SOLUTION" not in html and "option-correct" not in html
    assert "FUTURE_PROMPT" not in html and "Решение понятно" not in html
    assert not SolutionView.objects.exists()
    assert assistant_step()["status"] == "hint_only" and "solution" not in assistant_step()

    endpoint = "/materials/1/views/"
    data = {"problem": 7, "automatic": int(automatic)}
    headers = {"HX-Request": "true"}
    with patch("apps.learning.views.render", side_effect=RuntimeError), pytest.raises(RuntimeError):
        student_client.post(endpoint, data, headers=headers)
    assert not SolutionView.objects.exists()
    assert PageView.objects.get().page == PageView.Page.THEORY

    html = student_client.post(endpoint, data, headers=headers).content.decode()
    assert "PRIVATE_SOLUTION" in html and "Решение понятно" in html
    assert "FUTURE_PROMPT" not in html and "answer-form" not in html
    assert PageView.objects.get(problem=step.problem).automatic == automatic
    assert assistant_step()["status"] == "revealed"
    reveal = SolutionView.objects.get()
    assert reveal.step == step and reveal.confirmed_at is None
    student_client.get("/materials/1/exercises/7/")
    assert SolutionView.objects.get().created_at == reveal.created_at
    assert "FUTURE_PROMPT" in student_client.post(confirm(step), headers=HX).content.decode()


def test_plain_start_redirect_does_not_record_legacy_reveal(student_client, student, single_choice):
    Attempt.objects.create(student=student, step=single_choice, number=1, verdict="wrong")
    response = student_client.post("/materials/1/exercises/7/", {"action": "start"})
    assert response.status_code == 302 and not SolutionView.objects.exists()
    assert "PRIVATE_SOLUTION" in student_client.get(response.url).content.decode()
    assert SolutionView.objects.get().step == single_choice


def test_multiple_choice_and_repeat_after_timeout(student_client, exercise):
    step = exercise.steps.first()
    step.answer_type = "choice"
    step.choice_options = [
        {"text": label, "correct": index != 1}
        for index, label in enumerate(["Первый", "Второй", "Третий"])
    ]
    step.save()
    html = student_client.get("/materials/1/").content.decode()
    assert html.count('type="checkbox"') == 3
    assert "checked" not in html and '"correct"' not in html
    for invalid in [[], ["0", "4"], ["-1"], ["bad"]]:
        send(student_client, step, 1, choice=invalid)
    assert not Attempt.objects.exists()
    html = send(student_client, step, 1, choice=["0", "1"])
    assert "Попытка 2 из 3" in html and "choice-review" not in html
    assert "option-correct" not in html and "PRIVATE_SOLUTION" not in html
    send(student_client, step, 2, choice=["1", "0"])
    assert Attempt.objects.count() == 1
    Attempt.objects.update(created_at=timezone.now() - timedelta(seconds=31))
    send(student_client, step, 2, choice=["1", "0"])
    html = send(student_client, step, 3, choice=["2", "0"])
    assert Attempt.objects.get(number=3).verdict == "correct"
    assert html.count("Твой выбор · верно") == 2 and 'type="checkbox"' not in html
    assert "Второй" in html.split('class="choice-review"')[1].split("</ul>")[0]
    assert not SolutionView.objects.exists()


def test_preview_is_sanitised_and_has_no_side_effects(student_client):
    url = reverse("answer_preview")
    html = student_client.post(
        url,
        {
            "kind": "free_form",
            "answer": "<script>alert(1)</script> ![x](evil) **тест** $x$",
        },
    ).content.decode()
    assert "<strong>тест</strong>" in html and "$x$" in html
    assert "script" not in html and "img" not in html
    html = student_client.post(url, {"kind": "vector", "answer": "(1; 1/2)"}).content.decode()
    assert r"\frac{1}{2}" in html
    html = student_client.post(
        url, {"kind": "mean_counter", "value": ["0", "1/2", "", "2,5", ""]}
    ).content.decode()
    assert r"\frac{1}{2}" in html and r"2{,}5" in html and html.count(r"\dots") == 2
    assert not student_client.post(url, {"kind": "numbers", "value": ["?", "1"]}).content
    assert not student_client.post(url, {"kind": "number", "answer": "2+2"}).content
    assert not student_client.post(url, {"kind": "numbers", "value": ["2+2", "1"]}).content
    assert not Attempt.objects.exists() and not PageView.objects.exists()


def test_staff_and_anonymous_cannot_submit(client, admin_client_staff, student_client, exercise):
    step = exercise.steps.first()
    resume = reverse("exercise", args=[exercise.section.number, exercise.number])
    for path in [endpoint(step, 1), confirm(step)]:
        response = client.post(path)
        assert response.status_code == 302
        assert response.url == f"{reverse('login')}?next={resume}"
        assert admin_client_staff.post(path).status_code == 404
        assert student_client.get(path).status_code == 405
    assert not Attempt.objects.exists()
    assert not SolutionView.objects.exists()


@pytest.fixture
def grader(settings):
    settings.OPENAI_API_KEY = "test-key"
    with patch("apps.ai.grading.OpenAI") as factory:
        yield factory.return_value.__enter__.return_value.responses.create


def graded(verdict):
    details = SimpleNamespace(cached_tokens=100, cache_write_tokens=200)
    return SimpleNamespace(
        id="response-id",
        _request_id="request-id",
        model="gpt-6.1-terra",
        status="completed",
        usage=SimpleNamespace(input_tokens=1000, input_tokens_details=details, output_tokens=200),
        output_text=json.dumps(
            {"verdict": verdict, "feedback": "Подумай о $x$.", "note": "analysis"}
        ),
    )


PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("kind", ["number", "free_form"])
def test_failed_render_preserves_turn_and_billed_usage(student_client, exercise, grader, kind):
    exercise.steps.filter(number=2).delete()
    step = exercise.steps.get()
    step.answer_type = kind
    step.save()

    def grade(**kwargs):
        assert not connections["default"].in_atomic_block
        return graded("correct")

    grader.side_effect = grade
    with (
        patch("apps.learning.views.render", side_effect=RuntimeError("template failed")),
        pytest.raises(RuntimeError, match="template failed"),
    ):
        send(student_client, step, 1, answer="42")
    assert not Attempt.objects.exists()
    assert SectionProgress.objects.get().finished_at is None
    assert not GradingReservation.objects.exists()
    if kind == "free_form":
        assert AIUsage.objects.get().cost_usd == Decimal("0.001955")
    else:
        assert not AIUsage.objects.exists()

    assert "Верно" in send(student_client, step, 1, answer="42")
    assert Attempt.objects.get().number == 1
    assert SectionProgress.objects.get().finished_at


def test_ai_feedback_usage_and_confidentiality(exercise, student_client, grader):
    step = exercise.steps.first()
    step.answer_type = "free_form"
    step.grading_criteria = "PRIVATE_CRITERIA"
    step.save()
    grader.return_value = graded("partial")
    html = send(student_client, step, 1, answer="первый ⊙ α")
    assert "Частично верно" in html and "PRIVATE_SOLUTION" not in html and "analysis" not in html
    payload = grader.call_args.kwargs
    assert payload["store"] is False
    content = payload["input"][0]["content"]
    assert len(content) == 1 and content[0]["type"] == "input_text"
    assert json.loads(content[0]["text"])["student_answer"] == "первый ⊙ α"
    assert "PRIVATE_SOLUTION" in content[0]["text"] and "FUTURE_PROMPT" not in content[0]["text"]
    assert "PRIVATE_CRITERIA" in content[0]["text"] and "PRIVATE_CRITERIA" not in html
    assert "student01" not in content[0]["text"]
    row = Attempt.objects.get()
    assert row.ai_usage.request_id == "request-id" and row.note == "analysis"
    assert row.ai_usage.cost_usd == Decimal("0.001955")
    assert not GradingReservation.objects.exists()
    assert row.photo is None and not row.photo_type
    send(student_client, step, 2, answer="первый ⊙ α")
    assert grader.call_count == 1
    send(student_client, step, 2, answer="второй")
    html = send(student_client, step, 3, answer="третий")
    assert "PRIVATE_SOLUTION" in html and "FUTURE_PROMPT" not in html
    assert "PRIVATE_CRITERIA" not in html


def test_legacy_photo_remains_private(student, exercise, student_client):
    row = Attempt.objects.create(
        student=student,
        step=exercise.steps.first(),
        number=1,
        verdict="correct",
        photo=PNG,
        photo_type="image/png",
    )
    url = reverse("answer_photo", args=[row.pk])
    response = student_client.get(url)
    assert response.content == PNG and "no-store" in response["Cache-Control"]
    student_client.force_login(User.objects.create_user("another"))
    assert student_client.get(url).status_code == 404


def test_uploads_disabled_before_grading(student_client, exercise, grader):
    step = exercise.steps.first()
    step.answer_type = "free_form"
    step.save()
    for headers in ({}, HX):
        html = student_client.get("/materials/1/exercises/7/", headers=headers).content.decode()
        assert 'type="file"' not in html and "Прикрепить фото" not in html
        assert "multipart/form-data" not in html
        assert all(f"Скопировать знак {symbol}" in html for symbol in "⊕⊙αβ")
    for answer in ("", "Текст"):
        photo = SimpleUploadedFile("test.png", PNG, "image/png")
        result = send(student_client, step, 1, answer=answer, photo=photo)
        assert "Загрузка файлов отключена" in result
    assert "Напиши решение" in send(student_client, step, 1, answer="")
    grader.assert_not_called()
    assert not Attempt.objects.exists()
    assert not GradingReservation.objects.exists()


def test_grader_failures_preserve_turn(student_client, exercise, grader, settings):
    step = exercise.steps.first()
    step.answer_type = "free_form"
    step.save()
    settings.OPENAI_API_KEY = ""
    assert "недоступна" in send(student_client, step, 1, answer="a")
    settings.OPENAI_API_KEY = "test"
    settings.AI_MONTHLY_BUDGET_USD = 0.001
    assert "недоступна" in send(student_client, step, 1, answer="a")
    grader.assert_not_called()
    settings.AI_MONTHLY_BUDGET_USD = 1
    grader.side_effect = OpenAIError("offline")
    assert "недоступна" in send(student_client, step, 1, answer="a")
    assert not AIUsage.objects.exists() and not GradingReservation.objects.exists()
    grader.side_effect = None
    grader.return_value = graded("unreadable")
    assert "Не удалось прочитать" in send(student_client, step, 1, answer="b")
    grader.return_value = graded("wrong")
    grader.return_value.output_text = "invalid"
    assert "недоступна" in send(student_client, step, 1, answer="c")
    assert not Attempt.objects.exists()
    assert AIUsage.objects.count() == 2
    settings.GRADING_DAILY_LIMIT = 2
    assert "недоступна" in send(student_client, step, 1, answer="d")
    assert grader.call_count == 3
    assert not GradingReservation.objects.exists()


def test_pending_calls_reserve_budget_for_everyone(student, settings, grader):
    settings.AI_MONTHLY_BUDGET_USD = 0.02
    hold = usage.reserve(student, 1000)
    other = User.objects.create_user("other")
    with pytest.raises(usage.GradingUnavailableError):
        usage.reserve(other, 1000)
    hold.delete()
    assert usage.reserve(other, 1000)


def test_openai_sdk_quota_error_preserves_turn_and_allows_recovery(
    student_client, exercise, settings, caplog
):
    """Run the real SDK's request/response conversion against an offline transport."""
    settings.OPENAI_API_KEY = "test-key"
    step = exercise.steps.first()
    step.answer_type = "free_form"
    step.save()
    quota = {
        "error": {
            "message": "PRIVATE_PROVIDER_DETAIL",
            "code": "credit_balance_exhausted",
            "type": "insufficient_quota",
        }
    }
    success = {
        "id": "resp_test",
        "object": "response",
        "status": "completed",
        "model": settings.GRADER_MODEL,
        "output": [
            {
                "type": "message",
                "id": "msg_test",
                "role": "assistant",
                "status": "completed",
                "content": [
                    {
                        "type": "output_text",
                        "annotations": [],
                        "text": graded("correct").output_text,
                    }
                ],
            }
        ],
        "usage": {
            "input_tokens": 100,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens": 20,
            "output_tokens_details": {"reasoning_tokens": 0},
            "total_tokens": 120,
        },
    }

    def respond(request, **kwargs):
        body = json.loads(request.content)
        assert request.url.path == "/v1/responses"
        assert body["model"] == settings.GRADER_MODEL and body["store"] is False
        assert body["text"]["format"]["type"] == "json_schema"
        return httpx.Response(status, json=payload, request=request)

    with patch.object(httpx.Client, "send", side_effect=respond) as transport:
        status, payload = 429, quota
        html = send(student_client, step, 1, answer="PRIVATE_WORK")
        assert "недоступна" in html and "credit_balance_exhausted" not in html
        assert "credit_balance_exhausted" in caplog.text
        for secret in ("PRIVATE_PROVIDER_DETAIL", "PRIVATE_WORK", "test-key"):
            assert secret not in caplog.text
        assert not Attempt.objects.exists() and not AIUsage.objects.exists()
        assert not GradingReservation.objects.exists()
        status, payload = 200, success
        html = send(student_client, step, 1, answer="PRIVATE_WORK")
        assert "Верно" in html and "FUTURE_PROMPT" in html
        assert Attempt.objects.get().number == 1
        assert AIUsage.objects.get().request_id == "resp_test"
        assert transport.call_count == 2


def test_mean_exercise_progress_and_private_criteria(student_client, grader):
    call_command("import_content", settings.CONTENT_DIR)
    problem = Problem.objects.get(section__number=1, number=3)
    warmup, proof, counter, zero, numbers, opposite = problem.steps.all()
    url = "/materials/1/exercises/3/"
    assert student_client.post(url, {"action": "start"}).url == url
    for headers in [{}, HX]:
        html = student_client.get(url, headers=headers).content.decode()
        assert "Пункт 1 из 6" in html and html.count("data-number") == 2
        assert 'name="answer"' not in html
        assert "Напиши решение здесь" not in html
        assert html.count("data-copy-symbol") == (0 if headers else 4)
        assert "Самостоятельно —" not in html and "С решением —" not in html
        assert "Докажи, что операция" not in html and "Сложи числа обычным способом" not in html
        assert "Засчитай" not in html and "Приведи пример" not in html
    html = send(student_client, warmup, 1, value_1="8", value_2="")
    assert "Поле 2" in html and not Attempt.objects.exists()
    html = send(student_client, warmup, 1, value_1="8", value_2="1")
    assert "Частично верно" in html and "Пункт 2 из 6" not in html
    html = send(student_client, warmup, 2, value_1="8", value_2="0,5")
    assert "Пункт 2 из 6" in html and "Скопировать знак ⊕" in html
    for page in [html, student_client.get(url).content.decode()]:
        assert 'placeholder="Напиши решение здесь.' in page and "Например, x^2 + y = 0" in page
        assert "Для LaTeX используй $…$." in page
    assert "запиши равенство" in html and "[+]" in html
    assert "Попытка 1 из 3" in html and "Ставь partial" not in html
    assert r"x \oplus y = y \oplus x" not in html
    grader.assert_not_called()
    grader.return_value = graded("partial")
    html = send(student_client, proof, 1, answer="Коммутативность сложения действительных чисел")
    task = json.loads(grader.call_args.kwargs["input"][0]["content"][0]["text"])
    assert task["grading_criteria"] == proof.grading_criteria
    assert task["current_step"]["prompt"] == proof.prompt
    assert task["previous_steps"] == [{"title": warmup.title, "prompt": warmup.prompt}]
    assert "Попытка 2 из 3" in html and "Аксиома ассоциативности" not in html
    assert "Ставь partial" not in html and r"x \oplus y = y \oplus x" not in html
    grader.return_value = graded("correct")
    equation = "x[+]y = (x+y)/2 = (y+x)/2 = y[+]x"
    html = send(student_client, proof, 2, answer=equation)
    task = json.loads(grader.call_args.kwargs["input"][0]["content"][0]["text"])
    assert task["student_answer"] == equation and equation in html
    assert "Аксиома ассоциативности" in html and html.count("data-number") == 5
    assert "Засчитай" not in html and "Один из возможных" not in html
    triple = dict(x="-1", y="0", z="3")
    for rhs in ("", "word", "1/0", "2+2"):
        html = send(student_client, counter, 1, **triple, lhs="5/4", rhs=rhs)
        assert "Правая часть" in html and not counter.attempt_set.exists()
    same = dict(x="2", y="4", z="2", lhs="2,5", rhs="5/2")
    html = send(student_client, counter, 1, **same)
    assert "совпадают" in html and "Пункт 4 из 6" not in html
    assert "уже проверен" in send(student_client, counter, 2, **same)
    html = send(student_client, counter, 2, **triple, lhs="1,25", rhs="0")
    assert "Проверь правую часть" in html and "Последняя попытка" in html
    html = send(student_client, counter, 3, **triple, lhs="1,25", rhs="1/4")
    assert "Роль нуля" in html and not SolutionView.objects.exists()
    assert "Скопировать знак ⊕" in html
    assert grader.call_count == 2
    html = send(student_client, zero, 1, answer="Нет, среднее двух и нуля равно одному.")
    assert "Поиск нейтрального элемента" in html and html.count("data-number") == 2
    assert "одним и тем же" not in html and "Противоположный элемент" not in html
    for turn in (1, 2, 3):
        html = send(student_client, numbers, turn, value_1="5", value_2=str(turn))
        assert "Частично верно" in html
        assert "одним и тем же" not in html and "Противоположный элемент" not in html
    assert "Решение понятно" in html and numbers.solution.splitlines()[0] in html
    assert grader.call_count == 3
    student_client.post(confirm(numbers))
    html = student_client.get(url).content.decode()
    assert html.index("одним и тем же") < html.index("Противоположный элемент")
    assert "Скопировать знак ⊕" in html
    html = send(student_client, opposite, 1, answer="Нет, так как нет нейтрального элемента.")
    assert ASSISTED_MESSAGE in html
    assert ASSISTED_MESSAGE in student_client.get(url).content.decode()
    assert grader.call_count == 4
    task = json.loads(grader.call_args.kwargs["input"][0]["content"][0]["text"])
    assert task["grading_criteria"] == opposite.grading_criteria
    assert len(task["previous_steps"]) == 5
    assert bool(SectionProgress.objects.get().finished_at) == (
        problem.section.problems.count() == 1
    )


@pytest.mark.parametrize(
    "values, verdict",
    [
        (("2", "4", "8", "11/2", "4"), "correct"),
        (("0", "0", "1/2", "0,25", "0.125"), "correct"),
        (("0", "0", "0", "0", "0"), "partial"),
        (("1", "3", "1", "1.501", "1.499"), "wrong"),
        (("2", "4", "8", "4", "11/2"), "wrong"),
        (("2", "4", "8", "5", "4"), "partial"),
    ],
)
def test_counterexample_requires_two_correct_unequal_sides(
    student_client, exercise, values, verdict
):
    step = exercise.steps.first()
    step.answer_type = "mean_counter"
    step.save()
    send(student_client, step, 1, **dict(zip(("x", "y", "z", "lhs", "rhs"), values, strict=True)))
    assert Attempt.objects.get().verdict == verdict


@pytest.mark.parametrize(
    "values, verdict",
    [
        (("2", "0", "0", "2", "1"), "correct"),
        (("0", "-2", "3", "0", "1"), "correct"),
        (("1/2", "2", "-1", "1", "1,5"), "correct"),
        (("-2", "2", "1", "-8", "-5"), "correct"),
        (("1", "2", "3", "6", "6"), "partial"),
        (("1", "2", "3", "6.001", "5.999"), "wrong"),
        (("2", "1", "3", "10", "10"), "partial"),
        (("2", "1", "3", "9", "10"), "wrong"),
    ],
)
def test_distributivity_counterexample(student_client, exercise, values, verdict):
    step = exercise.steps.first()
    step.answer_type = "dist_counter"
    step.save()
    fields = dict(zip(("alpha", "x", "y", "lhs", "rhs"), values, strict=True))
    send(student_client, step, 1, **fields)
    assert Attempt.objects.get().verdict == verdict
    assert not AIUsage.objects.exists()


@pytest.mark.parametrize("solved", [True, False])
def test_property_names_only_after_success_or_reveal(student_client, solved):
    call_command("import_content", settings.CONTENT_DIR)
    problem = Problem.objects.get(section__number=1, number=1)
    url = "/materials/1/exercises/1/"
    student_client.post(url, {"action": "start"})
    first, second, matching, last = problem.steps.all()
    send(student_client, first, 1, choice=1)
    html = send(student_client, second, 1, choice=2)
    assert "property-table" not in html and "Дистрибутивность II" not in html
    assert html.count("data-number") == 4
    for turn in (1, 2, 3):
        answer = "7" if solved and turn == 3 else str(turn)
        html = send(
            student_client, matching, turn, value_1=answer, value_2="8", value_3="5", value_4="6"
        )
        if turn < 3:
            assert "property-table" not in html and "Дистрибутивность II" not in html
    for content in [html, student_client.get(url, headers=HX).content.decode()]:
        assert content.count("property-table") == 1
        assert all(name in content for name in matching.property_names)
        assert ("Решение понятно" in content) != solved
        assert (last.prompt in content) == solved


def test_two_calculations_and_choice_share_one_turn(student_client):
    call_command("import_content", settings.CONTENT_DIR)
    url = "/materials/1/exercises/2/"
    student_client.post(url, {"action": "start"})
    step = Problem.objects.get(section__number=1, number=2).steps.first()
    html = send(student_client, step, 1, value_1="11", value_2="11")
    assert "Выбери вариант ответа" in html
    html = send(student_client, step, 1, value_1="11", value_2="", choice=1)
    assert "Поле 2" in html and not Attempt.objects.exists()
    html = send(student_client, step, 1, value_1="11", value_2="11", choice=0)
    assert "Частично верно" in html and "Новый ноль" not in html
    assert "Попытка 2 из 3" in html and "choice-review" not in html
    html = send(student_client, step, 2, value_1="11", value_2="10", choice=1)
    assert "Частично верно" in html and "Новый ноль" not in html
    for value in ("22/2", "5+6"):
        html = send(student_client, step, 3, value_1="11", value_2=value, choice=1)
        assert "Поле 2" in html and Attempt.objects.count() == 2
        assert not SolutionView.objects.exists()
    html = send(student_client, step, 3, value_1="11", value_2="11", choice=1)
    assert "Новый ноль" in html and "Пункт 2 из 4" in html
    assert "Твой выбор · верно" in html
    assert Attempt.objects.count() == 3 and Attempt.objects.last().selected == [1]
    assert not SolutionView.objects.exists() and not AIUsage.objects.exists()


def test_mixed_solution_has_both_values_and_the_choice(student_client):
    call_command("import_content", settings.CONTENT_DIR)
    student_client.post("/materials/1/exercises/2/", {"action": "start"})
    step = Problem.objects.get(section__number=1, number=2).steps.first()
    for turn in (1, 2, 3):
        html = send(student_client, step, turn, value_1=str(turn), value_2="10", choice=0)
        if turn < 3:
            assert "Мы проверили только одну тройку" not in html
    solution = html.split('class="solution stack"')[1]
    assert solution.count("$11$") == 2 and "Нет" in solution
    assert "Решение понятно" in solution and "Новый ноль" not in html
    assert "Новый ноль" in student_client.post(confirm(step), headers=HX).content.decode()


def test_real_course_can_be_completed_with_mocked_grading(student_client, grader):
    call_command("import_content", settings.CONTENT_DIR)
    grader.return_value = graded("correct")
    for problem in Problem.objects.all():
        url = reverse("exercise", args=[problem.section.number, problem.number])
        if not SectionProgress.objects.filter(section=problem.section).exists():
            student_client.post(url, {"action": "start"}, headers=HX)
        else:
            student_client.get(url)
        for step in problem.steps.all():
            if step.answer_type == "choice":
                selected = [i for i, o in enumerate(step.choice_options) if o["correct"]]
                send(student_client, step, 1, choice=selected)
            elif step.answer_type == "mean_counter":
                send(student_client, step, 1, x="1", y="2", z="3", lhs="9/4", rhs="7/4")
            elif step.answer_type == "dist_counter":
                send(student_client, step, 1, alpha="2", x="3", y="4", lhs="16", rhs="15")
            elif step.answer_type == "numbers_choice":
                send(student_client, step, 1, value_1="11", value_2="11", choice=1)
            elif step.answer_type == "numbers":
                values = step.reference_answer.strip("()").split(";")
                fields = {f"value_{i}": value.strip() for i, value in enumerate(values, 1)}
                send(student_client, step, 1, **fields)
            elif step.answer_type in ("number", "vector"):
                send(student_client, step, 1, answer=step.reference_answer)
            else:
                send(student_client, step, 1, answer="доказательство")
        finished = student_client.get(url, headers=HX).content.decode()
        assert finished.count("Разбор решения") == problem.steps.count()
        assert "Решение понятно" not in finished
    student_client.get("/materials/4/")
    assert not SolutionView.objects.exists()
    assert "Пройдено разделов: 3 из 3" in student_client.get("/").content.decode()
    assert student_client.get("/materials/").url == "/materials/1/"
    assert Attempt.objects.count() == ProblemStep.objects.count()
    assert AIUsage.objects.count() == ProblemStep.objects.filter(answer_type="free_form").count()
    call_command("import_content", settings.CONTENT_DIR)
    assert SectionProgress.objects.filter(finished_at__isnull=False).count() == 3


@pytest.mark.django_db(transaction=True)
def test_simultaneous_different_answers_use_only_one_turn(student_client, exercise):
    first = exercise.steps.first()

    def post(value):
        try:
            from django.test import Client

            client = Client()
            client.cookies = student_client.cookies.copy()
            return client.post(endpoint(first, 1), {"answer": value}, headers=HX).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(post, ["1", "2"])) == [200, 200]
    assert Attempt.objects.count() == 1


def test_custom_model_needs_explicit_prices(settings, student, grader):
    settings.GRADER_MODEL = "custom"
    with pytest.raises(usage.GradingUnavailableError):
        usage.reserve(student, 1000)
    settings.GRADER_RATES_USD = tuple(map(Decimal, ("2", "1", "3", "7")))
    assert usage.cost(1000, 100, 200, 300) == Decimal("0.0042")
    assert usage.reserve(student, 1000)


def test_added_step_reopens_completed_exercise(student_client, tmp_path):
    import shutil

    folder = tmp_path / "course"
    shutil.copytree(settings.CONTENT_DIR, folder)
    path = folder / "problems/1.md"
    path.write_text(
        "## Задача 1\n\nраздел: 1\n\n### Условие\n\nСвойства операции.\n"
        + "".join(
            f"\n### Шаг {i}. Свойство\n\nВыполняется ли свойство?\n\n"
            "#### Ответ\n\nтип: выбор\n- [x] Да\n- [ ] Нет\n\n#### Решение\n\nДа.\n"
            for i in range(1, 5)
        )
    )
    call_command("import_content", folder)
    problem = Problem.objects.get(section__number=1)
    student_client.post("/materials/1/exercises/1/", {"action": "start"})
    for step in problem.steps.all():
        send(
            student_client,
            step,
            1,
            choice=[i for i, o in enumerate(step.choice_options) if o["correct"]],
        )
    assert SectionProgress.objects.get().finished_at
    original = path.read_text()
    with path.open("a") as out:
        out.write(
            "\n\n### Шаг 5. Проверка\n\nВычисли $1+1$.\n\n"
            "#### Ответ\n\nтип: число\n2\n\n#### Решение\n\n2\n"
        )
    call_command("import_content", folder)
    assert not SectionProgress.objects.get().finished_at
    assert Attempt.objects.count() == 4
    html = student_client.get("/materials/1/exercises/1/").content.decode()
    assert "Пункт 5 из 5" in html and "Попытка 1 из 3" in html

    path.write_text(original)
    call_command("import_content", folder)
    assert SectionProgress.objects.get().finished_at


def test_removing_exercises_rechecks_remaining_progress_per_student(student):
    course = read_content(settings.CONTENT_DIR, [])
    replace_content(*course)
    section = Section.objects.get(number=1)
    first = section.problems.get(number=1)
    waiting = User.objects.create_user("waiting")
    for user in (student, waiting):
        SectionProgress.objects.create(student=user, section=section, practice_started=True)
        *solved, last = first.steps.all()
        for step in solved:
            Attempt.objects.create(student=user, step=step, number=1, verdict="correct")
        for turn in (1, 2, 3):
            Attempt.objects.create(student=user, step=last, number=turn, verdict="wrong")
        SolutionView.objects.create(
            student=user, step=last, confirmed_at=timezone.now() if user == student else None
        )

    # Leave only the first exercise, then turn the section into reading only.
    _, _, sections = course
    _, problems = sections[0]
    del problems[1:]
    replace_content(*course)
    finished = SectionProgress.objects.get(student=student).finished_at
    assert finished
    assert SectionProgress.objects.get(student=waiting).finished_at is None
    replace_content(*course)
    assert SectionProgress.objects.get(student=student).finished_at == finished
    problems.clear()
    replace_content(*course)
    assert SectionProgress.objects.get(student=waiting).finished_at is None


def test_prepended_warmup_keeps_the_five_existing_steps(student_client, student):
    intro, definitions, sections = read_content(settings.CONTENT_DIR, [])
    _, problems = sections[0]
    steps = next(steps for problem, steps in problems if problem["number"] == 3)
    steps.pop(0)
    for step in steps:
        step["number"] -= 1
    replace_content(intro, definitions, sections)
    problem = Problem.objects.get(section__number=1, number=3)
    original = list(problem.steps.all())
    for step in ProblemStep.objects.filter(problem__section=problem.section):
        Attempt.objects.create(student=student, step=step, number=1, verdict="correct")
    SectionProgress.objects.create(
        student=student, section=problem.section, practice_started=True, finished_at=timezone.now()
    )
    call_command("import_content", settings.CONTENT_DIR)
    warmup, *rest = problem.steps.all()
    assert rest == original
    assert not SectionProgress.objects.get().finished_at
    assert not warmup.attempt_set.exists()
    assert "Пункт 2 из 6" not in student_client.get("/materials/1/exercises/3/").content.decode()
    html = send(student_client, warmup, 1, value_1="8", value_2="1/2")
    assert "Упражнение решено самостоятельно" in html
    assert SectionProgress.objects.get().finished_at
    call_command("import_content", settings.CONTENT_DIR)
    assert list(problem.steps.all()) == [warmup, *original]
    assert Attempt.objects.filter(step__problem=problem).count() == 6
    assert SectionProgress.objects.get().finished_at


def test_warmup_solution_and_confirmation(student_client):
    call_command("import_content", settings.CONTENT_DIR)
    warmup = Problem.objects.get(section__number=1, number=3).steps.first()
    student_client.post("/materials/1/exercises/3/", {"action": "start"})
    for turn in (1, 2, 3):
        html = send(student_client, warmup, turn, value_1="16", value_2=str(turn))
        assert "Пункт 2 из 6" not in html
        assert ("Сложи числа обычным способом" in html) == (turn == 3)
    assert r"\frac{6+10}{2}" in html and r"\frac{-3+4}{2}" in html
    html = student_client.post(confirm(warmup), headers=HX).content.decode()
    assert "Пункт 2 из 6" in html and "Скопировать знак ⊕" in html


def test_changed_format_preserves_history_and_reopens_completed_step(student_client, student):
    call_command("import_content", settings.CONTENT_DIR)
    problem = Problem.objects.get(section__number=1, number=3)
    prior = problem.steps.first()
    prior.answer_type = "choice"
    prior.prompt = "Old question"
    prior.save()
    old_attempt = Attempt.objects.create(
        student=student, step=prior, number=1, verdict="correct", answer="Да"
    )
    SectionProgress.objects.create(
        student=student, section=problem.section, practice_started=True, finished_at=timezone.now()
    )
    call_command("import_content", settings.CONTENT_DIR)
    assert SectionProgress.objects.get().finished_at is None
    assert problem.steps.count() == 6 and problem.steps.first().pk != prior.pk
    old_attempt.refresh_from_db()
    assert old_attempt.step.retired_at and old_attempt.step.prompt == "Old question"
    html = send(student_client, prior, 1, choice="0")
    assert "Пункт 1 из 6" in html and "Попытка 1 из 3" in html and "Old question" not in html
    assert Attempt.objects.count() == 1
