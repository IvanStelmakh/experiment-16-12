"""Standard Responses API rates in USD per million tokens.

Source: https://developers.openai.com/api/docs/models/gpt-6.1-terra
Use the default short cache retention. Do not silently charge unknown models at zero.
"""

from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from .models import AIUsage, AssistantReservation, GradingReservation

# Regular input, cached input, cache writes, output.
RATES = {"gpt-6.1-terra": tuple(map(Decimal, ("1", "0.05", "1.25", "5")))}
MAX_OUTPUT = 2048
HOLD_LIFETIME = timedelta(minutes=3)


class GradingUnavailableError(Exception):
    pass


class AssistantUnavailableError(Exception):
    pass


def rates(kind):
    if kind == AIUsage.Kind.GRADING:
        prices = settings.GRADER_RATES_USD or RATES.get(settings.GRADER_MODEL)
        if not prices:
            raise GradingUnavailableError
    else:
        prices = settings.ASSISTANT_RATES_USD or RATES.get(settings.ASSISTANT_MODEL)
        if not prices:
            raise AssistantUnavailableError
    return prices


def cost(inputs, cached, writes, outputs, *, kind=AIUsage.Kind.GRADING):
    regular, read, write, output = rates(kind)
    return (
        (inputs - cached - writes) * regular + cached * read + writes * write + outputs * output
    ) / 1_000_000


@transaction.atomic
def reserve(
    user, input_bytes, *, kind=AIUsage.Kind.GRADING, section=None, question="", submission_id=None
):
    """Serialise only the budget check and hold, never the network request."""
    grading = kind == AIUsage.Kind.GRADING
    unavailable = GradingUnavailableError if grading else AssistantUnavailableError
    if not settings.OPENAI_API_KEY:
        raise unavailable

    # Conservative allowance for UTF-8 input, schema/framing and maximum output.
    inputs = input_bytes + 1024
    regular, read, write, output = rates(kind)
    ceiling = (inputs * max(regular, read, write) + MAX_OUTPUT * output) / 1_000_000
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('ai.monthly_budget'))")
    today = timezone.localdate()
    # Recover abandoned holds after a worker crash. Both calls have shorter deadlines.
    expired = timezone.now() - HOLD_LIFETIME
    reserved = 0
    for model in (GradingReservation, AssistantReservation):
        model.objects.filter(created_at__lt=expired).delete()
        reserved += model.objects.aggregate(total=Sum("cost_usd", default=0))["total"]
    calls = AIUsage.objects.filter(created_at__date__gte=today.replace(day=1))
    daily = calls.filter(user=user, created_at__date=today)
    if grading:
        if GradingReservation.objects.filter(user=user).exists() or (
            daily.filter(kind=kind).count() >= settings.GRADING_DAILY_LIMIT
        ):
            raise GradingUnavailableError
    else:
        if AssistantReservation.objects.filter(user=user).exists():
            raise AssistantUnavailableError("Дождись ответа на предыдущий вопрос.")
        if daily.exclude(kind=AIUsage.Kind.GRADING).count() >= settings.ASSISTANT_DAILY_MESSAGES:
            raise AssistantUnavailableError(
                "На сегодня вопросы к ИИ закончились. Продолжим завтра."
            )
    spent = calls.aggregate(total=Sum("cost_usd", default=0))["total"]
    if spent + reserved + ceiling > Decimal(str(settings.AI_MONTHLY_BUDGET_USD)):
        raise unavailable
    if grading:
        return GradingReservation.objects.create(user=user, cost_usd=ceiling)
    return AssistantReservation.objects.create(
        user=user,
        cost_usd=ceiling,
        kind=kind,
        section=section,
        question=question,
        submission_id=submission_id,
    )


@contextmanager
def billable_result(hold, response, *, request_id=None):
    """Keep the cost even if storing or rendering the result fails."""
    with transaction.atomic():
        row = record(hold, response, request_id)
        try:
            # Only the student's progress rolls back to this savepoint. Other
            # requests still see the reservation until the outer commit.
            with transaction.atomic():
                yield row
        except Exception as error:
            failure = error
        else:
            return
    raise failure


def record(hold, response, request_id):
    usage = response.usage
    details = usage.input_tokens_details
    cached = getattr(details, "cached_tokens", 0) or 0
    writes = getattr(details, "cache_write_tokens", 0) or 0
    amount = cost(usage.input_tokens, cached, writes, usage.output_tokens, kind=hold.kind)
    row = AIUsage.objects.create(
        user=hold.user,
        kind=hold.kind,
        model=response.model,
        request_id=request_id or getattr(response, "_request_id", None) or response.id,
        input_tokens=usage.input_tokens,
        cached_tokens=cached,
        cache_write_tokens=writes,
        output_tokens=usage.output_tokens,
        cost_usd=amount,
    )
    hold.delete()
    return row
