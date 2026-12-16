import shutil
from importlib import import_module
from io import StringIO

import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
from sympy import Rational

from apps.content.models import Definition, Intro, Problem, ProblemStep, Section
from apps.content.numbers import InputError, read_number, read_vector
from apps.content.parsing import ContentError, Source, read_answer, read_definitions
from apps.content.rendering import render_markdown, render_user_markdown
from apps.learning.models import Attempt, SectionProgress, SolutionView


def test_splitting_section_one_preserves_attempts_and_reveals(student):
    section = Section.objects.create(number=1, title="Действительные числа", order=1)
    mean = section.problems.create(number=1, order=1, statement="Найди среднее арифметическое.")
    old = section.problems.create(number=2, order=2, statement="Свойства операций")
    legacy = [
        ("Новое сложение", "choice"),
        ("Новый ноль", "number"),
        ("Противоположный элемент", "choice"),
        ("Дистрибутивность", "free_form"),
    ]
    for number, (title, kind) in enumerate(legacy, 5):
        step = old.steps.create(number=number, title=title, answer_type=kind)
        Attempt.objects.create(student=student, step=step, number=1, verdict="correct")
    ids = list(old.steps.values_list("pk", flat=True))
    solution = SolutionView.objects.create(student=student, step_id=ids[1])
    progress = SectionProgress.objects.create(
        student=student, section=section, practice_started=True
    )
    migration = import_module("apps.content.migrations.0004_section_one_exercises")
    migration.split_exercise(apps, None)
    renumber = import_module("apps.content.migrations.0005_align_section_one_numbers")
    renumber.align_numbers(apps, None)
    call_command("import_content", settings.CONTENT_DIR)
    assert section.problems.get(number=1).pk == old.pk
    assert section.problems.get(number=3).pk == mean.pk
    current = list(section.problems.get(number=2).steps.values_list("pk", flat=True))
    assert current[1:3] == ids[1:3]
    assert current[0] != ids[0] and current[3] != ids[3]
    assert set(Attempt.objects.values_list("step_id", flat=True)) == set(ids)
    assert Attempt.objects.filter(step__retired_at__isnull=False).count() == 2
    solution.refresh_from_db()
    assert solution.step.number == 2 and solution.step.problem.number == 2
    progress.refresh_from_db()
    assert progress.practice_started
    call_command("import_content", settings.CONTENT_DIR)
    assert list(section.problems.get(number=2).steps.values_list("pk", flat=True)) == current


def test_matrix_migration_preserves_progress_on_the_original_questions(student, student_client):
    section = Section.objects.create(number=3, order=3)
    problem = section.problems.create(number=3, order=3)
    legacy = [
        ("Вычисление матрицы", "numbers"),
        ("Нейтральный элемент", "choice"),
        ("Противоположный элемент", "numbers"),
        ("От матрицы к вектору", "free_form"),
        ("Перенос свойств", "free_form"),
    ]
    original = [
        problem.steps.create(number=number, title=title, answer_type=kind)
        for number, (title, kind) in enumerate(legacy, 1)
    ]
    for step in original:
        Attempt.objects.create(
            student=student,
            step=step,
            number=1,
            selected=[2] if step.number == 2 else [],
            verdict="wrong" if step.number == 3 else "correct",
        )
    reveal = SolutionView.objects.create(
        student=student, step=original[2], confirmed_at=timezone.now()
    )
    progress = SectionProgress.objects.create(
        student=student, section=section, practice_started=True, finished_at=timezone.now()
    )
    migration = import_module("apps.content.migrations.0006_align_matrix_steps")
    migration.align_matrix_steps(apps, None)
    call_command("import_content", settings.CONTENT_DIR)
    first, inserted, neutral, opposite, addition, final = problem.steps.all()
    assert [first, neutral, opposite, addition] == original[:4]
    assert not inserted.attempt_set.exists() and not final.attempt_set.exists()
    assert neutral.attempt_set.get().selected == neutral.correct_indices == [2]
    assert opposite.solutionview_set.get() == reveal
    retired = Attempt.objects.get(step=original[4]).step
    assert retired.retired_at and retired.number == 6 and final.pk != retired.pk
    assert Attempt.objects.count() == 5
    progress.refresh_from_db()
    assert progress.practice_started and progress.finished_at is None
    html = student_client.get("/materials/3/exercises/3/").content.decode()
    assert f'data-step="{inserted.pk}"' in html and f'data-step="{neutral.pk}"' not in html

    # Already updated databases must keep the six active steps on a repeat run.
    current = list(problem.steps.values_list("pk", "number"))
    migration.align_matrix_steps(apps, None)
    call_command("import_content", settings.CONTENT_DIR)
    assert list(problem.steps.values_list("pk", "number")) == current


