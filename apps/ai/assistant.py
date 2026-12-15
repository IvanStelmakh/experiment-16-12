"""One streamed question, committed together with its finished reply."""

import logging
from time import monotonic

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
from openai import OpenAI

from . import context, usage
from .models import AIUsage, Conversation, Message
from .usage import AssistantUnavailableError

logger = logging.getLogger(__name__)

UNAVAILABLE = "ИИ сейчас недоступен. Попробуй позже."
INTERRUPTED = "Ответ прервался. Попробуй отправить вопрос ещё раз."
TERMINAL = {"response.completed", "response.failed", "response.incomplete"}


def save_exchange(student, section, asked_at, hold, response, call):
    if response.status != "completed":
        raise AssistantUnavailableError(INTERRUPTED)
    answer = response.output_text.strip()
    if not answer or "\x00" in answer:
        raise AssistantUnavailableError(INTERRUPTED)
    conversation, _ = Conversation.objects.get_or_create(
        student=student, section=section, defaults={"created_at": asked_at}
    )
    pair = [
        conversation.messages.create(
            role=Message.Role.USER,
            text=hold.question,
            created_at=asked_at,
            submission_id=hold.submission_id,
        ),
        conversation.messages.create(role=Message.Role.ASSISTANT, text=answer, ai_usage=call),
    ]
    return render_to_string("ai/partials/messages.html", {"chat_messages": pair})


def stream_reply(student, section, selected, text, submission_id):
    # Acquire lazily so closing an unread HTTP response cannot strand a reservation.
    asked_at = timezone.now()
    instructions = context.SECTION if section else context.GENERAL
    inputs = context.build_input(student, section, selected, text)
    size = len(instructions.encode()) + sum(len(item["content"].encode()) for item in inputs)
    kind = AIUsage.Kind.SECTION if section else AIUsage.Kind.GENERAL
    hold = usage.reserve(
        student, size, kind=kind, section=section, question=text, submission_id=submission_id
    )
    disconnected = False
    try:
        deadline = monotonic() + 90
        with (
            OpenAI(api_key=settings.OPENAI_API_KEY, timeout=30, max_retries=0) as client,
            client.responses.create(
                model=settings.ASSISTANT_MODEL,
                instructions=instructions,
                input=inputs,
                reasoning={"effort": "low"},
                store=False,
                stream=True,
                max_output_tokens=usage.MAX_OUTPUT,
            ) as stream,
        ):
            request_id = stream.response.headers.get("x-request-id")
            for event in stream:
                if event.type in TERMINAL:
                    response = event.response
                    break
                if event.type == "error" or monotonic() > deadline:
                    raise AssistantUnavailableError(INTERRUPTED)
                if event.type == "response.output_text.delta" and not disconnected:
                    try:
                        yield "delta", event.delta
                    except GeneratorExit:
                        # The browser left. Finish this same request for the returning reader.
                        disconnected = True
            else:
                raise AssistantUnavailableError(INTERRUPTED)
        if not response.usage:
            raise AssistantUnavailableError(INTERRUPTED)
        with usage.billable_result(hold, response, request_id=request_id) as call:
            html = save_exchange(student, section, asked_at, hold, response, call)
        if not disconnected:
            yield "done", html
    except Exception as error:
        if not disconnected:
            raise
        logger.warning("Assistant stream lost after disconnect (%s)", type(error).__name__)
    finally:
        if hold.pk:
            hold.delete()


def events(student, section, selected, text, submission_id):
    try:
        yield from stream_reply(student, section, selected, text, submission_id)
    except AssistantUnavailableError as error:
        yield "error", str(error) or UNAVAILABLE
    except Exception as error:
        # A broken transport or template must not expose submitted text in logs.
        logger.warning("Assistant unavailable (%s)", type(error).__name__)
        yield "error", INTERRUPTED
