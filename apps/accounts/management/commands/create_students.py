"""
Create student accounts student01 … studentNN with random passwords and print
them as CSV (login,password) to hand out (SPEC.md → "Deployment").

Existing accounts are left alone, so running it again with a larger N adds the
missing ones only; their passwords are not printed again (they are not stored
in clear anywhere). Logins always have two digits, so N is at most 99: a third
digit would give the same students new logins on a rerun (student001 is not
student01).
"""

import csv
import secrets

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

# No characters that are easy to confuse when copied from paper: 0/O, 1/l/I.
PASSWORD_ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PASSWORD_LENGTH = 8
PREFIX = "student"
MAX_STUDENTS = 99


def make_password():
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(PASSWORD_LENGTH))


def login_for(number):
    return f"{PREFIX}{number:02d}"


class Command(BaseCommand):
    help = "Create student01 … studentNN with random passwords; print new ones as CSV."

    def add_arguments(self, parser):
        parser.add_argument("count", type=int, help="How many student accounts there should be.")

    def handle(self, *args, count, **options):
        if not 1 <= count <= MAX_STUDENTS:
            raise CommandError(f"The count must be between 1 and {MAX_STUDENTS}.")
        User = get_user_model()
        logins = [login_for(number) for number in range(1, count + 1)]
        # All or nothing, and the passwords are printed only once the accounts are
        # committed: an interrupted run never leaves accounts whose passwords were lost.
        # The row locks of select_for_update don't cover new rows, so a parallel run
        # fails on the unique login instead of creating duplicates, and rolls back.
        new = []
        with transaction.atomic():
            existing = set(
                User.objects.select_for_update()
                .filter(username__in=logins)
                .values_list("username", flat=True)
            )
            for login in logins:
                if login in existing:
                    continue
                password = make_password()
                User.objects.create_user(username=login, password=password)
                new.append((login, password))
        writer = csv.writer(self.stdout, lineterminator="\n")
        writer.writerow(["login", "password"])
        writer.writerows(new)
        self.stderr.write(f"Created {len(new)} account(s); {count - len(new)} already existed.")
