import re
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.urls import reverse

STATIC = Path(settings.BASE_DIR) / "static"
RAW_COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(")


def test_healthz(client):
    response = client.get(reverse("healthz"))
    assert response.status_code == 200
    assert response.content == b"ok"


@pytest.mark.django_db
def test_home_requires_login(client):
    response = client.get(reverse("home"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


def test_home_for_student(student_client):
    response = student_client.get(reverse("home"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "Векторные пространства" in html
    assert "Главная" in html
    assert "Материалы" in html


def test_materials_placeholder_for_student(student_client):
    assert student_client.get(reverse("materials")).status_code == 200


@pytest.mark.django_db
def test_materials_requires_login(client):
    assert client.get(reverse("materials")).status_code == 302


@pytest.mark.parametrize(
    "path",
    [
        "css/tokens.css",
        "css/base.css",
        "fonts/Graphik-Regular.woff2",
        "img/logo-short.svg",
        "js/htmx.min.js",
        "js/app.js",
        "vendor/katex/katex.min.js",
        "vendor/katex/katex.min.css",
        "vendor/katex/contrib/auto-render.min.js",
        "vendor/katex/fonts/KaTeX_Main-Regular.woff2",
    ],
)
def test_vendored_static_files_exist(path):
    assert (STATIC / path).is_file()


def _asset_urls(html):
    return re.findall(r'(?:src|href)="([^"]+)"', html)


def test_pages_reference_only_existing_local_assets(client, admin_client_staff, settings):
    """Every static reference resolves (production's manifest storage would raise
    otherwise), and nothing is loaded from another host (no CDNs)."""
    settings.DEBUG = True
    pages = [
        client.get(reverse("login")),
        admin_client_staff.get(reverse("home")),
        admin_client_staff.get(reverse("materials")),
        admin_client_staff.get(reverse("styleguide:index")),
    ]
    for response in pages:
        assert response.status_code == 200
        for url in _asset_urls(response.content.decode()):
            assert not re.match(r"^(https?:)?//", url), url
            if url.startswith(settings.STATIC_URL) or url.startswith("/" + settings.STATIC_URL):
                path = url.split(settings.STATIC_URL, 1)[1]
                assert finders.find(path), url


def _declarations(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return re.findall(r"(?<![\w-])([a-z-]+)\s*:\s*([^;{}]+);", css)


def test_components_use_token_colours_only():
    """Components in base.css take colours from tokens.css variables, never raw values."""
    css = (STATIC / "css/base.css").read_text()
    offenders = [f"{p}: {v}" for p, v in _declarations(css) if RAW_COLOUR.search(v)]
    assert offenders == []


def test_colour_check_catches_raw_values_but_not_selectors():
    css = "#add-answer { color: var(--color-text); } .a { border-color: rgb(1 2 3 / 30%); }"
    raw = [value for _, value in _declarations(css) if RAW_COLOUR.search(value)]
    assert raw == ["rgb(1 2 3 / 30%)"]
