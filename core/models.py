from django.conf import settings
from django.contrib.auth.models import AbstractUser, Group
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import IntegrityError, models, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.mixins import UuidPrimaryKeyModel
from core.profile_requirements import REQUIRED_PROFILE_FIELDS
from taxonomy.models import Program

# core models


class User(UuidPrimaryKeyModel, AbstractUser):
    username = models.CharField(
        _("username"),
        max_length=150,
        unique=True,
        help_text=_(
            "Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only."
        ),
        validators=[AbstractUser.username_validator],
        error_messages={
            "unique": _("A user with that username already exists."),
        },
    )
    email = models.EmailField(_("email address"), unique=True)
    date_joined = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)
    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["-date_joined"]

    @property
    def avatar_url(self) -> str:
        """Photo URL for admin/toolbar avatars (django-unfold reads
        `user.avatar_url`). Lives on the student profile, not User."""
        profile = getattr(self, "student_profile", None)
        if profile and profile.avatar:
            return profile.avatar.url
        return ""

    def __str__(self):
        return f"{self.get_full_name()} ({self.email})"


class StudentProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_profile",
    )
    first_name = models.CharField(max_length=55, default="")
    last_name = models.CharField(max_length=55, default="")
    university = models.CharField(max_length=255, default="")
    program = models.ForeignKey(
        Program,
        on_delete=models.PROTECT,
        related_name="students",
    )

    show_feedback_immediately = models.BooleanField(
        _("instant feedback"),
        default=True,
        help_text=_(
            "Practice: show correct/incorrect after each question "
            "(on) or reveal the scorecard only at session end (off)."
        ),
    )
    practice_question_count = models.PositiveSmallIntegerField(
        _("questions per session"),
        default=10,
        help_text=_("Default number of questions per practice session."),
    )
    phone = models.CharField(
        _("phone"),
        max_length=20,
        validators=[
            RegexValidator(
                regex=r"^\+[1-9]\d{7,14}$",
                message=(
                    "Enter the phone number in international format "
                    "(+XXXXXXXXXXXXXXX)."
                ),
            ),
        ],
        blank=True,
        help_text=_(
            "Phone number in E.164 format, e.g. +9779841000001. "
            "The API normalizes common input formats before storing."
        ),
    )
    date_of_birth = models.DateField(
        _("date of birth"),
        blank=True,
        null=True,
        help_text=_("Format: YYYY-MM-DD"),
    )
    bio = models.TextField(blank=True)
    deleted_at = models.DateTimeField(
        _("deleted at"),
        blank=True,
        null=True,
        help_text=_(
            "Soft-delete marker — set when the account is scheduled for "
            "deletion. Signing back in within the grace period restores it."
        ),
    )
    avatar = models.ImageField(_("avatar"), upload_to="avatars/", blank=True, null=True)
    registration_date = models.DateTimeField(auto_now_add=True)
    last_active = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("student profile")
        verbose_name_plural = _("student profiles")

    def missing_required_fields(self) -> list[str]:
        """Field names (from ``REQUIRED_PROFILE_FIELDS``) still empty —
        the authoritative completeness check behind role applications."""
        return [
            name
            for name in REQUIRED_PROFILE_FIELDS
            if not str(getattr(self, name) or "").strip()
        ]

    def missing_required_labels(self) -> list[str]:
        """Human labels for the missing fields — the API echoes these so
        the UI can say 'missing: University, Phone' without a field map."""
        return [
            str(self._meta.get_field(name).verbose_name).capitalize()
            for name in self.missing_required_fields()
        ]

    @property
    def is_complete(self) -> bool:
        return not self.missing_required_fields()


class Notification(UuidPrimaryKeyModel):
    """Per-user notification inbox — NOT an audit log.

    User-facing events (badge earned, review decided, streak milestone,
    staff announcement) with read state. Audit/ledger responsibilities
    live elsewhere: QuestionReview (append-only review decisions),
    Point (immutable points ledger), AttemptQuestion (frozen snapshots).
    """

    class NotificationType(models.TextChoices):
        EXAM = "EXAM", "Exam"
        MATERIAL = "STUDY_MATERIAL", "Study Material"
        BADGE = "BADGE", "Badge"
        STREAK = "STREAK", "Streak"
        REVIEW = "REVIEW", "Question Review"
        SYSTEM = "SYSTEM", "System"
        ANNOUNCEMENT = "ANNOUNCEMENT", "Announcement"

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="notifications"
    )
    type = models.CharField(
        max_length=20, choices=NotificationType.choices, default=NotificationType.SYSTEM
    )
    message = models.TextField()
    link = models.URLField(blank=True, null=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # Hot path: WHERE user=? AND is_read=? ORDER BY -created_at
            # (inbox list + unread count).
            models.Index(
                fields=["user", "is_read", "-created_at"],
                name="notification_inbox_idx",
            ),
        ]

    def __str__(self):
        snippet = self.message[:30] + ("..." if len(self.message) > 30 else "")
        return f"{self.user.email} | {snippet}"