@pytest.mark.django_db
def test_import_real_content_and_insert_problem(tmp_path):
    folder = tmp_path / "content"
    shutil.copytree(settings.CONTENT_DIR, folder)
    warnings = StringIO()
    call_command("import_content", folder, stderr=warnings)
    assert not warnings.getvalue()
    assert Intro.objects.get().title == "Векторные пространства"
    assert list(Definition.objects.values_list("topic", flat=True)) == (
        ["Действительные числа"] * 2 + ["Векторы"] * 6 + ["Векторные пространства"] * 2
    )
    assert list(Section.objects.values_list("problems__number", flat=True)).count(None) == 1
    assert Problem.objects.count() == 11
    quiz, proofs = Problem.objects.filter(section__number=2)
    assert [quiz.number, proofs.number] == [1, 2]
    assert quiz.steps.first().answer_type == "choice"
    for step, axiom in zip(proofs.steps.all(), (2, 8), strict=True):
        assert step.answer_type == "free_form"
        assert f"аксиома {axiom}" in step.grading_criteria
        for verdict in ("correct", "partial", "wrong"):
            assert verdict in step.grading_criteria
        assert step.grading_criteria not in step.prompt
        assert step.grading_criteria not in step.solution
    properties, shifted, mean = Problem.objects.filter(section__number=1)
    assert [properties.number, shifted.number, mean.number] == [1, 2, 3]
    assert [properties.order, shifted.order, mean.order] == [1, 2, 3]
    assert [problem.steps.count() for problem in (properties, shifted, mean)] == [4, 4, 6]
    matching = properties.steps.get(number=3)
    assert matching.reference_answer == "(7; 8; 5; 6)"
    assert matching.property_names == [
        "Дистрибутивность I",
        "Дистрибутивность II",
        "Ассоциативность умножения",
        "Умножение на единицу",
    ]
    first = shifted.steps.first()
    assert first.answer_type == "numbers_choice" and first.reference_answer == "(11; 11)"
    assert "Достаточно" in first.choice_prompt and first.choice_options[1]["correct"]
    assert shifted.steps.last().answer_type == "dist_counter"
    original = mean
    original_steps = list(original.steps.values_list("pk", flat=True))
    assert len(original_steps) == 6
    warmup, proof, counter, zero, numbers, opposite = original.steps.all()
    assert warmup.answer_type == "numbers"
    assert warmup.number_labels == [r"$6 \oplus 10$", r"$(-3) \oplus 4$"]
    assert warmup.reference_answer == "(8; 1/2)"
    assert [step.answer_type for step in (proof, zero, opposite)] == ["free_form"] * 3
    assert r"$x \oplus y$ и $y \oplus x$" in proof.prompt
    assert r"x \oplus y = y \oplus x" in proof.reference_answer
    assert "обязательны и общее равенство" in proof.grading_criteria
    assert "Ставь partial" in proof.grading_criteria
    assert "[+]" in proof.prompt and "[+]" in proof.grading_criteria
    assert counter.answer_type == "mean_counter"
    assert numbers.number_labels == ["$e_5$", "$e_7$"]
    assert numbers.reference_answer == "(5; 7)"
    assert "одним и тем же" in numbers.conclusion

    path = folder / "problems/1.md"
    added = """## Задача 12

раздел: 1

### Условие

Вычисли среднее чисел 2 и 4.

### Ответ

тип: число
3

### Решение

$(2+4)/2=3$.
"""
    path.write_text(added + "\n---\n\n" + path.read_text())
    call_command("import_content", folder)
    assert list(original.section.problems.values_list("number", flat=True)) == [12, 1, 2, 3]
    assert list(original.steps.values_list("pk", flat=True)) == original_steps
    assert ProblemStep.objects.get(problem__section__number=1, problem__number=12).number == 0

    path.write_text(path.read_text().replace("тип: число", "тип: пропуск"))
    with pytest.raises(CommandError, match=r"problems/1.md:\d+: expected тип"):
        call_command("import_content", folder)
    assert Problem.objects.count() == 12
    assert Problem.objects.get(section__number=1, number=3).pk == original.pk


