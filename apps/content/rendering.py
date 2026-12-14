"""
Markdown with LaTeX math → safe HTML (SPEC.md → "Stack").

Math stays as $…$ / $$…$$ for KaTeX in the browser (static/js/app.js), so it is
taken out before markdown runs (markdown would eat backslashes, underscores and
asterisks inside it) and put back, HTML-escaped, after the HTML is sanitised.

Course content and text written by students or the AI (answers, feedback,
conversations) are rendered alike, except that the latter get no images (no
requests to outside addresses) and no ids or classes (no clashes with the page).
"""

import copy
import html
import re
import secrets
from functools import lru_cache

import markdown
import nh3
from django.conf import settings
from django.templatetags.static import static
from markdown.extensions import Extension
from markdown.preprocessors import Preprocessor
from markdown.treeprocessors import Treeprocessor

DISPLAY_MATH_RE = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
INLINE_MATH_RE = re.compile(r"(?<![\\$])\$(?!\$)([^$\n]+?)(?<!\\)\$")
# A formula's stand-in while markdown runs: "KATEXMATH<token>N<i>X", with a random
# token per call so that text can't contain one by chance or on purpose.
PLACEHOLDER = "KATEXMATH{token}N{index}X"

USER_TAGS = nh3.ALLOWED_TAGS - {"img"}
USER_ATTRIBUTES = copy.deepcopy(nh3.ALLOWED_ATTRIBUTES)
ALLOWED_ATTRIBUTES = copy.deepcopy(nh3.ALLOWED_ATTRIBUTES)
ALLOWED_ATTRIBUTES["*"] = ALLOWED_ATTRIBUTES.get("*", set()) | {"id", "class"}
# Only the ids and classes of footnotes and callouts get through: anything else
# could clobber the page's own ids or hook into app.js (e.g. .dialog-backdrop).
FOOTNOTE_ID_RE = re.compile(r"fn(ref)?:[\w-]+")
ALLOWED_CLASSES = {
    "footnote",
    "footnote-ref",
    "footnote-backref",
    "callout",
    "callout callout--key",
}
# Callouts whose label starts with these stand out: the statements to remember.
KEY_CALLOUTS = {"Определение", "Теорема", "Правило", "Следствие"}


def keep_footnote_attributes(tag, attribute, value):
    if attribute == "id":
        return value if FOOTNOTE_ID_RE.fullmatch(value) else None
    if attribute == "class":
        return value if value in ALLOWED_CLASSES else None
    return value


@lru_cache(maxsize=512)
def render_markdown(text, image_base=""):
    """
    Render course markdown to sanitised HTML. Images `img/…` are relative to the
    content folder `image_base` ("part1", or "" for content/ itself).

    Cached: content changes only on import (call render_markdown.cache_clear()
    when static storage changes, as tests do).
    """
    return render(text, image_base)


def render_user_markdown(text):
    """Markdown written by a student or the AI: not cached, no images, ids or
    classes."""
    return render(text, user=True)


def render(text, image_base="", user=False):
    token = secrets.token_hex(8)
    formulas = []

    def protect(match):
        formulas.append(match.group(0))
        return PLACEHOLDER.format(token=token, index=len(formulas) - 1)

    def protect_display(match):
        prefix = match.string[match.string.rfind("\n", 0, match.start()) + 1 : match.start()]
        placeholder = protect(match)
        if prefix.lstrip().startswith(">"):
            formulas[-1] = re.sub(r"(?m)^[ \t]*(?:> ?)+", "", formulas[-1])
        return placeholder

    text = DISPLAY_MATH_RE.sub(protect_display, text or "")
    text = INLINE_MATH_RE.sub(protect, text)

    converter = markdown.Markdown(
        extensions=[
            "footnotes",
            # Problem statements put «а)», «б)» on consecutive lines.
            "nl2br",
            "sane_lists",
            "tables",
            ContentExtension(image_base=image_base),
        ],
        extension_configs={"footnotes": {"BACKLINK_TITLE": "Вернуться к сноске %d"}},
        output_format="html",
    )
    if user:
        result = nh3.clean(converter.convert(text), tags=USER_TAGS, attributes=USER_ATTRIBUTES)
    else:
        result = nh3.clean(
            converter.convert(text),
            attributes=ALLOWED_ATTRIBUTES,
            attribute_filter=keep_footnote_attributes,
        )
    placeholder = re.compile(rf"KATEXMATH{token}N(\d+)X")
    return placeholder.sub(lambda m: html.escape(formulas[int(m[1])]), result)


