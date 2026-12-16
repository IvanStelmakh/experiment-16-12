import shutil
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.content.models import Definition, Intro, Problem, Section
from apps.content.rendering import render_markdown
from apps.learning.models import Attempt, IntroAcknowledgement, PageView, SectionProgress


@pytest.fixture(autouse=True)
def course(db):
    call_command("import_content", settings.CONTENT_DIR)


def test_overview_and_resume(student_client, student):
    home = student_client.get("/")
    assert home.content.count(b'<details class="definition">') == 10
    assert "Пройдено разделов: 0 из 3" in home.content.decode()
    assert "Задача лонгрида" in home.content.decode()
    assert student_client.get("/materials/").url == "/materials/1/"
    assert list(PageView.objects.values_list("page", flat=True)) == ["home"]
    student_client.get("/materials/1/")
    SectionProgress.objects.update(finished_at=timezone.now())
    assert student_client.get("/materials/").url == "/materials/2/"
    for section in Section.objects.exclude(number__in=[1, 4]):
        SectionProgress.objects.create(student=student, section=section, finished_at=timezone.now())
    assert student_client.get("/materials/").url == "/materials/1/"


def test_materials_intro_reuses_home_text_and_leaves_progress_alone(student_client, student):
    endpoint = reverse("introduction")
    intro = Intro.objects.get()
    intro.text += "\n\nТекст после обновления."
    intro.save()
    text = render_markdown(intro.text)
    html = student_client.get(endpoint).content.decode()
    assert text in html
    assert '<h1 class="h2">Введение</h1>' in html
    assert f'href="{endpoint}" aria-current="page"' in html
    assert 'id="practice"' not in html and 'class="reader-tabs"' not in html
    assert 'href="/materials/1/">Следующий раздел' in html
    view = PageView.objects.get(student=student)
    assert view.page == PageView.Page.INTRO and view.section is None and view.problem is None
    assert not SectionProgress.objects.exists()
    assert not IntroAcknowledgement.objects.exists()
    assert student_client.get("/materials/").url == "/materials/1/"
    home = student_client.get("/").content.decode()
    assert text in home and "Пройдено разделов: 0 из 3" in home


def test_materials_navigation_lists_intro_first_and_marks_current_section(student_client):
    for path in ["/materials/2/", "/materials/2/exercises/1/", "/materials/4/"]:
        html = student_client.get(path).content.decode()
        assert 'aria-controls="sections" aria-expanded="true"' in html
        assert html.count('class="section-link"') == 5
        assert html.index('href="/materials/intro/"') < html.index('href="/materials/1/"')
        section_url = path.split("exercises/")[0]
        assert f'href="{section_url}" aria-current="page"' in html


def test_glossary_has_separate_topic_lists_with_longread_excerpts(student_client):
    html = student_client.get("/").content.decode()
    _, numbers, vectors, spaces = html.split('<div class="definition-topic">')
    assert "Действительные числа" in numbers and "числовой прямой" in numbers
    assert "Аксиомы сложения и умножения" in numbers and "<td>8</td>" in numbers
    assert "Векторы" in vectors and "Произведение вектора на скаляр" in vectors
    assert "Скалярное произведение" not in html
    axioms = Definition.objects.get(topic="Векторы", name="Аксиомы операций над векторами")
    lesson = Section.objects.get(number=2).text
    assert "скалярное произведение" in lesson
    assert axioms.text in lesson and render_markdown(axioms.text) in vectors
    assert all(f"<td>{number}</td>" in vectors for number in range(1, 9))
    assert "Векторные пространства" in spaces and "Алгоритм проверки" in spaces
    assert "Шаг 3." in spaces and "дальнейшую проверку можно прекратить" in spaces
    assert [group.count("<summary>") for group in (numbers, vectors, spaces)] == [2, 6, 2]


