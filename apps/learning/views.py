from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.ai.usage import GradingUnavailableError
from apps.ai.views import chat_page
from apps.content.models import Definition, Intro, Problem, ProblemStep, Section
from apps.content.numbers import InputError

from . import answers, checking
from .models import Attempt, IntroAcknowledgement, PageView, SectionProgress
from .progress import practice_context, practice_started


def course_sections(student):
    progress = dict(
        SectionProgress.objects.filter(student=student).values_list("section_id", "finished_at")
    )
    sections = list(
        Section.objects.defer("text").annotate(
            reading_only=~Exists(Problem.objects.filter(section_id=OuterRef("pk")))
        )
    )
    for section in sections:
        section.opened = section.pk in progress
        section.finished = bool(progress.get(section.pk))
    return sections


@login_required
@require_GET
@never_cache
def home(request):
    sections = [item for item in course_sections(request.user) if not item.reading_only]
    response = render(
        request,
        "core/home.html",
        {
            "intro": Intro.objects.first(),
            "intro_acknowledged": IntroAcknowledgement.objects.filter(
                student=request.user
            ).exists(),
            "definitions": Definition.objects.all(),
            "sections": sections,
            "total": len(sections),
            "finished": sum(section.finished for section in sections),
            **chat_page(request.user),
        },
    )
    if not request.user.is_staff:
        PageView.objects.create(student=request.user, page=PageView.Page.HOME)
    return response


@login_required
@require_POST
def acknowledge_intro(request):
    if not Intro.objects.exists():
        raise Http404
    IntroAcknowledgement.objects.get_or_create(student=request.user)
    if request.htmx:
        return HttpResponse(status=204)
    return redirect("home")


@login_required
@require_GET
@never_cache
def materials(request):
    sections = course_sections(request.user)
    if not sections:
        return render(request, "core/materials.html")
    lessons = [item for item in sections if not item.reading_only]
    current = next((item for item in lessons if not item.finished), (lessons or sections)[0])
    return redirect("section", current.number)


@login_required
@require_GET
@never_cache
def introduction(request):
    intro = get_object_or_404(Intro, pk=1)
    sections = course_sections(request.user)
    response = render(
        request,
        "core/materials.html",
        {
            "intro": intro,
            "sections": sections,
            "next_section": sections[0] if sections else None,
        },
    )
    if not request.user.is_staff:
        PageView.objects.create(student=request.user, page=PageView.Page.INTRO)
    return response


def record_opening(student, section, problem, *, automatic=False):
    if student.is_staff:
        return
    PageView.objects.create(
        student=student,
        section=section,
        problem=problem,
        page=PageView.Page.EXERCISE if problem else PageView.Page.THEORY,
        automatic=automatic,
    )


def reader_context(student, section, problem_number, *, ready):
    problems = list(section.problems.only("number", "order", "section_id"))
    context = {
        "section": section,
        "problems": problems,
        "exercise_open": ready and problem_number is not None,
        "practice_ready": ready,
    }
    if problems or problem_number is not None:
        index = 0
        if problem_number is not None:
            index = next(
                (i for i, item in enumerate(problems) if item.number == problem_number), None
            )
            if index is None:
                raise Http404
        selected = problems[index]
        context["problem"] = selected
        if not ready:
            return context
        context.update(
            position=index + 1,
            previous=problems[index - 1] if index else None,
            following=problems[index + 1] if index + 1 < len(problems) else None,
            **practice_context(student, problems, selected, exercise_open=context["exercise_open"]),
        )

    return context


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
@transaction.atomic
def reader(request, section_number, problem_number=None):
    section = get_object_or_404(Section.objects.defer("text"), number=section_number)
    starting = request.method == "POST"
    if starting and (problem_number is None or request.POST.get("action") != "start"):
        raise Http404
    # A plain start POST redirects. Only its destination renders the exercise.
    ready = bool(request.htmx) if starting else practice_started(request.user, section)
    context = reader_context(request.user, section, problem_number, ready=ready)
    selected = context.get("problem")
    fragment = request.htmx and request.htmx.target == "practice"
    if fragment and not context["exercise_open"]:
        # A progress reset can leave an exercise link in a stale tab. Only
        # count the theory view when the browser actually reloads the reader.
        return HttpResponse(status=204, headers={"HX-Refresh": "true"})
    if starting:
        if not request.user.is_staff:
            SectionProgress.objects.update_or_create(
                student=request.user, section=section, defaults={"practice_started": True}
            )
        if not request.htmx:
            return redirect("exercise", section_number, problem_number)
    elif selected and not ready:
        SectionProgress.objects.get_or_create(student=request.user, section=section)
    # The sidebar needs the new status during rendering. Roll it back with
    # the page view if the full page or the exercise fragment fails to render.
    record_opening(request.user, section, selected if context["exercise_open"] else None)
    sections = course_sections(request.user)
    context["sections"] = sections
    context["next_section"] = next((item for item in sections if item.order > section.order), None)
    if fragment:
        return render(request, "learning/partials/practice.html", context)
    context.update(chat_page(request.user, section))
    return render(request, "core/materials.html", context)


