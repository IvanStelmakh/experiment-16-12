from django.db import models


class Intro(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    title = models.CharField(max_length=255)
    text = models.TextField()

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name="intro_singleton")]

    def __str__(self):
        return self.title


class Definition(models.Model):
    topic = models.CharField(max_length=255, blank=True, default="")
    name = models.CharField(max_length=255)
    text = models.TextField()
    order = models.PositiveIntegerField(unique=True)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name


class Section(models.Model):
    number = models.PositiveIntegerField(unique=True)
    title = models.CharField(max_length=255)
    text = models.TextField()
    order = models.PositiveIntegerField()

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.title


class Problem(models.Model):
    number = models.PositiveIntegerField()
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="problems")
    statement = models.TextField()
    solution = models.TextField(blank=True)
    order = models.PositiveIntegerField()

    class Meta:
        ordering = ["order", "number"]
        constraints = [
            models.UniqueConstraint(fields=["section", "number"], name="problem_section_number")
        ]

    def __str__(self):
        return f"{self.section.number}.{self.number}"


class ProblemStep(models.Model):
    class AnswerType(models.TextChoices):
        NUMBER = "number", "число"
        VECTOR = "vector", "вектор"
        CHOICE = "choice", "выбор"
        FREE_FORM = "free_form", "развёрнутый"

    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="steps")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=255, blank=True)
    prompt = models.TextField(blank=True)
    answer_type = models.CharField(max_length=16, choices=AnswerType)
    reference_answer = models.TextField(blank=True)
    choice_options = models.JSONField(default=list, blank=True)
    solution = models.TextField(blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["problem", "number"], name="step_problem_number")
        ]

    def __str__(self):
        return f"{self.problem}.{self.number}"