@pytest.mark.parametrize(
    "values, error",
    [
        ("- x | 1", "at least two"),
        ("- x | 1\n- y | nope", "unreadable field"),
        ("- x | 1\n- y", "expected - label"),
        ("- x | 1 | One\n- y | 2", "property names"),
        ("- x | 1/2 | One\n- y | 2 | Two", "positive property number"),
    ],
)
def test_invalid_numeric_fields_fail_import(tmp_path, values, error):
    source = Source(tmp_path / "problems.md", ["тип: числа", *values.splitlines()], [])
    with pytest.raises(ContentError, match=error):
        read_answer(source, 0, len(source.lines))


@pytest.mark.django_db
@pytest.mark.parametrize("original,invalid", [("1/2", "sqrt(2)"), ("11", "pi")])
def test_unanswerable_group_stops_import_at_field_line(tmp_path, original, invalid):
    folder = tmp_path / "content"
    shutil.copytree(settings.CONTENT_DIR, folder)
    path = folder / "problems" / "1.md"
    lines = path.read_text().splitlines()
    index = next(i for i, line in enumerate(lines) if line.endswith(f" | {original}"))
    lines[index] = lines[index].removesuffix(original) + invalid
    path.write_text("\n".join(lines))
    with pytest.raises(CommandError) as error:
        call_command("import_content", folder)
    assert str(error.value).startswith(f"{path}:{index + 1}: field answer must fit exactly")
    assert not Section.objects.exists()


def test_grouped_reference_must_have_a_short_exact_representation(tmp_path):
    # A terminating decimal may fit when the reduced fraction is over 200 characters.
    lines = ["тип: числа", "- x | sqrt(4)", "- y | (10^100-1)/(10^100*10^50)"]
    source = Source(tmp_path / "problems.md", lines, [])
    assert read_answer(source, 0, len(lines))["number_labels"] == ["x", "y"]
    lines[2] = "- y | 1/(10^100*10^100)"
    with pytest.raises(ContentError, match="problems.md:3: field answer must fit exactly"):
        read_answer(source, 0, len(lines))


@pytest.mark.parametrize(
    "suffix, error",
    [
        ("", "expected \\? question"),
        ("? Question\n- [ ] Да\n- [ ] Нет", "at least one correct"),
        ("? Question\n- [x] Да\n- [x] Нет", "one correct option"),
        ("? Question\n- [x] Да", "at least two choices"),
    ],
)
def test_invalid_mixed_answers_fail_import(tmp_path, suffix, error):
    source = Source(
        tmp_path / "problems.md",
        ["тип: числа и выбор", "- x | 11", "- y | 11", *suffix.splitlines()],
        [],
    )
    with pytest.raises(ContentError, match=error):
        read_answer(source, 0, len(source.lines))


