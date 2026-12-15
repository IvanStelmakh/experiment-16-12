from django.contrib import admin
from django.urls import include, path

from apps.ai import views as ai
from apps.core import views as core_views
from apps.learning import views as learning

urlpatterns = [
    path("", learning.home, name="home"),
    path("assistant/", ai.chat, name="general_assistant"),
    path("materials/<int:section_number>/assistant/", ai.chat, name="section_assistant"),
    path("intro/acknowledge/", learning.acknowledge_intro, name="acknowledge_intro"),
    path("materials/", learning.materials, name="materials"),
    path("materials/intro/", learning.introduction, name="introduction"),
    path("materials/<int:section_number>/", learning.reader, name="section"),
    path(
        "materials/<int:section_number>/exercises/<int:problem_number>/",
        learning.reader,
        name="exercise",
    ),
    path("materials/<int:section_number>/views/", learning.visible_pane, name="visible_pane"),
    path("practice/preview/", learning.preview, name="answer_preview"),
    path("practice/photos/<int:attempt_id>/", learning.answer_photo, name="answer_photo"),
    path(
        "practice/<int:problem_id>/<int:step_id>/attempt/<int:turn>/",
        learning.answer,
        name="submit_answer",
    ),
    path(
        "practice/<int:problem_id>/<int:step_id>/confirm/",
        learning.answer,
        name="confirm_solution",
    ),
    path("healthz/", core_views.healthz, name="healthz"),
    path("", include("apps.accounts.urls")),
    path("styleguide/", include("apps.styleguide.urls")),
    path("admin/", admin.site.urls),
]
