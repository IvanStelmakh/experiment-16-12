from django.contrib import admin
from django.urls import include, path

from apps.core import views as core_views
from apps.learning import views as learning

urlpatterns = [
    path("", learning.home, name="home"),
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
    path("healthz/", core_views.healthz, name="healthz"),
    path("", include("apps.accounts.urls")),
    path("styleguide/", include("apps.styleguide.urls")),
    path("admin/", admin.site.urls),
]
