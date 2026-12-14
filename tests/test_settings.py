import pytest
from django.core.exceptions import ImproperlyConfigured

from config.settings import env_list, env_secret


def test_secret_starting_with_dollar_is_read_verbatim(monkeypatch):
    monkeypatch.setenv("TEST_SECRET", "$k9(x=+q2-ab")
    assert env_secret("TEST_SECRET") == "$k9(x=+q2-ab"


def test_missing_secret_without_default(monkeypatch):
    monkeypatch.delenv("TEST_SECRET", raising=False)
    with pytest.raises(ImproperlyConfigured):
        env_secret("TEST_SECRET")
    assert env_secret("TEST_SECRET", default="") == ""


def test_list_ignores_spaces(monkeypatch):
    monkeypatch.setenv("TEST_HOSTS", "learn.example.edu, localhost ,")
    assert env_list("TEST_HOSTS") == ["learn.example.edu", "localhost"]
