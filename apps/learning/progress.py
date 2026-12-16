"""Read the same step state for navigation, rendering and submission checks."""

from django.db.models import Prefetch
from django.utils import timezone

from apps.content.models import ProblemStep

from .checking import format_fields, reference_values
from .models import Attempt, SectionProgress, SolutionView
from .plans import verification_plan


def practice_started(student, section):
    return (
        student.is_staff
        or SectionProgress.objects.filter(
            student=student, section=section, practice_started=True
        ).exists()
    )


def student_steps(student, **filters):
    steps = ProblemStep.objects.filter(**filters).prefetch_related(
        Prefetch(
            "attempt_set",
            queryset=Attempt.objects.filter(student=student).defer("photo", "note"),
            to_attr="attempts",
        ),
        Prefetch(
            "solutionview_set",
            queryset=SolutionView.objects.filter(student=student),
            to_attr="reveals",
        ),
    )
    for step in steps:
        step.last = step.attempts[-1] if step.attempts else None
        step.reveal = step.reveals[0] if step.reveals else None
        step.done = bool(
            (step.last and step.last.verdict == Attempt.Verdict.CORRECT)
            or (step.reveal and step.reveal.confirmed_at)
        )
        yield step


def update_completion(student, section):
    """Check the active steps after a submission, confirmation or content removal."""
    steps = list(student_steps(student, problem__section=section))
    if steps and all(step.done for step in steps):
        SectionProgress.objects.filter(
            student=student, section=section, finished_at__isnull=True
        ).update(finished_at=timezone.now())


def show_step(step):
    step.turn = len(step.attempts) + 1
    step.accepting = not step.done and not step.reveal
    if step.property_names and (step.done or step.reveal):
        step.property_rows = list(
            zip(
                step.number_labels,
                [value.tex for value in reference_values(step)],
                step.property_names,
                strict=True,
            )
        )
    elif step.reveal and step.answer_type in (
        ProblemStep.AnswerType.NUMBERS,
        ProblemStep.AnswerType.NUMBERS_CHOICE,
    ):
        step.reference_answer = format_fields(step, reference_values(step))
    if step.choice_options and step.accepting:
        step.options = [option["text"] for option in step.choice_options]
    elif step.choice_options and step.last:
        step.choice_review = [
            {**option, "selected": i in step.last.selected}
            for i, option in enumerate(step.choice_options)
        ]
        if step.reveal:
            choice = "\n".join(step.choice_options[i]["text"] for i in step.correct_indices)
            if step.choice_prompt:
                choice = f"{step.reference_answer}\n\n{step.choice_prompt} {choice}"
            step.reference_answer = choice
    return step


def steps_by_problem(student, problems):
    by_problem = {item.pk: [] for item in problems}
    for step in student_steps(student, problem__in=problems):
        by_problem[step.problem_id].append(step)
    return by_problem


def visible_steps(steps):
    """Include the first unfinished step, even while its solution awaits confirmation."""
    for step in steps:
        yield step
        if not step.done:
            break


def practice_context(student, problems, selected, *, exercise_open):
    by_problem = steps_by_problem(student, problems)

    for problem in problems:
        steps = by_problem[problem.pk]
        if steps and all(step.done for step in steps):
            problem.status = "assisted" if any(step.reveal for step in steps) else "solved"
        elif any(step.last for step in steps):
            problem.status = "started"
        else:
            problem.status = "new"

    steps = by_problem[selected.pk]
    visible = []
    for step in visible_steps(steps):
        # A wrong answer from before the single-choice limit changed can be
        # awaiting its first reveal. A lesson GET may mount practice offscreen.
        if (
            step.last
            and not step.done
            and not step.reveal
            and step.last.number >= step.attempt_limit
        ):
            if not exercise_open:
                return {"deferred_solution": True}
            step.reveal, _ = SolutionView.objects.get_or_create(student=student, step=step)
        if selected.section.number == 3:
            step.plan = verification_plan(step.prompt)
        visible.append(show_step(step))

    return {"steps": visible, "step_count": len(steps)}
