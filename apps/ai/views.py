import json
from contextlib import closing
from uuid import UUID

from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.content.models import Intro, Section

from . import assistant, context, usage
from .models import AssistantReservation


def chat_page(student, section=None, before=None, after=None):
    if student.is_staff:
        return {}
    rows = context.history(student, section)
    pending = None
    if before is not None:
        rows = rows.filter(pk__lt=before)
    else:
        # Read the hold first. A commit between these queries may give us both
        # the hold and its finished reply, but cannot leave us with neither.
        pending = AssistantReservation.objects.filter(
            user=student, section=section, created_at__gte=timezone.now() - usage.HOLD_LIFETIME
        ).first()
        if after is not None:
            rows = rows.filter(pk__gt=after)
    page = list(rows[: context.HISTORY + 1])
    messages = page[: context.HISTORY][::-1]
    if pending and messages and messages[-1].created_at >= pending.created_at:
        pending = None
    return {
        "chat_messages": messages,
        "chat_before": messages[0].pk if len(page) > context.HISTORY else None,
        "chat_pending": pending.question if pending else "",
        "chat_pending_id": pending.submission_id if pending else None,
    }


def sse(events):
    with closing(events):
        for kind, value in events:
            yield f"event: {kind}\ndata: {json.dumps(value, ensure_ascii=False)}\n\n"


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
def chat(request, section_number=None):
    if request.user.is_staff:
        raise Http404
    section = None
    if section_number is not None:
        section = get_object_or_404(Section, number=section_number)
    elif not Intro.objects.exists():
        raise Http404
    params = request.GET if request.method == "GET" else request.POST
    try:
        submission_id = UUID(params["submission_id"]) if "submission_id" in params else None
    except ValueError:
        return JsonResponse(
            {"error": "Не удалось распознать вопрос. Попробуй ещё раз."}, status=400
        )
    if request.method == "GET":
        newer = "after" in request.GET
        cursor = request.GET.get("after" if newer else "before", "")
        if not cursor.isascii() or not cursor.isdigit() or len(cursor) > 18:
            raise Http404
        if newer:
            page = chat_page(request.user, section, after=int(cursor))
            html = (
                render_to_string("ai/partials/messages.html", page) if page["chat_messages"] else ""
            )
            result = {"html": html, "pending": page["chat_pending"]}
            if submission_id:
                # The question may already be outside the latest page. Bound the
                # lookup to the history we actually returned, even during a commit.
                messages = page["chat_messages"]
                latest = messages[-1].pk if messages else int(cursor)
                result["completed"] = (
                    page["chat_pending_id"] != submission_id
                    and context.history(request.user, section)
                    .filter(submission_id=submission_id, pk__lte=latest)
                    .exists()
                )
                result["busy"] = bool(
                    page["chat_pending"] and page["chat_pending_id"] != submission_id
                )
            return JsonResponse(result)
        return render(
            request,
            "ai/partials/messages.html",
            chat_page(request.user, section, before=int(cursor)),
        )

    if request.FILES:
        return JsonResponse(
            {"error": "Загрузка файлов отключена. Напиши вопрос в поле."}, status=400
        )
    text = request.POST.get("text", "").strip()
    if not text or len(text) > 2000 or "\x00" in text:
        return JsonResponse({"error": "Напиши вопрос длиной до 2000 символов."}, status=400)
    events = assistant.events(
        request.user, section, request.POST.get("problem"), text, submission_id
    )
    return StreamingHttpResponse(
        sse(events),
        content_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store, no-transform"},
    )
