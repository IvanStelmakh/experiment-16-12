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


class CurrentSteps(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(retired_at__isnull=True)


class ProblemStep(models.Model):
    class AnswerType(models.TextChoices):
        NUMBER = "number", "число"
        NUMBERS = "numbers", "числа"
        NUMBERS_CHOICE = "numbers_choice", "числа и выбор"
        MEAN_COUNTER = "mean_counter", "контрпример для среднего"
        DIST_COUNTER = "dist_counter", "контрпример для дистрибутивности"
        VECTOR = "vector", "вектор"
        CHOICE = "choice", "выбор"
        FREE_FORM = "free_form", "развёрнутый"

    problem = models.ForeignKey(Problem, on_delete=models.CASCADE, related_name="steps")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=255, blank=True)
    prompt = models.TextField(blank=True)
    answer_type = models.CharField(max_length=16, choices=AnswerType)
    reference_answer = models.TextField(blank=True)
    number_labels = models.JSONField(default=list, blank=True)
    property_names = models.JSONField(default=list, blank=True)
    choice_prompt = models.TextField(blank=True)
    grading_criteria = models.TextField(blank=True)
    choice_options = models.JSONField(default=list, blank=True)
    solution = models.TextField(blank=True)
    conclusion = models.TextField(blank=True)
    retired_at = models.DateTimeField(null=True, editable=False)

    objects = CurrentSteps()

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(
                fields=["problem", "number"],
                condition=models.Q(retired_at__isnull=True),
                name="step_problem_number",
            )
        ]

    def __str__(self):
        return f"{self.problem}.{self.number}"

    @property
    def correct_indices(self):
        return [i for i, option in enumerate(self.choice_options) if option["correct"]]

    @property
    def multiple(self):
        return len(self.correct_indices) > 1

    @property
    def attempt_limit(self):
        # A calculation with a choice is graded as a single, multi-field answer.
        return 1 if self.answer_type == self.AnswerType.CHOICE and not self.multiple else 3

    @property
    def numeric_fields(self):
        if self.answer_type == self.AnswerType.MEAN_COUNTER:
            return [
                ("x", "$x$"),
                ("y", "$y$"),
                ("z", "$z$"),
                ("lhs", r"$(x \oplus y) \oplus z$"),
                ("rhs", r"$x \oplus (y \oplus z)$"),
            ]
        if self.answer_type == self.AnswerType.DIST_COUNTER:
            return [
                ("alpha", r"$\alpha$"),
                ("x", "$x$"),
                ("y", "$y$"),
                ("lhs", r"$\alpha(x\oplus y)$"),
                ("rhs", r"$(\alpha x)\oplus(\alpha y)$"),
            ]
        if self.answer_type in (self.AnswerType.NUMBERS, self.AnswerType.NUMBERS_CHOICE):
            return [(f"value_{i}", label) for i, label in enumerate(self.number_labels, 1)]
        return []
