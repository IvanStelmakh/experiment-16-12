from django.urls import path

from . import views

app_name = "styleguide"

urlpatterns = [
    path("", views.StyleGuideView.as_view(), name="index"),
    path("dialog/", views.DialogDemoView.as_view(), name="dialog"),
]