def test_intro_stays_open_until_acknowledged_and_can_be_reopened(student_client, student):
    endpoint = reverse("acknowledge_intro")
    for _ in range(2):
        html = student_client.get("/").content.decode()
        assert '<details class="course-intro" open>' in html
        assert html.index("Контекст") < html.index("Задача лонгрида") < html.index("Понятно")
        assert html.index("Понятно") < html.index("Спроси ИИ")
    assert not IntroAcknowledgement.objects.exists()
    assert student_client.post(endpoint, headers={"HX-Request": "true"}).status_code == 204
    first = IntroAcknowledgement.objects.get(student=student).acknowledged_at
    assert student_client.post(endpoint).url == reverse("home")
    assert IntroAcknowledgement.objects.get(student=student).acknowledged_at == first
    assert not SectionProgress.objects.exists()
    assert PageView.objects.count() == 2

    student_client.logout()
    student_client.force_login(student)
    html = student_client.get("/").content.decode()
    assert '<details class="course-intro">' in html
    assert "О лонгриде" in html and "Задача лонгрида" in html
    assert endpoint not in html
    student_client.force_login(User.objects.create_user("student03"))
    assert b'<details class="course-intro" open>' in student_client.get("/").content


def test_intro_requires_authenticated_post(client, student_client, admin_client_staff):
    endpoint = reverse("acknowledge_intro")
    assert client.post(endpoint).status_code == 302
    assert student_client.get(endpoint).status_code == 405
    guide = admin_client_staff.get(reverse("styleguide:index")).content.decode()
    assert "О лонгриде" in guide and endpoint not in guide
    assert not IntroAcknowledgement.objects.exists()


def test_progress_is_per_student_and_survives_revisits(student_client, student):
    student_client.get("/materials/2/")
    conclusion = student_client.get("/materials/4/")
    assert 'id="practice"' not in conclusion.content.decode()
    assert "На главную" in conclusion.content.decode()
    html = conclusion.content.decode()
    assert '<h1 class="h2">Заключение</h1>' in html
    assert html.count('class="book-icon"') == 2
    assert "section-status-4" not in html and "4. Заключение" not in html
    assert PageView.objects.get(section__number=4).page == PageView.Page.THEORY
    progress = SectionProgress.objects.get()
    assert progress.section.number == 2 and progress.finished_at is None
    progress.finished_at = timezone.now()
    progress.save()
    student_client.logout()
    student_client.force_login(student)
    assert "Пройдено разделов: 1 из 3" in student_client.get("/").content.decode()
    student_client.force_login(User.objects.create_user("student03"))
    assert "Пройдено разделов: 0 из 3" in student_client.get("/").content.decode()


def test_adding_exercises_reopens_only_the_changed_section(tmp_path, student_client, student):
    folder = tmp_path / "content"
    shutil.copytree(settings.CONTENT_DIR, folder)
    # Older versions recorded a completion when opening the conclusion.
    progress = SectionProgress.objects.create(
        student=student, section=Section.objects.get(number=4), finished_at=timezone.now()
    )
    assert "Пройдено разделов: 0 из 3" in student_client.get("/").content.decode()
    opened_at = progress.opened_at
    assert progress.finished_at is not None
    for section in Section.objects.exclude(number=4):
        SectionProgress.objects.create(student=student, section=section, finished_at=timezone.now())

    exercise = """## Задача 1

раздел: 4

### Условие

Вычисли сумму 1 и 2.

### Ответ

тип: число
3

### Решение

1 + 2 = 3.
"""
    path = folder / "problems/4.md"
    path.write_text(exercise)
    call_command("import_content", folder)
    progress.refresh_from_db()
    assert progress.opened_at == opened_at
    assert progress.finished_at is None
    assert "Пройдено разделов: 3 из 4" in student_client.get("/").content.decode()
    assert student_client.get("/materials/").url == "/materials/4/"

    # Importing the same exercise again must preserve a subsequent completion.
    finished_at = timezone.now()
    SectionProgress.objects.filter(pk=progress.pk).update(finished_at=finished_at)
    call_command("import_content", folder)
    progress.refresh_from_db()
    assert progress.finished_at == finished_at
    path.write_text(exercise.replace("Задача 1", "Задача 2") + "\n---\n\n" + exercise)
    call_command("import_content", folder)
    progress.refresh_from_db()
    assert progress.finished_at is None
    assert progress.opened_at == opened_at


