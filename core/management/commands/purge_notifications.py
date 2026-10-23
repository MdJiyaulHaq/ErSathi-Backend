from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Notification

DEFAULT_RETENTION_DAYS = 90


class Command(BaseCommand):
    help = (
        "Delete read notifications older than --days (default "
        f"{DEFAULT_RETENTION_DAYS}). Unread notifications are always kept — "
        "the user has not seen them yet. Run on a schedule, e.g. daily."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--days",
            type=int,
            default=DEFAULT_RETENTION_DAYS,
            help="Retention period in days for read notifications.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report how many rows would be deleted without deleting.",
        )

    def handle(self, *args, **options):
        days = options["days"]
        cutoff = timezone.now() - timedelta(days=days)
        qs = Notification.objects.filter(is_read=True, created_at__lt=cutoff)

        count = qs.count()
        if options["dry_run"]:
            self.stdout.write(
                f"Would delete {count} read notification(s) older than "
                f"{days} day(s)."
            )
            return

        qs.delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"Purged {count} read notification(s) older than "
                f"{days} day(s)."
            )
        )
