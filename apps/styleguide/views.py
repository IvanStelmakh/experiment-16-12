from django.contrib.auth.mixins import UserPassesTestMixin
from django.http import Http404
from django.views.generic import TemplateView

from apps.content.models import ProblemStep
from apps.learning.plans import VerificationPlan


class StaffOnlyMixin(UserPassesTestMixin):
    """Internal pages: staff only (404 for everyone else)."""

    def test_func(self):
        return self.request.user.is_staff

    def handle_no_permission(self):
        raise Http404


# (CSS variable, usage), kept in sync with static/css/tokens.css.
COLOR_GROUPS = [
    (
        "Нейтральные",
        [
            ("--color-text", "Текст, заголовки"),
            ("--color-text-secondary", "Второстепенный текст"),
            ("--color-text-muted", "Подписи, плейсхолдеры"),
            ("--color-label", "Подписи полей"),
            ("--color-border", "Рамки, разделители"),
            ("--color-surface", "Чипсы, панели"),
            ("--color-primary", "Основные кнопки"),
            ("--color-dark", "Тёмные блоки"),
            ("--color-on-dark-border", "Рамки на тёмном"),
            ("--color-on-dark-secondary", "Второстепенный текст на тёмном"),
            ("--color-link", "Ссылки"),
        ],
    ),
    (
        "Статусы",
        [
            ("--color-success", "Успех"),
            ("--color-success-bg", "Фон успеха"),
            ("--color-danger", "Ошибка"),
            ("--color-danger-bg", "Фон ошибки"),
            ("--color-warning", "Предупреждение"),
            ("--color-warning-bg", "Фон предупреждения"),
            ("--color-info-bg", "Фон информации"),
            ("--color-accent-orange", "Акцент университета"),
            ("--color-accent-peach", "Мягкий тег"),
        ],
    ),
    (
        "Акценты",
        [
            ("--color-accent-yellow", "Акцент"),
            ("--color-accent-violet", "Акцент"),
            ("--color-accent-orange-alt", "Акцент"),
            ("--color-accent-green", "Акцент"),
            ("--color-grey-base", "Базовый серый"),
            ("--color-grey-aux", "Вспомогательный серый"),
        ],
    ),
]

SPACES = ["1", "2", "3", "4", "5", "6", "8", "10", "12", "16"]
RADII = ["xs", "sm", "md", "lg", "pill"]

