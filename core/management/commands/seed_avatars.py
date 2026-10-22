"""Fetch open-source avatar photos for profiles missing one.

Images come from i.pravatar.cc (CC0-licensed placeholder faces).
The URL is seeded per-username, so each user gets a stable, random
picture across runs. Run again later — existing avatars are kept;
use --force to re-fetch everyone.
"""

from urllib.request import Request, urlopen

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db.models import Q


class Command(BaseCommand):
    help = "Seed CC0 avatar photos for student profiles that lack one."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Re-fetch avatars for all profiles, not just empty ones.",
        )

    def handle(self, *args, **options):
        from core.models import StudentProfile

        qs = StudentProfile.objects.select_related("user")
        if not options["force"]:
            qs = qs.filter(Q(avatar__isnull=True) | Q(avatar=""))

        seeded = 0
        for profile in qs:
            username = profile.user.username
            url = f"https://i.pravatar.cc/256?u={username}"
            try:
                req = Request(url, headers={"User-Agent": "ersathi-seed"})
                data = urlopen(req, timeout=15).read()
                profile.avatar.save(f"{username}.jpg", ContentFile(data))
                seeded += 1
                self.stdout.write(f"  {username}: {len(data)} bytes")
            except Exception as exc:  # noqa: BLE001 — report and continue
                self.stderr.write(f"  {username}: failed ({exc})")

        self.stdout.write(
            self.style.SUCCESS(f"Seeded {seeded} avatar(s)")
        )
