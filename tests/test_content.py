import shutil
from io import StringIO

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.core.management.base import CommandError
from sympy import Rational

from apps.content.models import Definition, Intro, Problem, ProblemStep, Section
from apps.content.numbers import InputError, read_number, read_vector
from apps.content.parsing import ContentError, Source, read_answer, read_definitions
from apps.content.rendering import render_markdown, render_user_markdown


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
    assert Problem.objects.count() == 8
    original = Problem.objects.get(section__number=1, number=1)
    original_steps = list(original.steps.values_list("pk", flat=True))
    assert len(original_steps) == 4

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
    assert list(original.section.problems.values_list("number", flat=True)) == [12, 1]
    assert list(original.steps.values_list("pk", flat=True)) == original_steps
    assert ProblemStep.objects.get(problem__section__number=1, problem__number=12).number == 0

    path.write_text(path.read_text().replace("тип: число", "тип: пропуск"))
    with pytest.raises(CommandError, match=r"problems/1.md:\d+: expected тип"):
        call_command("import_content", folder)
    assert Problem.objects.count() == 9
    assert Problem.objects.get(section__number=1, number=1).pk == original.pk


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
    assert read_number("2sqrt(9)").expr == 6
    values = read_vector("(Rational(1,2); cos(pi))", reference=True)
    assert [value.expr for value in values] == [Rational(1, 2), -1]


def test_import_warns_at_unmatched_math_delimiter(tmp_path):
    path = tmp_path / "1.md"
    path.write_text("# Title\n\n> $$\n> x\n> $$\n\nInline $x$ and \\$5.\n\n$$\nx + y\n")
    warnings = []
    Source.read(path, warnings, tmp_path)
    assert warnings == [f"{path}:9: unpaired $"]
