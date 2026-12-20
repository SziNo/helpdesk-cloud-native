"""Create the admin user if it does not exist yet: safe to run before every rollout.

Django's own `createsuperuser --noinput` fails when the user exists, so a deploy that runs it every
time would either fail from the second release on, or hide the error with `|| true` (and every other
error with it). This command does nothing when the user is already there: a password changed in the
admin site is never overwritten.

Reads the same environment variables as `createsuperuser --noinput`:
DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_NAME, DJANGO_SUPERUSER_PASSWORD (all required).
"""

import os

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User, normalize_email

REQUIRED = ("DJANGO_SUPERUSER_EMAIL", "DJANGO_SUPERUSER_NAME", "DJANGO_SUPERUSER_PASSWORD")


class Command(BaseCommand):
    help = "Create the admin user from DJANGO_SUPERUSER_* variables, unless it exists."

    def handle(self, *args, **options):
        missing = [name for name in REQUIRED if not os.environ.get(name)]
        if missing:
            raise CommandError(f"Missing environment variables: {', '.join(missing)}")

        email = normalize_email(os.environ["DJANGO_SUPERUSER_EMAIL"])
        if User.objects.filter(email=email).exists():
            self.stdout.write(f"Admin user {email} already exists: unchanged")
            return

        User.objects.create_superuser(
            email=email,
            name=os.environ["DJANGO_SUPERUSER_NAME"],
            password=os.environ["DJANGO_SUPERUSER_PASSWORD"],
        )
        # The e-mail only: the password is never printed (it would end up in the deploy's log)
        self.stdout.write(self.style.SUCCESS(f"Admin user {email} created"))
