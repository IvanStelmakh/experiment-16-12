from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render


def healthz(request):
    """Liveness check for the server (no database access)."""
    return HttpResponse("ok", content_type="text/plain")


@login_required
def home(request):
    """«Главная»: a placeholder until step 3 (SPEC.md → "Main screen")."""
    return render(request, "core/home.html")


@login_required
def materials(request):
    """«Материалы»: a placeholder until step 3 (SPEC.md → "Materials screen")."""
    return render(request, "core/materials.html")
