from django.db import transaction
from django.utils import timezone

from apps.learning.progress import update_completion

from .models import Definition, Intro, Section


def align_steps(problem, steps):
    """Keep the original step IDs when new prompts precede an unchanged exercise."""
    previous = list(problem.steps.values(*steps[0]))
    offset = len(steps) - len(previous)
    if offset > 0 and previous and previous != steps[: len(previous)]:
        shifted = [{**step, "number": step["number"] + offset} for step in previous]
        if shifted == steps[offset:]:
            # Move the last step first to leave each destination number free.
            for step in reversed(previous):
                number = step["number"]
                problem.steps.filter(number=number).update(number=number + offset)
            previous = shifted
    return {step["number"]: step["answer_type"] for step in previous}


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
        added_step = False
        removed_step = False
        for problem_data, steps in problems:
            problem_number = problem_data["number"]
            problem_numbers.append(problem_number)
            problem, _ = section.problems.update_or_create(
                number=problem_number, defaults=problem_data
            )
            # Keep old attempts and reveals attached to their original prompts. A
            # different answer format needs a new step id, including for stale forms.
            formats = align_steps(problem, steps)
            for step in steps:
                number = step["number"]
                if number in formats and formats[number] != step["answer_type"]:
                    problem.steps.filter(number=number).update(retired_at=timezone.now())
                _, created = problem.steps.update_or_create(number=number, defaults=step)
                added_step = added_step or created
            removed, _ = problem.steps.exclude(
                number__in=[step["number"] for step in steps]
            ).delete()
            removed_step = removed_step or bool(removed)
        removed_problems, _ = section.problems.exclude(number__in=problem_numbers).delete()
        if added_step:
            # A new exercise or an extra step requires work even in a finished section.
            section.sectionprogress_set.filter(finished_at__isnull=False).update(finished_at=None)
        elif problems and (removed_step or removed_problems):
            # Students who finished everything left have no further turn to trigger completion.
            pending = section.sectionprogress_set.filter(finished_at__isnull=True)
            for progress in pending.select_related("student"):
                update_completion(progress.student, section)
    Section.objects.exclude(number__in=section_numbers).delete()
