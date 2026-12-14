import hashlib

from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError

from .models import normalize_username

LOGIN_MAX_FAILURES = 10
LOGIN_LOCK_SECONDS = 15 * 60


def client_address(request):
    """
    The address the request came from. Behind a reverse proxy REMOTE_ADDR is the
    proxy's for everyone, so with TRUST_PROXY_HEADERS the address is the last entry
    of X-Forwarded-For: the one our proxy appended. Entries before it come from the
    client and could be forged to dodge the lockout.
    """
    if settings.TRUST_PROXY_HEADERS:
        forwarded = [
            part.strip()
            for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")
            if part.strip()
        ]
        if forwarded:
            return forwarded[-1]
    return request.META.get("REMOTE_ADDR", "")


class ThrottledLoginMixin:
    """
    After LOGIN_MAX_FAILURES wrong passwords for one login from one address,
    refuse to sign in with it from there for a while, even with the right
    password: someone mistyping a login from another address doesn't lock it
    for its student. Counted in the cache (per process with the default
    local-memory cache: a few workers multiply the limit; a restart clears it).
    """

    def _failures_key(self):
        login = normalize_username(str(self.data.get("username") or ""))
        request = getattr(self, "request", None)
        address = client_address(request) if request else ""
        return "login-failures:" + hashlib.sha256(f"{login}|{address}".encode()).hexdigest()

    def clean(self):
        key = self._failures_key()
        if cache.get(key, 0) >= LOGIN_MAX_FAILURES:
            raise ValidationError(
                "Слишком много неудачных попыток. Попробуй ещё раз через 15 минут.",
                code="too_many",
            )
        try:
            return super().clean()
        except ValidationError:
            cache.add(key, 0, LOGIN_LOCK_SECONDS)
            try:
                cache.incr(key)
            except ValueError:  # expired in between
                cache.set(key, 1, LOGIN_LOCK_SECONDS)
            raise


class LoginForm(ThrottledLoginMixin, AuthenticationForm):
    """Sign-in by login and password, with the design kit's field classes."""

    error_messages = {
        "invalid_login": "Неверный логин или пароль.",
        "inactive": "Этот аккаунт отключён.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        username = self.fields["username"]
        username.label = "Логин"
        username.error_messages["required"] = "Введи логин."
        username.widget.attrs.update(
            {"class": "input", "autocapitalize": "none", "spellcheck": "false"}
        )
        password = self.fields["password"]
        password.widget.attrs["class"] = "input"
        password.error_messages["required"] = "Введи пароль."


class AdminLoginForm(ThrottledLoginMixin, AdminAuthenticationForm):
    """The admin's own sign-in form, with the same limit on wrong passwords."""