class RoleApplication(UuidPrimaryKeyModel):
    """Role request path: student→contributor, contributor→content manager.

    Contributor applications grant the group instantly (unverified tier —
    tighter daily contribution cap); staff approval verifies them to the
    higher cap. Content-manager applications grant nothing until approved.
    Rejection of a contributor application revokes the instant grant.

    All creation goes through ``RoleApplication.apply()``; all decisions go
    through ``decide()`` — those two methods are the single source of truth
    for the side effects (group grant, is_staff, notification).
    """

    class TargetRole(models.TextChoices):
        CONTRIBUTOR = "contributor", _("Contributor")
        CONTENT_MANAGER = "content_manager", _("Content Manager")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="role_applications",
    )
    target_role = models.CharField(max_length=20, choices=TargetRole.choices)
    motivation = models.TextField(blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="role_decisions",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(
        blank=True,
        help_text=_("Staff-visible reason — required on rejection."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # Exactly one pending application per (user, target role) at
            # the DB level — check_eligible's check-then-create race
            # can no longer slip a duplicate through.
            models.UniqueConstraint(
                fields=["user", "target_role"],
                condition=Q(status="pending"),
                name="uniq_pending_role_application",
            ),
        ]
        indexes = [
            # Pending queue + one-pending-per-(user,target) lookups.
            models.Index(
                fields=["user", "target_role", "status"],
                name="role_app_user_target_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.user} → {self.get_target_role_display()} "
            f"({self.get_status_display()})"
        )

    # ------------------------------------------------------------------
    # Creation
    # ------------------------------------------------------------------
    @classmethod
    def check_eligible(cls, user, target_role):
        """Raise ValidationError unless ``user`` may apply for the role.

        Pure validation — the admin add-form calls this in clean() so
        ineligible combos surface as form errors, while apply() enforces
        the same rule at creation.
        """
        from core.contribution_limits import is_verified_contributor
        from core.permissions import (
            CONTENT_MANAGER_GROUP,
            CONTRIBUTOR_GROUP,
            is_privileged,
            user_in_groups,
        )

        if is_privileged(user):
            raise ValidationError(
                {"target_role": "Staff don't need to apply for roles."}
            )
        profile = getattr(user, "student_profile", None)
        if profile is None:
            # Same rule as the API onboarding gate — a profile-less
            # account must finish onboarding before applying for roles.
            raise ValidationError("Complete your profile before applying for a role.")
        missing_labels = profile.missing_required_labels()
        if missing_labels:
            raise ValidationError(
                {
                    "profile": (
                        "Complete your profile before applying for a "
                        f"role — missing: {', '.join(missing_labels)}."
                    )
                }
            )
        if target_role == cls.TargetRole.CONTRIBUTOR:
            if user_in_groups(user, CONTRIBUTOR_GROUP):
                raise ValidationError({"target_role": "You are already a contributor."})
        elif target_role == cls.TargetRole.CONTENT_MANAGER:
            if user_in_groups(user, CONTENT_MANAGER_GROUP):
                raise ValidationError(
                    {"target_role": "You are already a content manager."}
                )
            # Verified = Contributor member + approved application.
            # Group removal demotes the user even with the approved
            # app on record — raw record lookups miss that.
            if not is_verified_contributor(user):
                raise ValidationError(
                    {
                        "target_role": (
                            "Only verified contributors may request the "
                            "Content Manager role."
                        )
                    }
                )
        else:
            raise ValidationError({"target_role": "Unknown target role."})

        if cls.objects.filter(
            user=user,
            target_role=target_role,
            status=cls.Status.PENDING,
        ).exists():
            raise ValidationError(
                {
                    "target_role": (
                        "You already have a pending application for " "this role."
                    )
                }
            )

    @classmethod
    def apply(cls, user, target_role, motivation=""):
        """Create an application and apply instant side effects.

        Single creation entry point — the API serializer and the admin
        save_model both call this so the rules live in exactly one place.
        """
        cls.check_eligible(user, target_role)
        try:
            with transaction.atomic():
                app = cls.objects.create(
                    user=user,
                    target_role=target_role,
                    motivation=motivation or "",
                )

                # Instant limited grant for contributor applications —
                # staff approval later verifies them (see decide()). CM
                # apps grant nothing until approved.
                if target_role == cls.TargetRole.CONTRIBUTOR:
                    app._grant_contributor()
        except IntegrityError:
            # The pending-unique constraint caught a race that
            # check_eligible missed — surface the same friendly error.
            raise ValidationError(
                {
                    "target_role": (
                        "You already have a pending application for " "this role."
                    )
                }
            )
        return app

    # ------------------------------------------------------------------
    # Decision
    # ------------------------------------------------------------------
    def decide(self, decided_by, approve, note=""):
        """Transition pending → approved/rejected with side effects.

        Approve: contributor → verified tier (group already held); content
        manager → group + is_staff grant.
        Reject: contributor → instant grant revoked; note is required so
        the applicant knows why.
        """
        if not approve and not note.strip():
            raise ValidationError("A decision reason is required when rejecting.")

        # Lock the row — two admins deciding simultaneously must not
        # overwrite each other (second caller sees the fresh status).
        with transaction.atomic():
            locked = type(self).objects.select_for_update().get(pk=self.pk)
            if locked.status != self.Status.PENDING:
                raise ValidationError("This application has already been decided.")
            self._decide_locked(decided_by, approve, note)

    def _decide_locked(self, decided_by, approve, note):
        """The decision body — call only under decide()'s row lock."""
        if approve:
            self.status = self.Status.APPROVED
            if self.target_role == self.TargetRole.CONTRIBUTOR:
                # Verification — group was granted at apply time; re-issue
                # idempotently so a manually-revoked grant heals.
                self._grant_contributor()
            else:
                self._grant_content_manager()
        else:
            self.status = self.Status.REJECTED
            if self.target_role == self.TargetRole.CONTRIBUTOR:
                self._revoke_contributor()

        self.decided_by = decided_by
        self.decided_at = timezone.now()
        self.decision_note = note
        self.save(
            update_fields=[
                "status",
                "decided_by",
                "decided_at",
                "decision_note",
                "updated_at",
            ]
        )
        self._notify_decision()
        return self

    # ------------------------------------------------------------------
    # Side effects
    # ------------------------------------------------------------------
    def _grant_contributor(self):
        from core.permissions import CONTRIBUTOR_GROUP

        group, _ = Group.objects.get_or_create(name=CONTRIBUTOR_GROUP)
        self.user.groups.add(group)
        if not self.user.is_staff:
            # Contributors need is_staff to enter /admin/ — they still
            # carry minimal perms via the group.
            self.user.is_staff = True
            self.user.save(update_fields=["is_staff"])

    def _grant_content_manager(self):
        from core.permissions import CONTENT_MANAGER_GROUP

        group, _ = Group.objects.get_or_create(name=CONTENT_MANAGER_GROUP)
        self.user.groups.add(group)
        if not self.user.is_staff:
            self.user.is_staff = True
            self.user.save(update_fields=["is_staff"])

    def _revoke_contributor(self):
        from core.permissions import CONTRIBUTOR_GROUP

        group = Group.objects.filter(name=CONTRIBUTOR_GROUP).first()
        if group:
            self.user.groups.remove(group)
        # Drop is_staff only when the revoked role was the user's sole
        # reason for admin access (no other groups, not privileged).
        if self.user.is_staff and not self.user.groups.exists():
            self.user.is_staff = False
            self.user.save(update_fields=["is_staff"])

    def _notify_decision(self):
        role_label = self.get_target_role_display()
        if self.status == self.Status.APPROVED:
            message = f"Your {role_label} application was approved." + (
                " You are now a verified contributor."
                if self.target_role == self.TargetRole.CONTRIBUTOR
                else ""
            )
        else:
            message = (
                f"Your {role_label} application was declined. "
                f"Reason: {self.decision_note}"
            )
        Notification.objects.create(
            user=self.user,
            type=Notification.NotificationType.SYSTEM,
            message=message,
        )