@pytest.mark.parametrize(
    "path", ["/", "/materials/intro/", "/materials/4/", "/materials/3/exercises/1/"]
)
def test_render_failure_leaves_no_view_or_progress(student_client, path):
    with (
        patch("apps.learning.views.render", side_effect=RuntimeError("template failed")),
        pytest.raises(RuntimeError, match="template failed"),
    ):
        student_client.get(path)
    assert not PageView.objects.exists()
    assert not SectionProgress.objects.exists()


def test_stale_exercise_link_after_reset_reloads_without_recording_a_view(student_client):
    response = student_client.get(
        "/materials/3/exercises/1/", headers={"HX-Request": "true", "HX-Target": "practice"}
    )
    assert response.status_code == 204 and response["HX-Refresh"] == "true"
    assert not PageView.objects.exists()
    assert not SectionProgress.objects.exists()


def test_exercise_order_and_private_fields(student_client):
    section = Section.objects.get(number=3)
    problem = section.problems.get(number=3)
    problem.steps.filter(number=1).update(reference_answer="PRIVATE_ANSWER", solution="PRIVATE_KEY")
    problem.steps.filter(number=2).update(prompt="UNREACHED_PROMPT")
    inserted = Problem.objects.create(section=section, number=12, order=0, statement="New item")
    inserted.steps.create(number=0, answer_type="number", reference_answer="HIDDEN")
    theory = student_client.get("/materials/3/").content.decode()
    assert "New item" not in theory and "HIDDEN" not in theory
    assert "/materials/3/exercises/12/" in theory
    start_url = reverse("exercise", args=[3, 12])
    assert student_client.post(start_url, {"action": "start"}).url == start_url
    url = reverse("exercise", args=[3, 3])
    for headers in [{}, {"HX-Request": "true", "HX-Target": "practice"}]:
        html = student_client.get(url, headers=headers).content.decode()
        assert "Упражнение 4" in html
        assert f"Пункт 1 из {problem.steps.count()}" in html
        intro, question = problem.steps.get(number=1).prompt.split("\n\n", 1)
        assert "Подготовка" not in html and render_markdown(intro.split(" · ")[1]) not in html
        assert "verification-plan" not in html
        assert render_markdown(question) in html
        assert "PRIVATE_" not in html and "UNREACHED_PROMPT" not in html
        assert ('class="reader-bar"' in html) == (not headers)
    assert student_client.get("/materials/1/exercises/4/").status_code == 404
    assert student_client.get("/materials/4/exercises/1/").status_code == 404
    assert PageView.objects.count() == 3


def test_verification_plans_and_warmups_in_section_three(student_client, student):
    section = Section.objects.get(number=3)
    SectionProgress.objects.create(student=student, section=section, practice_started=True)
    for problem in section.problems.all():
        steps = list(problem.steps.all())
        for step in steps[:-1]:
            Attempt.objects.create(
                student=student,
                step=step,
                number=1,
                verdict="correct",
                selected=step.correct_indices,
            )
        for headers in [{}, {"HX-Request": "true", "HX-Target": "practice"}]:
            response = student_client.get(
                f"/materials/3/exercises/{problem.number}/", headers=headers
            )
            html = response.content.decode()
            assert "Подготовка" not in html
            assert "🔵" not in html and "option-correct" not in html.split("data-step=")[-1]
            for step in steps:
                marker = f'id="verification-plan-{step.pk}"'
                if step.prompt.startswith("**Подготовка**"):
                    assert marker not in html
                    assert render_markdown(step.prompt.split("\n\n", 1)[1]) in html
                    continue
                assert html.count(marker) == 1
                part = html.split(marker)[1].split("</section>")[0]
                panel, body = part.split("</details>", 1)
                assert "План проверки" in panel
                assert panel.count('class="current"') == step.prompt.count("🔵")
                if "🔵" in step.prompt:
                    _, explanation, question = step.prompt.split("\n\n", 2)
                else:
                    intro, question = step.prompt.split("\n\n", 1)
                    explanation = intro.split(" · ")[1]
                assert render_markdown(explanation) in panel
                assert render_markdown(question) in body
                assert not step.grading_criteria or step.grading_criteria not in html
            if problem.number == 4:
                assert "Шаги 2 и 3" in panel and "Все восемь аксиом" in panel


