from django.contrib import admin
from django.urls import include, path

from apps.core import views as core_views

urlpatterns = [
    path("", core_views.home, name="home"),
    path("materials/", core_views.materials, name="materials"),
    path("healthz/", core_views.healthz, name="healthz"),
    path("", include("apps.accounts.urls")),
    path("styleguide/", include("apps.styleguide.urls")),
    path("admin/", admin.site.urls),
]
