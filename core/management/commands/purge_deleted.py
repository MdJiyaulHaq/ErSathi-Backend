from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.serializers import DELETION_GRACE


class Command(BaseCommand):
    help = (
        "Anonymize accounts whose soft-delete grace period has expired "
        "(run on a schedule, e.g. daily). Progress data is kept for "
        "leaderboard aggregates; only PII is removed."
    )

    def handle(self, *args, **options):
        cutoff = timezone.now() - DELETION_GRACE
        user_model = get_user_model()
        qs = user_model.objects.filter(
            is_active=False,
            student_profile__deleted_at__lt=cutoff,
        ).select_related("student_profile")

        count = 0
        for user in qs.iterator():
            user.username = f"deleted_{user.pk}"
            user.email = ""
            user.first_name = ""
            user.last_name = ""
            user.set_unusable_password()
            user.save()

            profile = user.student_profile
            profile.first_name = ""
            profile.last_name = ""
            profile.phone = ""
            profile.bio = ""
            profile.date_of_birth = None
            if profile.avatar:
                profile.avatar.delete(save=False)
            profile.avatar = None
            profile.deleted_at = None  # marker consumed
            profile.save()
            count += 1

        self.stdout.write(
            self.style.SUCCESS(f"Anonymized {count} expired account(s).")
        )
