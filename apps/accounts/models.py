from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as BaseUserManager
from django.db import models
from django.db.models.functions import Lower


def normalize_username(username):
    """Logins are stored lowercased, so case and surrounding spaces don't matter."""
    return (username or "").strip().lower()


class UserManager(BaseUserManager):
    """Django's manager, with logins compared case-insensitively."""

    use_in_migrations = True

    # Login looks up the stored (normalised) form: both the sync and the async variant.
    def get_by_natural_key(self, username):
        return self.get(username=normalize_username(username))

    async def aget_by_natural_key(self, username):
        return await self.aget(username=normalize_username(username))

    # Both create_user and acreate_user (and the superuser variants) build the user
    # here, so the login is normalised before Django's check that it isn't blank.
    def _create_user_object(self, username, email, password, **extra_fields):
        return super()._create_user_object(
            normalize_username(username), email, password, **extra_fields
        )


class User(AbstractUser):
    """
    An account: a generated login + password pair (create_students). Students are
    plain users; the admin is staff (SPEC.md → "Roles"). No names or emails are
    needed: students are identified by login only.
    """

    objects = UserManager()

    class Meta:
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"
        constraints = [
            # Guards against mixed-case duplicates written without save()
            # (bulk_create, update, raw SQL).
            models.UniqueConstraint(Lower("username"), name="accounts_user_username_ci_unique"),
        ]

    def __str__(self):
        return self.username

    def clean(self):
        super().clean()
        self.username = normalize_username(self.username)

    def save(self, *args, **kwargs):
        self.username = normalize_username(self.username)
        super().save(*args, **kwargs)