@require_POST
@never_cache
def answer(request, problem_id, step_id, turn=None):
    if request.user.is_staff:
        raise Http404
    problem = get_object_or_404(Problem.objects.select_related("section"), pk=problem_id)
    if not request.user.is_authenticated:
        # Login resumes with a GET. Return to the exercise without replaying either POST.
        return redirect_to_login(reverse("exercise", args=[problem.section.number, problem.number]))
    if not practice_started(request.user, problem.section):
        raise Http404
    error = ""
    try:
        if turn is None:
            change = answers.confirmation(request.user, problem, step_id)
        else:
            change = answers.submission(
                request.user, problem, step_id, turn, request.POST, request.FILES
            )
        with change:
            return answer_response(request, problem, step_id)
    except answers.StaleStepError:
        # A different tab has moved on. Return current state without counting another try.
        pass
    except InputError as exc:
        error = str(exc)
    except GradingUnavailableError:
        error = "Проверка развёрнутых ответов сейчас недоступна, попробуй позже."
    with transaction.atomic():
        return answer_response(request, problem, step_id, error)


def answer_response(request, problem, step_id, error=""):
    if error and request.htmx:
        response = render(request, "learning/partials/answer_error.html", {"error": error})
        response["HX-Retarget"] = f"#answer-error-{step_id}"
        return response
    if not request.htmx and not error:
        return redirect("exercise", problem.section.number, problem.number)

    section = problem.section
    context = reader_context(request.user, section, problem.number, ready=True)
    sections = course_sections(request.user)
    context.update(
        sections=sections,
        next_section=next((item for item in sections if item.order > section.order), None),
        current_section=next(item for item in sections if item == section),
        error=error,
        submitted=step_id,
    )
    template = "learning/partials/answer_result.html" if request.htmx else "core/materials.html"
    if not request.htmx:
        context.update(chat_page(request.user, section))
    return render(request, template, context)


@login_required
@require_POST
@never_cache
def preview(request):
    text = request.POST.get("answer", "").strip()
    kind = request.POST.get("kind")
    if kind in checking.FIELD_TYPES:
        values = request.POST.getlist("value")
        if not values or len(values) > 20:
            return HttpResponse()
        try:
            parts = [
                checking.preview_math(ProblemStep.AnswerType.NUMBER, value) if value else r"\dots"
                for value in values
            ]
        except InputError:
            return HttpResponse()
        text = "; ".join(f"${part}$" for part in parts)
        return render(request, "learning/partials/answer_preview.html", {"answer": text})
    if not text or len(text) > checking.MAX_TEXT or "\x00" in text:
        return HttpResponse()
    if kind in (ProblemStep.AnswerType.NUMBER, ProblemStep.AnswerType.VECTOR):
        try:
            text = f"${checking.preview_math(kind, text)}$"
        except InputError:
            return HttpResponse()
    elif kind != ProblemStep.AnswerType.FREE_FORM:
        raise Http404
    return render(request, "learning/partials/answer_preview.html", {"answer": text})


@login_required
@require_GET
@never_cache
def answer_photo(request, attempt_id):
    attempt = get_object_or_404(Attempt, pk=attempt_id, student=request.user, photo__isnull=False)
    return HttpResponse(bytes(attempt.photo), content_type=attempt.photo_type)


@login_required
@require_POST
@never_cache
@transaction.atomic
def visible_pane(request, section_number):
    """Record a pane revealed by the viewport or a tab without another page GET."""
    section = get_object_or_404(Section, number=section_number)
    number = request.POST.get("problem")
    problem = None
    if number is not None:
        if (
            not number.isascii()
            or not number.isdigit()
            or len(number) > 9
            or not practice_started(request.user, section)
        ):
            raise Http404
        problem = get_object_or_404(Problem, section=section, number=int(number))
    record_opening(request.user, section, problem, automatic=request.POST.get("automatic") == "1")
    if problem and request.htmx:
        # A companion pane awaiting a legacy reveal requests its steps when
        # the tab opens or the layout switches to side-by-side reading.
        context = reader_context(request.user, section, problem.number, ready=True)
        return render(request, "learning/partials/steps.html", context)
    return HttpResponse(status=204)