def test_definition_topics_keep_file_order_and_stop_at_the_next_topic(tmp_path):
    source = Source(tmp_path / "definitions.md", [], [])
    source.lines = "# A\n## One\nFirst\n## Two\nSecond\n# B\n## Three\nThird".splitlines()
    assert read_definitions(source) == [
        {"topic": "A", "name": "One", "text": "First", "order": 1},
        {"topic": "A", "name": "Two", "text": "Second", "order": 2},
        {"topic": "B", "name": "Three", "text": "Third", "order": 3},
    ]
    source.lines = ["## One", "First"]
    assert read_definitions(source)[0]["topic"] == ""
    source.lines = ["# A", "## One", "# B", "## Two", "Second"]
    with pytest.raises(ContentError, match=r"definitions.md:3: missing definition text"):
        read_definitions(source)
    source.lines = ["# A", "# B", "## Two", "Second"]
    with pytest.raises(ContentError, match=r"expected ## Name"):
        read_definitions(source)


@pytest.mark.django_db
def test_content_admin_is_read_only(admin_client):
    call_command("import_content", settings.CONTENT_DIR)
    section = Section.objects.get(number=1)
    url = f"/admin/content/section/{section.pk}/change/"
    assert admin_client.get(url).status_code == 200
    assert admin_client.post(url, {"title": "Changed"}).status_code == 403
    assert admin_client.get("/admin/content/section/add/").status_code == 403
    assert admin_client.post(f"/admin/content/section/{section.pk}/delete/").status_code == 403


def test_course_rendering_preserves_math_and_only_serves_images():
    html = render_markdown(
        r"> **Определение 1.**"
        "\n>\n> $$\n"
        r"> \mathbf{x}_1"
        "\n> $$\n\n"
        "| A | B |\n| --- | --- |\n| 1 | 2 |\n\n"
        "![](img/figure-1.svg)\n\n*Рисунок 1.*"
    )
    assert r"$$" + "\n" + r"\mathbf{x}_1" + "\n$$" in html
    assert '<blockquote class="callout callout--key">' in html
    assert "<table>" in html
    assert "<figcaption>" in html
    assert "content/img/figure-1.svg" in html
    assert finders.find("content/img/figure-1.svg")
    assert finders.find("content/problems/1.md") is None
    assert "<img" not in render_user_markdown("![](https://example.com/image.png)")


def test_reference_answers_use_the_shared_numeric_parser(tmp_path):
    path = tmp_path / "problems.md"
    path.write_text("тип: число\nRational(1,2) + sin(pi/2)\n\nтип: число\n2 3\n")
    warnings = []
    source = Source.read(path, warnings, tmp_path)
    answer = read_answer(source, 0, 3)
    assert read_number(answer["reference_answer"], reference=True).expr == Rational(3, 2)
    assert not warnings

    read_answer(source, 3, 5)
    assert warnings == [f"{path}:5: unreadable число answer"]
    with pytest.raises(InputError):
        read_number("2 3")
    assert read_number("2,5").expr == Rational(5, 2)
    assert read_number("2sqrt(9)", reference=True).expr == 6
    assert read_number(" −3 / 4 ").expr == Rational(-3, 4)
    assert read_number("+0.75").expr == Rational(3, 4)
    for calculation in ("2+2", "6-2", "2×2", "2^2", "sqrt(16)", "π", "4=4", "8/2", "2/4", "1/2/3"):
        with pytest.raises(InputError):
            read_number(calculation)
    values = read_vector("(Rational(1,2); cos(pi))", reference=True)
    assert [value.expr for value in values] == [Rational(1, 2), -1]


def test_import_warns_at_unmatched_math_delimiter(tmp_path):
    path = tmp_path / "1.md"
    path.write_text("# Title\n\n> $$\n> x\n> $$\n\nInline $x$ and \\$5.\n\n$$\nx + y\n")
    warnings = []
    Source.read(path, warnings, tmp_path)
    assert warnings == [f"{path}:9: unpaired $"]