class ContentExtension(Extension):
    def __init__(self, **kwargs):
        self.config = {"image_base": ["", "content folder the images are relative to"]}
        super().__init__(**kwargs)

    def extendMarkdown(self, md):  # noqa: N802 (markdown's API)
        md.preprocessors.register(BlockquoteSplitter(md), "split_blockquotes", 5)
        md.preprocessors.register(ListSeparator(md), "separate_lists", 4)
        md.treeprocessors.register(ImageProcessor(md, self.getConfig("image_base")), "images", 5)
        md.treeprocessors.register(FigureProcessor(md), "figures", 4)
        md.treeprocessors.register(CalloutProcessor(md), "callouts", 3)


LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")


class ListSeparator(Preprocessor):
    """
    A list right after a line of text («так, чтобы:» then «- векторы …») is a list:
    markdown wants a blank line before it, which the content (and the grader's
    feedback) doesn't always have.
    """

    def run(self, lines):
        result = []
        for line in lines:
            previous = result[-1] if result else ""
            if (
                LIST_ITEM_RE.match(line)
                and previous.strip()
                and not LIST_ITEM_RE.match(previous)
                and not previous.startswith((" ", "\t", ">"))
            ):
                result.append("")
            result.append(line)
        return result


class BlockquoteSplitter(Preprocessor):
    """
    Blockquotes separated by a blank line are separate (as in pandoc, which made
    content/): markdown would merge them, so an empty HTML comment goes between
    them (nh3 drops it from the output).
    """

    def run(self, lines):
        result = []
        for line in lines:
            if line.startswith(">") and len(result) >= 2:
                previous = next((item for item in reversed(result) if item.strip()), "")
                if not result[-1].strip() and previous.startswith(">"):
                    result.extend(["<!-- -->", ""])
            result.append(line)
        return result


class ImageProcessor(Treeprocessor):
    """img/… → the static URL of content/<base>/img/… (settings.STATICFILES_DIRS)."""

    def __init__(self, md, image_base):
        super().__init__(md)
        self.image_base = image_base

    def run(self, root):
        for img in root.iter("img"):
            src = img.get("src", "")
            if src.startswith("img/") and ".." not in src:
                path = "/".join(filter(None, ["content", self.image_base, src]))
                img.set("src", static_url(path))


def static_url(path):
    """
    The static URL of a file. A missing file (the import only warns about it) has
    no entry in the manifest of hashed names, where static() raises: it gets its
    plain URL and shows as a broken image instead of failing the page.
    """
    try:
        return static(path)
    except ValueError:
        return settings.STATIC_URL + path


class FigureProcessor(Treeprocessor):
    """
    A paragraph holding only an image becomes <figure>; an italic paragraph right
    after it («*Рисунок 1. …*») becomes its <figcaption>.
    """

    def run(self, root):
        for parent in list(root.iter()):
            children = list(parent)
            for index, child in enumerate(children):
                if not self.only_child(child, "p", "img"):
                    continue
                child.tag = "figure"
                following = children[index + 1] if index + 1 < len(children) else None
                if following is not None and self.only_child(following, "p", "em"):
                    parent.remove(following)
                    following.tag = "figcaption"
                    following.tail = None
                    child.append(following)

    @staticmethod
    def only_child(element, tag, child_tag):
        """Whether `element` is <tag> with nothing in it but one <child_tag>."""
        kids = list(element)
        return (
            element.tag == tag
            and len(kids) == 1
            and kids[0].tag == child_tag
            and not (element.text or "").strip()
            and not (kids[0].tail or "").strip()
        )


class CalloutProcessor(Treeprocessor):
    """
    A blockquote that opens with a bold label («> **Определение 3.**») is a callout;
    definitions, theorems, rules and corollaries are key ones (SPEC.md → "Parts and
    sections").
    """

    def run(self, root):
        for quote in root.iter("blockquote"):
            first = next(iter(quote), None)
            if first is None or first.tag != "p" or (first.text or "").strip():
                continue
            label = next(iter(first), None)
            if label is None or label.tag != "strong":
                continue
            # The first word, whatever space follows it (often a non-breaking one).
            words = (label.text or "").split()
            kind = words[0].rstrip(".") if words else ""
            quote.set("class", "callout callout--key" if kind in KEY_CALLOUTS else "callout")
