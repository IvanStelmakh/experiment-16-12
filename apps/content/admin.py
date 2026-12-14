from django.contrib import admin

from .models import Definition, Intro, Problem, ProblemStep, Section


@admin.register(Intro, Definition, Section, Problem, ProblemStep)
class ReadOnlyContentAdmin(admin.ModelAdmin):
    def has_view_permission(self, request, obj=None):
        return request.user.is_staff

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
