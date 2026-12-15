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
    practice_started = models.BooleanField(default=False)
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


class Attempt(models.Model):
    class Verdict(models.TextChoices):
        CORRECT = "correct", "Верно"
        PARTIAL = "partial", "Частично верно"
        WRONG = "wrong", "Неверно"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    step = models.ForeignKey("content.ProblemStep", on_delete=models.CASCADE)
    number = models.PositiveSmallIntegerField()
    answer = models.TextField(blank=True)
    selected = models.JSONField(default=list, blank=True)
    photo = models.BinaryField(null=True)
    photo_type = models.CharField(max_length=16, blank=True)
    verdict = models.CharField(max_length=10, choices=Verdict)
    feedback = models.TextField(blank=True)
    note = models.TextField(blank=True)
    ai_usage = models.OneToOneField("ai.AIUsage", on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["student", "step", "number"], name="attempt_per_turn"),
            models.CheckConstraint(
                condition=models.Q(number__range=(1, 3)), name="three_attempts_per_step"
            ),
        ]

    def __str__(self):
        return f"{self.student} · {self.step} · {self.number}"


class SolutionView(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    step = models.ForeignKey("content.ProblemStep", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student", "step"], name="solution_per_student_step")
        ]

    def __str__(self):
        return f"{self.student} · {self.step}"
