from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apps.content.models import Definition, Intro, Problem, Section

from .models import IntroAcknowledgement, PageView, SectionProgress


def course_sections(student):
    progress = dict(
        SectionProgress.objects.filter(student=student).values_list("section_id", "finished_at")
    )
    sections = list(Section.objects.defer("text"))
    for section in sections:
        section.opened = section.pk in progress
        section.finished = bool(progress.get(section.pk))
    return sections


@login_required
@require_GET
@never_cache
def home(request):
    sections = course_sections(request.user)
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
    current = next((section for section in sections if not section.finished), sections[0])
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


def record_opening(student, section, problem, has_exercises):
    if student.is_staff:
        return
    progress, _ = SectionProgress.objects.get_or_create(student=student, section=section)
    if not has_exercises and not progress.finished_at:
        SectionProgress.objects.filter(pk=progress.pk, finished_at=None).update(
            finished_at=timezone.now()
        )
    PageView.objects.create(
        student=student,
        section=section,
        problem=problem,
        page=PageView.Page.EXERCISE if problem else PageView.Page.THEORY,
    )


@login_required
@require_GET
@never_cache
@transaction.atomic
def reader(request, section_number, problem_number=None):
    section = get_object_or_404(Section.objects.defer("text"), number=section_number)
    problems = list(section.problems.only("number", "order", "section_id"))
    context = {
        "section": section,
        "problems": problems,
        "exercise_open": problem_number is not None,
    }
    selected = None
    if problems or problem_number is not None:
        index = 0
        if problem_number is not None:
            index = next(
                (i for i, item in enumerate(problems) if item.number == problem_number), None
            )
            if index is None:
                raise Http404
        selected = problems[index]
        context.update(
            problem=selected,
            position=index + 1,
            previous=problems[index - 1] if index else None,
            following=problems[index + 1] if index + 1 < len(problems) else None,
            step=selected.steps.only("number", "title", "prompt").first(),
            step_count=selected.steps.count(),
        )

    # The sidebar needs the new status during rendering. Roll it back with
    # the page view if the full page or the exercise fragment fails to render.
    record_opening(
        request.user, section, selected if problem_number is not None else None, bool(problems)
    )
    sections = course_sections(request.user)
    context["sections"] = sections
    context["next_section"] = next((item for item in sections if item.order > section.order), None)
    if request.htmx and request.htmx.target == "practice" and problem_number is not None:
        return render(request, "learning/partials/practice.html", context)
    return render(request, "core/materials.html", context)


@login_required
@require_POST
def visible_pane(request, section_number):
    """Record a pane revealed by the viewport or a tab without another page GET."""
    section = get_object_or_404(Section, number=section_number)
    number = request.POST.get("problem")
    problem = None
    if number is not None:
        if not number.isascii() or not number.isdigit() or len(number) > 9:
            raise Http404
        problem = get_object_or_404(Problem, section=section, number=int(number))
    if not request.user.is_staff:
        PageView.objects.create(
            student=request.user,
            section=section,
            problem=problem,
            page=PageView.Page.EXERCISE if problem else PageView.Page.THEORY,
            automatic=request.POST.get("automatic") == "1",
        )
    return HttpResponse(status=204)
