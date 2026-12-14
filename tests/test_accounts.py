import pytest
from asgiref.sync import async_to_sync
from django.contrib.auth import aauthenticate
from django.urls import reverse

from apps.accounts.forms import LOGIN_MAX_FAILURES
from apps.accounts.models import User


@pytest.mark.django_db
def test_login_is_normalised():
    user = User.objects.create_user("  Student07 ", password="pass12345")
    assert user.username == "student07"


@pytest.mark.django_db
@pytest.mark.parametrize("username", ["", "   ", None])
def test_blank_login_is_refused(username):
    with pytest.raises(ValueError):
        User.objects.create_user(username, password="pass12345")


@pytest.mark.django_db
def test_async_create_normalises_and_refuses_blank_login():
    from asgiref.sync import async_to_sync as run

    user = run(User.objects.acreate_user)("  Student08 ", password="pass12345")
    assert user.username == "student08"
    with pytest.raises(ValueError):
        run(User.objects.acreate_user)("   ", password="pass12345")
    assert not User.objects.filter(username="").exists()


@pytest.mark.django_db
def test_superuser_login_is_normalised():
    user = User.objects.create_superuser("Admin", password="pass12345")
    assert user.username == "admin"
    assert user.is_staff and user.is_superuser


@pytest.mark.django_db
def test_natural_key_lookup_ignores_case_and_spaces(student):
    assert User.objects.get_by_natural_key(" STUDENT01") == student


@pytest.mark.django_db
def test_async_authentication_ignores_case(student):
    # async_to_sync runs the database work on this thread, inside the test transaction.
    user = async_to_sync(aauthenticate)(username="Student01", password="pass12345")
    assert user == student


@pytest.mark.django_db
def test_login_ignores_case(client, student):
    response = client.post(reverse("login"), {"username": "STUDENT01", "password": "pass12345"})
    assert response.status_code == 302
    assert response.url == reverse("home")


@pytest.mark.django_db
def test_login_page_in_russian(client):
    html = client.get(reverse("login")).content.decode()
    assert "Логин" in html
    assert "Векторные пространства" in html


@pytest.mark.django_db
def test_login_errors_in_russian_with_ty(client, student):
    response = client.post(reverse("login"), {"username": "student01", "password": "wrong"})
    assert response.status_code == 200
    assert "Неверный логин или пароль." in response.content.decode()

    html = client.post(reverse("login"), {"username": "", "password": ""}).content.decode()
    assert "Введи логин." in html
    assert "Введи пароль." in html
    # The error is the element the invalid input's aria-describedby points at.
    assert 'aria-describedby="id_username_error"' in html
    assert 'id="id_username_error"' in html


@pytest.mark.django_db
def test_too_many_wrong_passwords_lock_the_login(client, student):
    for _ in range(LOGIN_MAX_FAILURES):
        client.post(reverse("login"), {"username": "student01", "password": "wrong"})
    response = client.post(reverse("login"), {"username": "Student01", "password": "pass12345"})
    assert response.status_code == 200
    assert "Слишком много неудачных попыток" in response.content.decode()


@pytest.mark.django_db
def test_lockout_is_per_login(client, student):
    User.objects.create_user("student02", password="pass12345")
    for _ in range(LOGIN_MAX_FAILURES):
        client.post(reverse("login"), {"username": "student01", "password": "wrong"})
    response = client.post(reverse("login"), {"username": "student02", "password": "pass12345"})
    assert response.status_code == 302


def _fail(client, login, forwarded_for, times=LOGIN_MAX_FAILURES):
    for _ in range(times):
        client.post(
            reverse("login"),
            {"username": login, "password": "wrong"},
            HTTP_X_FORWARDED_FOR=forwarded_for,
        )


def _login(client, login, forwarded_for):
    return client.post(
        reverse("login"),
        {"username": login, "password": "pass12345"},
        HTTP_X_FORWARDED_FOR=forwarded_for,
    )


@pytest.mark.django_db
def test_behind_proxy_lockout_is_per_client_address(client, student, settings):
    # Every request comes from the proxy's REMOTE_ADDR (the test client's 127.0.0.1);
    # the proxy appends the real client address to X-Forwarded-For.
    settings.TRUST_PROXY_HEADERS = True
    _fail(client, "student01", "203.0.113.5")
    assert _login(client, "student01", "203.0.113.5").status_code == 200
    assert _login(client, "student01", "198.51.100.7").status_code == 302


@pytest.mark.django_db
def test_forged_forwarded_entries_dont_dodge_the_lockout(client, student, settings):
    settings.TRUST_PROXY_HEADERS = True
    for n in range(LOGIN_MAX_FAILURES):
        # The client forges a new first entry each time; the proxy's last one stays.
        _fail(client, "student01", f"10.0.0.{n}, 203.0.113.5", times=1)
    assert _login(client, "student01", "1.2.3.4, 203.0.113.5").status_code == 200


@pytest.mark.django_db
def test_forwarded_for_ignored_without_a_proxy(client, student, settings):
    settings.TRUST_PROXY_HEADERS = False
    for n in range(LOGIN_MAX_FAILURES):
        _fail(client, "student01", f"203.0.113.{n}", times=1)
    # All from the same REMOTE_ADDR: locked whatever the header says.
    assert _login(client, "student01", "198.51.100.7").status_code == 200


@pytest.mark.django_db
def test_admin_login_is_throttled_too(client, admin_user):
    for _ in range(LOGIN_MAX_FAILURES):
        client.post(reverse("admin:login"), {"username": "admin", "password": "wrong"})
    response = client.post(reverse("admin:login"), {"username": "admin", "password": "pass12345"})
    assert response.status_code == 200
    assert "Слишком много неудачных попыток" in response.content.decode()


def test_logout(student_client):
    response = student_client.post(reverse("logout"))
    assert response.status_code == 302
    assert student_client.get(reverse("home")).status_code == 302


@pytest.fixture
def superuser_client(client, db):
    root = User.objects.create_superuser("root", password="pass12345")
    client.force_login(root)
    return client


def test_admin_creates_account_with_normalised_login(superuser_client):
    add_url = reverse("admin:accounts_user_add")
    assert superuser_client.get(add_url).status_code == 200
    data = {
        "username": "Student31",
        "usable_password": "true",
        "password1": "x7-long-pass-9",
        "password2": "x7-long-pass-9",
    }
    response = superuser_client.post(add_url, data)
    assert response.status_code == 302
    user = User.objects.get(username="student31")
    assert user.check_password("x7-long-pass-9")

    duplicate = superuser_client.post(add_url, {**data, "username": "STUDENT31"})
    assert duplicate.status_code == 200
    assert User.objects.filter(username="student31").count() == 1


def test_only_superusers_grant_admin_rights(client, admin_user):
    from django.contrib.auth.models import Permission

    admin_user.user_permissions.add(
        *Permission.objects.filter(codename__in=["change_user", "view_user"])
    )
    client.force_login(admin_user)
    url = reverse("admin:accounts_user_change", args=[admin_user.pk])
    html = client.get(url).content.decode()
    assert 'name="is_superuser"' not in html
    assert 'name="user_permissions"' not in html

    client.post(
        url,
        {
            "username": "admin",
            "is_active": "on",
            "is_staff": "on",
            "is_superuser": "on",
            "date_joined_0": "14.12.2026",
            "date_joined_1": "12:00:00",
        },
    )
    admin_user.refresh_from_db()
    assert not admin_user.is_superuser
