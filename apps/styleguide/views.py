from django.contrib.auth.mixins import UserPassesTestMixin
from django.http import Http404
from django.views.generic import TemplateView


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


class StyleGuideView(StaffOnlyMixin, TemplateView):
    template_name = "styleguide/index.html"
    extra_context = {"color_groups": COLOR_GROUPS, "spaces": SPACES, "radii": RADII}


class DialogDemoView(StaffOnlyMixin, TemplateView):
    """Returns the dialog fragment loaded via HTMX on the style guide page."""

    template_name = "styleguide/partials/dialog.html"
