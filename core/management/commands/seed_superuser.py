"""Seed an idempotent superuser for development/deployment bootstrap."""

import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.models import User


class Command(BaseCommand):
    """Create or refresh a superuser from env vars / CLI flags."""

    help = (
        "Idempotently creates/updates a superuser. "
        "Safe to run repeatedly — re-running resets the account to the "
        "configured credentials."
    )

    def add_arguments(self, parser):
        """Register optional credential overrides."""
        parser.add_argument("--username", help="Superuser username (login)")
        parser.add_argument("--email", help="Superuser email")
        parser.add_argument("--password", help="Superuser password")

    def handle(self, *args, **options):
        """Create/update the superuser; refuse defaults when DEBUG is off."""
        username = (
            options["username"]
            or os.environ.get("SEED_ADMIN_USERNAME")
            or "md"
        )
        email = (
            options["email"]
            or os.environ.get("SEED_ADMIN_EMAIL")
            or "md@ersathi.local"
        )
        password = (
            options["password"]
            or os.environ.get("SEED_ADMIN_PASSWORD")
            or "newuser@123"
        )

        # Safety: default credentials must never reach a production database.
        # In prod, credentials must be provided explicitly via env/flags.
        explicit = (
            os.environ.get("SEED_ADMIN_USERNAME")
            and os.environ.get("SEED_ADMIN_PASSWORD")
        )
        if not settings.DEBUG and not explicit:
            raise CommandError(
                "Refusing to seed a superuser with default credentials while "
                "DEBUG=False. Set SEED_ADMIN_USERNAME and SEED_ADMIN_PASSWORD "
                "(and optionally SEED_ADMIN_EMAIL) in the environment."
            )

        user, created = User.objects.update_or_create(
            username=username,
            defaults={
                "email": email,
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