def test_unrecognized_plan_preserves_the_entire_prompt(student_client, student, tmp_path):
    folder = tmp_path / "course"
    shutil.copytree(settings.CONTENT_DIR, folder)
    path = folder / "problems/3.md"
    path.write_text(path.read_text().replace("**🔵 Шаг 1**", "**Пример**"))
    call_command("import_content", folder)
    section = Section.objects.get(number=3)
    SectionProgress.objects.create(student=student, section=section, practice_started=True)
    prompt = section.problems.get(number=2).steps.first().prompt
    html = student_client.get("/materials/3/exercises/2/").content.decode()
    assert "verification-plan" not in html and render_markdown(prompt) in html


def test_reading_before_practice_preserves_bookmark_and_student_scope(student_client, student):
    url = "/materials/3/exercises/2/"
    headers = {"HX-Request": "true", "HX-Target": "practice"}
    html = student_client.get(url).content.decode()
    assert 'data-pane="theory"' in html and "data-pending" in html
    assert "Прочитай материал, прежде чем приступить к задачам." in html
    assert f'action="{url}" data-start-practice' in html
    assert "exercise-tiles" not in html and "answer-form" not in html
    assert student_client.post("/materials/3/views/", {"problem": 2}).status_code == 404
    assert student_client.post("/materials/3/exercises/99/", {"action": "start"}).status_code == 404
    assert not SectionProgress.objects.get().practice_started
    assert PageView.objects.get().page == PageView.Page.THEORY
    fragment = student_client.post(url, {"action": "start"}, headers=headers).content.decode()
    assert "Упражнение 2" in fragment and "reader-bar" not in fragment
    view = PageView.objects.get(page=PageView.Page.EXERCISE)
    assert view.problem.number == 2 and not view.automatic
    assert PageView.objects.count() == 2
    student_client.logout()
    student_client.force_login(student)
    assert b"exercise-tiles" in student_client.get("/materials/3/").content
    assert b"data-pending" in student_client.get("/materials/2/").content
    student_client.force_login(User.objects.create_user("other"))
    assert b"data-pending" in student_client.get(url).content


def test_failed_practice_start_keeps_theory_only(student_client):
    student_client.get("/materials/3/")
    with (
        patch("apps.learning.views.render", side_effect=RuntimeError("template failed")),
        pytest.raises(RuntimeError, match="template failed"),
    ):
        student_client.post(
            "/materials/3/exercises/1/",
            {"action": "start"},
            headers={"HX-Request": "true", "HX-Target": "practice"},
        )
    assert not SectionProgress.objects.get().practice_started
    assert PageView.objects.get().page == PageView.Page.THEORY


def test_distinguish_automatic_and_explicit_views(student_client, student):
    SectionProgress.objects.create(
        student=student, section=Section.objects.get(number=3), practice_started=True
    )
    student_client.get("/materials/3/")
    endpoint = "/materials/3/views/"
    assert student_client.post(endpoint, {"problem": 1, "automatic": 1}).status_code == 204
    student_client.get(
        "/materials/3/exercises/2/", headers={"HX-Request": "true", "HX-Target": "practice"}
    )
    assert student_client.post(endpoint, {}).status_code == 204
    assert student_client.post(endpoint, {"problem": 2}).status_code == 204
    assert student_client.post(endpoint, {"problem": 99}).status_code == 404
    assert list(
        PageView.objects.filter(student=student, section__number=3)
        .order_by("pk")
        .values_list("page", "problem__number", "automatic")
    ) == [
        ("theory", None, False),
        ("exercise", 1, True),
        ("exercise", 2, False),
        ("theory", None, False),
        ("exercise", 2, False),
    ]


def test_private_routes_and_staff_preview(client, admin_client_staff):
    for path in ["/", "/materials/intro/", "/materials/3/", "/materials/3/exercises/1/"]:
        assert client.get(path).status_code == 302
        assert admin_client_staff.get(path).status_code == 200
    assert client.post("/materials/3/views/").status_code == 302
    assert admin_client_staff.post("/materials/3/views/").status_code == 204
    assert not PageView.objects.exists()
    assert not SectionProgress.objects.exists()
