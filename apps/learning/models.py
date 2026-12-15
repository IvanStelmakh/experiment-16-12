from django.conf import settings
from django.db import models

from apps.content.models import Problem, Section


class IntroAcknowledgement(models.Model):
    student = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, primary_key=True
    )
    acknowledged_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student} · {self.acknowledged_at}"


class SectionProgress(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    section = models.ForeignKey(Section, on_delete=models.CASCADE)
    opened_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student", "section"], name="student_section_progress")
        ]

    def __str__(self):
        return f"{self.student} · {self.section}"


class PageView(models.Model):
    class Page(models.TextChoices):
        HOME = "home", "Главная"
        INTRO = "intro", "Введение"
        THEORY = "theory", "Теория"
        EXERCISE = "exercise", "Упражнение"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    page = models.CharField(max_length=16, choices=Page)
    section = models.ForeignKey(Section, on_delete=models.SET_NULL, null=True)
    problem = models.ForeignKey(Problem, on_delete=models.SET_NULL, null=True)
    automatic = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student} · {self.page} · {self.created_at}"
