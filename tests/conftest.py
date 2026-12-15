import pytest
from django.core.cache import cache
from django.test import Client

from apps.accounts.models import User


@pytest.fixture(autouse=True)
def _test_settings(settings):
    """Tests don't depend on the developer's .env: plain static storage (references
    are checked in test_smoke), and a fast password hasher."""
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    settings.OPENAI_API_KEY = ""
    settings.ASSISTANT_MODEL = "gpt-6.1-terra"
    settings.ASSISTANT_RATES_USD = ()
    settings.ASSISTANT_DAILY_MESSAGES = 100
    settings.GRADER_MODEL = "gpt-6.1-terra"
    settings.GRADER_RATES_USD = ()
    settings.GRADING_DAILY_LIMIT = 60
    settings.AI_MONTHLY_BUDGET_USD = 50
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def student(db):
    return User.objects.create_user("student01", password="pass12345")


@pytest.fixture
def admin_user(db):
    return User.objects.create_user("admin", password="pass12345", is_staff=True)


@pytest.fixture
def student_client(student):
    client = Client()
    client.force_login(student)
    return client


@pytest.fixture
def admin_client_staff(admin_user):
    client = Client()
    client.force_login(admin_user)
    return client
