from django.conf import settings
from django.db import models
from django.utils import timezone


class AIUsage(models.Model):
    class Kind(models.TextChoices):
        GRADING = "grading", "Проверка ответа"
        SECTION = "section", "Помощник раздела"
        GENERAL = "general", "Общий помощник"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    kind = models.CharField(max_length=16, choices=Kind)
    model = models.CharField(max_length=128)
    request_id = models.CharField(max_length=255)
    input_tokens = models.PositiveIntegerField()
    cached_tokens = models.PositiveIntegerField()
    cache_write_tokens = models.PositiveIntegerField()
    output_tokens = models.PositiveIntegerField()
    cost_usd = models.DecimalField(max_digits=16, decimal_places=10)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"{self.kind} · {self.model} · {self.created_at}"


class Reservation(models.Model):
    """Short-lived budget hold while the provider runs outside a transaction."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    cost_usd = models.DecimalField(max_digits=16, decimal_places=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.user} · {self.created_at}"


class GradingReservation(Reservation):
    kind = AIUsage.Kind.GRADING


class AssistantReservation(Reservation):
    # Both assistants share the same one-to-one slot for each student.
    kind = models.CharField(max_length=16, choices=AIUsage.Kind)
    section = models.ForeignKey("content.Section", null=True, on_delete=models.CASCADE)
    question = models.TextField(blank=True)
    submission_id = models.UUIDField(null=True)


class Conversation(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    section = models.ForeignKey("content.Section", null=True, on_delete=models.CASCADE)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "section"], nulls_distinct=False, name="student_conversation"
            )
        ]

    def __str__(self):
        return f"{self.student} · {self.section or 'Главная'}"


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "Ты"
        ASSISTANT = "assistant", "ИИ"

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=16, choices=Role)
    # Only the question carries the browser's ID. The provider request ID stays on AIUsage.
    submission_id = models.UUIDField(null=True, db_index=True)
    text = models.TextField()
    ai_usage = models.OneToOneField(AIUsage, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"{self.role} · {self.created_at}"
