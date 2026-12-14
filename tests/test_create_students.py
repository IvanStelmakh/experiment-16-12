import csv
import io

import pytest
from django.core.management import CommandError, call_command

from apps.accounts.management.commands.create_students import (
    PASSWORD_ALPHABET,
    PASSWORD_LENGTH,
)
from apps.accounts.models import User


def run(count):
    out, err = io.StringIO(), io.StringIO()
    call_command("create_students", str(count), stdout=out, stderr=err)
    return list(csv.reader(io.StringIO(out.getvalue()))), err.getvalue()


@pytest.mark.django_db
def test_creates_numbered_students_with_csv():
    rows, err = run(3)
    assert rows[0] == ["login", "password"]
    assert [login for login, _ in rows[1:]] == ["student01", "student02", "student03"]
    for login, password in rows[1:]:
        user = User.objects.get(username=login)
        assert user.check_password(password)
        assert not user.is_staff
    assert "Created 3" in err


@pytest.mark.django_db
def test_passwords_are_random_and_unambiguous():
    rows, _ = run(30)
    passwords = [password for _, password in rows[1:]]
    assert len(set(passwords)) == 30
    for password in passwords:
        assert len(password) == PASSWORD_LENGTH
        assert set(password) <= set(PASSWORD_ALPHABET)
    assert not set("0O1lI") & set(PASSWORD_ALPHABET)


@pytest.mark.django_db
def test_rerun_leaves_existing_accounts_alone():
    first, _ = run(2)
    old_password = dict(first[1:])["student01"]
    rows, err = run(4)
    assert [login for login, _ in rows[1:]] == ["student03", "student04"]
    assert User.objects.get(username="student01").check_password(old_password)
    assert "2 already existed" in err


@pytest.mark.django_db
def test_logins_keep_two_digits_up_to_the_limit():
    run(30)
    rows, _ = run(99)
    # A rerun with a larger count adds to the same logins, never a second set.
    assert rows[1][0] == "student31"
    assert rows[-1][0] == "student99"
    assert User.objects.count() == 99


@pytest.mark.django_db
def test_failed_run_creates_nothing_and_prints_no_passwords(monkeypatch):
    from apps.accounts.management.commands import create_students

    calls = []
    real = User.objects.create_user

    def failing_create_user(*args, **kwargs):
        calls.append(kwargs["username"])
        if len(calls) == 3:
            raise RuntimeError("database went away")
        return real(*args, **kwargs)

    manager = create_students.get_user_model().objects
    monkeypatch.setattr(manager, "create_user", failing_create_user)
    out = io.StringIO()
    with pytest.raises(RuntimeError):
        call_command("create_students", "5", stdout=out, stderr=io.StringIO())
    assert User.objects.count() == 0
    assert out.getvalue() == ""


@pytest.mark.django_db
@pytest.mark.parametrize("count", [0, 100])
def test_count_out_of_range(count):
    with pytest.raises(CommandError):
        call_command("create_students", str(count), stdout=io.StringIO())
