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

from .models import AIUsage, GradingReservation

# Regular input, cached input, cache writes, output.
RATES = {"gpt-6.1-terra": tuple(map(Decimal, ("1", "0.05", "1.25", "5")))}
MAX_OUTPUT = 2048


class GradingUnavailableError(Exception):
    pass


def rates():
    prices = settings.GRADER_RATES_USD or RATES.get(settings.GRADER_MODEL)
    if not prices:
        raise GradingUnavailableError
    return prices


def cost(inputs, cached, writes, outputs):
    regular, read, write, output = rates()
    return (
        (inputs - cached - writes) * regular + cached * read + writes * write + outputs * output
    ) / 1_000_000


@transaction.atomic
def reserve(user, input_bytes, photo):
    """Serialise only the budget check and hold, never the network request."""
    if not settings.OPENAI_API_KEY:
        raise GradingUnavailableError

    # Conservative allowance for UTF-8 input, schema/framing, image and maximum output.
    inputs = input_bytes + 1024 + (32768 if photo else 0)
    regular, read, write, output = rates()
    ceiling = (inputs * max(regular, read, write) + MAX_OUTPUT * output) / 1_000_000
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('ai.monthly_budget'))")
    today = timezone.localdate()
    # Recover abandoned holds after a worker crash. API timeout is 30 seconds, no retries.
    holds = GradingReservation.objects.all()
    holds.filter(created_at__lt=timezone.now() - timedelta(minutes=3)).delete()
    calls = AIUsage.objects.filter(created_at__date__gte=today.replace(day=1))
    grades = calls.filter(user=user, kind=AIUsage.Kind.GRADING, created_at__date=today)
    if holds.filter(user=user).exists() or grades.count() >= settings.GRADING_DAILY_LIMIT:
        raise GradingUnavailableError
    reserved = holds.aggregate(total=Sum("cost_usd", default=0))["total"]
    spent = calls.aggregate(total=Sum("cost_usd", default=0))["total"]
    if spent + reserved + ceiling > Decimal(str(settings.AI_MONTHLY_BUDGET_USD)):
        raise GradingUnavailableError
    return GradingReservation.objects.create(user=user, cost_usd=ceiling)


@contextmanager
def billable_result(hold, response):
    """Keep the cost even if applying the grade or rendering feedback fails."""
    with transaction.atomic():
        row = record(hold, response)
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


def record(hold, response):
    usage = response.usage
    details = usage.input_tokens_details
    cached = getattr(details, "cached_tokens", 0) or 0
    writes = getattr(details, "cache_write_tokens", 0) or 0
    amount = cost(usage.input_tokens, cached, writes, usage.output_tokens)
    row = AIUsage.objects.create(
        user=hold.user,
        kind=AIUsage.Kind.GRADING,
        model=response.model,
        request_id=getattr(response, "_request_id", None) or response.id,
        input_tokens=usage.input_tokens,
        cached_tokens=cached,
        cache_write_tokens=writes,
        output_tokens=usage.output_tokens,
        cost_usd=amount,
    )
    hold.delete()
    return row
