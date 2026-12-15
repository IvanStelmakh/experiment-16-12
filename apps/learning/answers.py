"""Advance one named step at a time, even across simultaneous tabs and retries."""

from contextlib import contextmanager
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from apps.ai import grading
from apps.content.models import ProblemStep
from apps.content.numbers import InputError

from .checking import read_answer
from .models import Attempt, SolutionView
from .progress import student_steps, update_completion

MAX_ATTEMPTS = 3


class StaleStepError(Exception):
    """The client should refresh the visible steps without counting a submission."""


def current_step(student, problem, step_id):
    # Serialise writes for this student, including finishing two exercises at once.
    get_user_model().objects.select_for_update(no_key=True).get(pk=student.pk)
    active = next((s for s in student_steps(student, problem=problem) if not s.done), None)
    if not active or active.pk != step_id:
        raise StaleStepError
    active.problem = problem
    return active


def require_turn(step, turn):
    if step.reveal or turn > MAX_ATTEMPTS or len(step.attempts) + 1 != turn:
        raise StaleStepError


def store(attempt):
    attempt.save()
    if attempt.verdict == Attempt.Verdict.CORRECT:
        update_completion(attempt.student, attempt.step.problem.section)
    elif attempt.number == MAX_ATTEMPTS:
        SolutionView.objects.create(student=attempt.student, step=attempt.step)


@contextmanager
def submission(student, problem, step_id, turn, post, files):
    """Keep the attempt provisional until the caller finishes rendering the result."""
    with transaction.atomic():
        step = current_step(student, problem, step_id)
        require_turn(step, turn)
        attempt = read_answer(student, step, turn, post, files)
        since = timezone.now() - timedelta(seconds=30)
        if Attempt.objects.filter(
            student=student,
            step=step,
            created_at__gte=since,
            answer=attempt.answer,
            selected=attempt.selected,
            photo=attempt.photo,
        ).exists():
            raise InputError("Этот ответ уже проверен. Повторная отправка не расходует попытку.")
        if step.answer_type != ProblemStep.AnswerType.FREE_FORM:
            store(attempt)
            yield
            return
        task, hold = grading.prepare(attempt)

    # No locks during the remote call. Keep the reservation until the grade is committed.
    try:
        result = grading.grade(attempt, task)
        with grading.usage.billable_result(hold, result) as usage:
            attempt.ai_usage = usage
            grading.apply_result(attempt, result)
            require_turn(current_step(student, problem, step_id), turn)
            store(attempt)
            yield
    finally:
        if hold.pk:
            hold.delete()


@contextmanager
def confirmation(student, problem, step_id):
    with transaction.atomic():
        step = current_step(student, problem, step_id)
        if not step.reveal:
            raise StaleStepError
        step.reveal.confirmed_at = timezone.now()
        step.reveal.save(update_fields=["confirmed_at"])
        update_completion(student, problem.section)
        yield
