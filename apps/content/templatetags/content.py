import re

from django import template
from django.utils.safestring import mark_safe

from apps.content.rendering import render_markdown, render_user_markdown

register = template.Library()


@register.filter
def markdown(text, image_base=""):
    """{{ section.text|markdown:section.image_base }}: sanitised HTML, math kept for KaTeX."""
    return mark_safe(render_markdown(text, image_base))  # noqa: S308 (sanitised by nh3)


@register.filter
def user_markdown(text):
    """Markdown written by a student or the AI (answers, feedback, conversations):
    like course text, but without images, ids or classes, and not cached."""
    return mark_safe(render_user_markdown(text))  # noqa: S308 (sanitised by nh3)


SUPERSCRIPTS = str.maketrans("0123456789n", "⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ")
INLINE_MATH = re.compile(r"\$([^$]+)\$")


def plain_math(formula):
    formula = formula.replace("\\mathbb{R}", "ℝ")
    formula = re.sub(r"\^\{?([0-9n]+)\}?", lambda m: m[1].translate(SUPERSCRIPTS), formula)
    formula = re.sub(r"\\[a-zA-Z]+", "", formula)
    return formula.replace("{", "").replace("}", "").strip()


@register.filter
def plain_title(text):
    """A title with formulas as plain text, for the browser tab: «в $\\mathbb{R}^n$» →
    «в ℝⁿ»."""
    return INLINE_MATH.sub(lambda m: plain_math(m[1]), text or "")
