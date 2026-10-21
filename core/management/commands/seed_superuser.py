import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.models import User


class Command(BaseCommand):
    help = (
        "Idempotently creates/updates a superuser. "
        "Safe to run repeatedly — re-running resets the account to the "
        "configured credentials."
    )

    def add_arguments(self, parser):
        parser.add_argument("--email", help="Superuser email (login)")
        parser.add_argument("--username", help="Superuser username")
        parser.add_argument("--password", help="Superuser password")

    def handle(self, *args, **options):
        email = (
            options["email"]
            or os.environ.get("SEED_ADMIN_EMAIL")
            or "md@ersathi.local"
        )
        username = (
            options["username"]
            or os.environ.get("SEED_ADMIN_USERNAME")
            or "md"
        )
        password = (
            options["password"]
            or os.environ.get("SEED_ADMIN_PASSWORD")
            or "newuser@123"
        )

        # Safety: default credentials must never reach a production database.
        # In prod, all three values must be provided explicitly via env/flags.
        explicit = (
            os.environ.get("SEED_ADMIN_EMAIL")
            and os.environ.get("SEED_ADMIN_PASSWORD")
        )
        if not settings.DEBUG and not explicit:
            raise CommandError(
                "Refusing to seed a superuser with default credentials while "
                "DEBUG=False. Set SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD "
                "(and optionally SEED_ADMIN_USERNAME) in the environment."
            )

        user, created = User.objects.update_or_create(
            email=email,
            defaults={
                "username": username,
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        # Always set — keeps the seed deterministic and re-runnable.
        user.set_password(password)
        user.save()

        verb = "Created" if created else "Updated"
        self.stdout.write(
            self.style.SUCCESS(f"{verb} superuser '{username}' <{email}>")
        )
