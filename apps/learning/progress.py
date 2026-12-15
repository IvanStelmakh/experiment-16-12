"""Read the same step state for navigation, rendering and submission checks."""

from django.db.models import Prefetch
from django.utils import timezone

from apps.content.models import ProblemStep

from .checking import format_fields, reference_values
from .models import Attempt, SectionProgress, SolutionView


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


def show_step(step, problem):
    step.turn = len(step.attempts) + 1
    step.accepting = not step.done and not step.reveal
    if step.answer_type == ProblemStep.AnswerType.FREE_FORM and step.accepting:
        step.show_oplus = any(
            r"\oplus" in text or "⊕" in text for text in (problem.statement, step.prompt)
        )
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
    if step.choice_options:
        step.options = [option["text"] for option in step.choice_options]
        correct = [option["text"] for option in step.choice_options if option["correct"]]
        step.multiple = len(correct) > 1
        if step.reveal:
            choice = "\n".join(correct)
            if step.choice_prompt:
                choice = f"{step.reference_answer}\n\n{step.choice_prompt} {choice}"
            step.reference_answer = choice
    return step


def practice_context(student, problems, selected):
    by_problem = {item.pk: [] for item in problems}
    for step in student_steps(student, problem__in=problems):
        by_problem[step.problem_id].append(step)

    for problem in problems:
        steps = by_problem[problem.pk]
        if steps and all(step.done for step in steps):
            problem.status = "assisted" if any(step.reveal for step in steps) else "solved"
        elif any(step.last for step in steps):
            problem.status = "started"
        else:
            problem.status = "new"

    visible = []
    steps = by_problem[selected.pk]
    for step in steps:
        visible.append(show_step(step, selected))
        if not step.done:
            break

    return {"steps": visible, "step_count": len(steps)}
