from django.http import HttpResponse


def healthz(request):
    """Liveness check for the server (no database access)."""
    return HttpResponse("ok", content_type="text/plain")