ANSWER_EXAMPLES = [
    {
        "pk": 1,
        "number": 1,
        "title": "Свойства сложения",
        "prompt": "Выбери свойства сложения действительных чисел.",
        "answer_type": "choice",
        "multiple": True,
        "accepting": True,
        "turn": 1,
        "options": ["Коммутативность", "Ассоциативность", "Идемпотентность"],
    },
    {
        "pk": 2,
        "number": 2,
        "title": "Сумма векторов",
        "answer_type": "vector",
        "prompt": "Найди $(2; 3) + (1; 0)$.",
        "accepting": True,
        "turn": 2,
        "last": {"verdict": "wrong", "get_verdict_display": "Неверно", "answer": "(3; 0)"},
    },
    {
        "pk": 3,
        "number": 3,
        "title": "Коммутативность операции",
        "answer_type": "free_form",
        "plan": VerificationPlan(
            "Шаг 3",
            "Проверяем, зависит ли сумма от порядка слагаемых (аксиома 1).",
            r"Докажи $x \oplus y = y \oplus x$.",
            active=(3,),
        ),
        "accepting": True,
        "turn": 3,
        "last": {
            "verdict": "partial",
            "get_verdict_display": "Частично верно",
            "feedback": "Уточни, какое свойство сложения ты используешь.",
        },
    },
    {
        "pk": 4,
        "number": 4,
        "title": "Нейтральный элемент",
        "answer_type": "choice",
        "prompt": "Какое число нейтрально для сложения?",
        "last": {"number": 1, "verdict": "wrong", "get_verdict_display": "Неверно"},
        "choice_review": [
            {"text": "$0$", "correct": True, "selected": False},
            {"text": "$1$", "correct": False, "selected": True},
            {"text": "$-1$", "correct": False, "selected": False},
        ],
        "reference_answer": "$0$",
        "solution": "Для любого действительного числа $x$ выполняется $x+0=x$.",
        "reveal": {"confirmed_at": None},
    },
    {
        "pk": 5,
        "number": 5,
        "title": "Сумма чисел",
        "prompt": "Найди $2+1$.",
        "last": {"number": 1, "verdict": "correct", "get_verdict_display": "Верно", "answer": "3"},
        "done": True,
        "solution": "К двум прибавляем единицу и получаем следующее число $2+1=3$.",
        "conclusion": "Порядок слагаемых не влияет на сумму.",
    },
    {
        "pk": 6,
        "number": 6,
        "title": "Контрпример",
        "prompt": "Выбери три числа и проверь ассоциативность операции.",
        "answer_type": "mean_counter",
        "numeric_fields": ProblemStep(answer_type="mean_counter").numeric_fields,
        "accepting": True,
        "turn": 1,
    },
    {
        "pk": 7,
        "number": 7,
        "title": "Несколько чисел",
        "prompt": "Найди значения двух выражений.",
        "answer_type": "numbers",
        "numeric_fields": ProblemStep(
            answer_type="numbers", number_labels=["$2+3$", "$4+5$"]
        ).numeric_fields,
        "accepting": True,
        "turn": 1,
    },
    {
        "pk": 8,
        "number": 8,
        "title": "Свойства умножения",
        "prompt": "Укажи номера аксиом операций с действительными числами.",
        "last": {"number": 1, "verdict": "correct", "get_verdict_display": "Верно"},
        "property_rows": [
            ("$3(x+y)=3x+3y$", "7", "Дистрибутивность I"),
            (r"$1\cdot x=x$", "6", "Умножение на единицу"),
        ],
        "done": True,
    },
    {
        "pk": 9,
        "number": 9,
        "title": "Ассоциативность",
        "prompt": "Вычисли значения двух выражений.",
        "answer_type": "numbers_choice",
        "numeric_fields": ProblemStep(
            answer_type="numbers_choice", number_labels=["$(2+3)+4$", "$2+(3+4)$"]
        ).numeric_fields,
        "choice_prompt": "Достаточно ли одного примера для доказательства?",
        "options": ["Да", "Нет"],
        "accepting": True,
        "turn": 1,
    },
    {
        "pk": 10,
        "number": 10,
        "title": "Дистрибутивность",
        "prompt": r"Подбери контрпример для операции $x\oplus y=x+y+1$.",
        "answer_type": "dist_counter",
        "numeric_fields": ProblemStep(answer_type="dist_counter").numeric_fields,
        "accepting": True,
        "turn": 1,
    },
    {
        "pk": 11,
        "number": 11,
        "title": "Размерность вектора",
        "prompt": "Какова размерность вектора $(3, 0, 1)$?",
        "answer_type": "choice",
        "options": ["$1$", "$2$", "$3$"],
        "accepting": True,
        "attempt_limit": 1,
        "turn": 1,
    },
]


class StyleGuideView(StaffOnlyMixin, TemplateView):
    template_name = "styleguide/index.html"
    extra_context = {
        "color_groups": COLOR_GROUPS,
        "spaces": SPACES,
        "radii": RADII,
        "answer_examples": [{"attempt_limit": 3, **step} for step in ANSWER_EXAMPLES],
        "sample_problem": {"pk": 0, "status": "assisted"},
        "sample_messages": [
            {"role": "user", "text": "Как понять, что два вектора равны?"},
            {"role": "assistant", "text": "Сравни их компоненты. Равны ли $(2; 3)$ и $(3; 2)$?"},
        ],
        "intro": {
            "title": "Векторные пространства",
            "text": (
                "**Контекст**\n\nУ чисел и функций есть общие свойства.\n\n"
                "**Задача лонгрида**\n\nПроследи, как эти свойства обобщаются."
            ),
        },
        "sections": [
            {"number": 1, "title": "Действительные числа", "finished": True},
            {"number": 2, "title": "$n$-мерные векторы", "opened": True},
            {"number": 3, "title": "Векторные пространства"},
            {"number": 4, "title": "Заключение", "reading_only": True},
        ],
        "definitions": [
            {
                "topic": "Действительные числа",
                "name": "Действительное число",
                "text": r"Множество всех действительных чисел обозначается знаком $\mathbb{R}$.",
            },
            {
                "topic": "Векторы",
                "name": "Нулевой вектор",
                "text": r"Все компоненты вектора $\mathbf{0}$ равны нулю.",
            },
            {
                "topic": "Векторы",
                "name": "Сумма векторов",
                "text": "Сложи соответствующие компоненты векторов.",
            },
            {
                "topic": "Векторные пространства",
                "name": "Алгоритм проверки",
                "text": "Начни с проверки, что множество непустое.",
            },
        ],
    }


class DialogDemoView(StaffOnlyMixin, TemplateView):
    """Returns the dialog fragment loaded via HTMX on the style guide page."""

    template_name = "styleguide/partials/dialog.html"
