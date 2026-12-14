from django.db import transaction

from .models import Definition, Intro, Section


@transaction.atomic
def replace_content(intro, definitions, sections):
    # The singleton row also serializes concurrent imports.
    Intro.objects.update_or_create(pk=1, defaults=intro)
    Definition.objects.all().delete()
    Definition.objects.bulk_create(Definition(**definition) for definition in definitions)
    section_numbers = []
    for section_data, problems in sections:
        section_number = section_data["number"]
        section_numbers.append(section_number)
        section, _ = Section.objects.update_or_create(number=section_number, defaults=section_data)
        problem_numbers = []
        for problem_data, steps in problems:
            problem_number = problem_data["number"]
            problem_numbers.append(problem_number)
            problem, _ = section.problems.update_or_create(
                number=problem_number, defaults=problem_data
            )
            for step in steps:
                problem.steps.update_or_create(number=step["number"], defaults=step)
            problem.steps.exclude(number__in=[step["number"] for step in steps]).delete()
        section.problems.exclude(number__in=problem_numbers).delete()
    Section.objects.exclude(number__in=section_numbers).delete()
