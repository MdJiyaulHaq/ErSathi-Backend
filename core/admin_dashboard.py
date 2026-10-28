"""Unfold dashboard callback — a role-segregated metrics board plus a
monitoring log of admin activity.

Injected into the admin index template context by
``UNFOLD["DASHBOARD_CALLBACK"]``; rendered by ``templates/admin/index.html``.

Sections:
- Staff (Content Managers/Administrators) get the operational picture —
  review queue, content bank, people, and 7-day activity — site-wide.
- Everyone gets "Your work": personal counts over their own questions.
- Contributors additionally get "My feedback": rejection and flag
  stats only they need — hidden from staff.
The monitoring log follows the same split: global for staff, own rows
for contributors.
"""

from datetime import timedelta

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.urls import reverse_lazy
from django.utils import timezone

from core.models import RoleApplication
from core.permissions import is_privileged

# How many activity rows to surface on the home page.
LOG_LIMIT = 10


def _url(name, params=""):
    return str(reverse_lazy(name)) + params


def _metric(label, value, icon, link="", accent=False):
    return {
        "label": label,
        "value": value,
        "icon": icon,
        "link": link,
        "accent": accent,
    }


def _my_work_section(user):
    """Personal pipeline — every role sees only their own numbers."""
    from questions.models import Question

    counts = Question.objects.filter(created_by=user).aggregate(
        draft=Count("pk", filter=Q(status="draft")),
        in_review=Count("pk", filter=Q(status="in_review")),
        published=Count("pk", filter=Q(status="published")),
    )
    qlink = _url("admin:questions_question_changelist")
    return {
        "title": "Your work",
        "icon": "person",
        "metrics": [
            _metric(
                "My drafts",
                counts["draft"],
                "edit_note",
                qlink + "?status__exact=draft",
            ),
            _metric(
                "My questions in review",
                counts["in_review"],
                "fact_check",
                qlink + "?status__exact=in_review",
                accent=counts["in_review"] > 0,
            ),
            _metric(
                "My published",
                counts["published"],
                "quiz",
                qlink + "?status__exact=published",
            ),
        ],
    }


def _contributor_section(user):
    """Contributor-only feedback stats — hidden from staff entirely."""
    from engagement.models import FlaggedItem
    from questions.models import QuestionReview

    week = timezone.now() - timedelta(days=7)
    return {
        "title": "My feedback",
        "icon": "reviews",
        "metrics": [
            _metric(
                "Rejections received",
                QuestionReview.objects.filter(
                    question__created_by=user, decision="rejected"
                ).count(),
                "block",
                # No link — contributors lack view_questionreview (403);
                # their reviews live on each question's review inline.
            ),
            _metric(
                "Decisions this week",
                QuestionReview.objects.filter(
                    question__created_by=user, created_at__gte=week
                ).count(),
                "history",
            ),
            _metric(
                "Flags I raised",
                FlaggedItem.objects.filter(user=user).count(),
                "flag",
            ),
        ],
    }


def _staff_sections(user):
    from assessments.models import Exam, ExamAttempt
    from engagement.models import FlaggedItem
    from progress.models import PracticeSession
    from questions.models import Question, QuestionReview, QuestionStem
    from study_materials.models import StudyMaterial

    user_model = get_user_model()
    week = timezone.now() - timedelta(days=7)

    def link(perm, name, params=""):
        """Card links only where the user actually has view permission —
        e.g. Content Managers can't open the user or flag changelists."""
        return _url(name, params) if user.has_perm(perm) else ""

    qlink = link("questions.view_question", "admin:questions_question_changelist")

    counts = Question.objects.aggregate(
        in_review=Count("pk", filter=Q(status="in_review")),
        draft=Count("pk", filter=Q(status="draft")),
        published=Count("pk", filter=Q(status="published")),
    )
    # Only escalated flags are actionable — mirrors the flag API's
    # triage gate (>= ESCALATION_THRESHOLD distinct-user reports).
    open_flags = FlaggedItem.objects.filter(
        FlaggedItem.escalated_open_q(), status=FlaggedItem.Status.OPEN
    ).count()
    pending_apps = RoleApplication.objects.filter(
        status=RoleApplication.Status.PENDING
    ).count()

    return [
        {
            "title": "Review queue",
            "icon": "fact_check",
            "metrics": [
                _metric(
                    "Questions in review",
                    counts["in_review"],
                    "fact_check",
                    qlink + "?status__exact=in_review" if qlink else "",
                    accent=counts["in_review"] > 0,
                ),
                _metric(
                    "Open flags",
                    open_flags,
                    "flag",
                    link(
                        "engagement.view_flaggeditem",
                        "admin:engagement_flaggeditem_changelist",
                        "?status__exact=open",
                    ),
                    accent=open_flags > 0,
                ),
                _metric(
                    "Draft questions",
                    counts["draft"],
                    "edit_note",
                    qlink + "?status__exact=draft" if qlink else "",
                ),
                _metric(
                    "Rejected (7d)",
                    QuestionReview.objects.filter(
                        decision="rejected", created_at__gte=week
                    ).count(),
                    "block",
                    link(
                        "questions.view_questionreview",
                        "admin:questions_questionreview_changelist",
                        "?decision__exact=rejected",
                    ),
                ),
                _metric(
                    "Role applications",
                    pending_apps,
                    "how_to_reg",
                    link(
                        "core.view_roleapplication",
                        "admin:core_roleapplication_changelist",
                        "?status__exact=pending",
                    ),
                    accent=pending_apps > 0,
                ),
            ],
        },
        {
            "title": "Content bank",
            "icon": "inventory_2",
            "metrics": [
                _metric(
                    "Published questions",
                    counts["published"],
                    "quiz",
                    qlink + "?status__exact=published" if qlink else "",
                ),
                _metric(
                    "Question stems",
                    QuestionStem.objects.count(),
                    "article",
                    link(
                        "questions.view_questionstem",
                        "admin:questions_questionstem_changelist",
                    ),
                ),
                _metric(
                    "Study materials",
                    StudyMaterial.objects.count(),
                    "library_books",
                    link(
                        "study_materials.view_studymaterial",
                        "admin:study_materials_studymaterial_changelist",
                    ),
                ),
                _metric(
                    "Exams",
                    Exam.objects.count(),
                    "assignment",
                    link("assessments.view_exam", "admin:assessments_exam_changelist"),
                ),
            ],
        },
        {
            "title": "People",
            "icon": "groups",
            "metrics": [
                _metric(
                    "Students",
                    user_model.objects.filter(is_staff=False).count(),
                    "school",
                    link("core.view_user", "admin:core_user_changelist"),
                ),
                _metric(
                    "New signups (7d)",
                    user_model.objects.filter(date_joined__gte=week).count(),
                    "person_add",
                    link("core.view_user", "admin:core_user_changelist"),
                ),
                _metric(
                    "Active contributors (7d)",
                    Question.objects.filter(created_at__gte=week)
                    .values("created_by")
                    .distinct()
                    .count(),
                    "edit_note",
                    qlink,
                ),
                _metric(
                    "Staff accounts",
                    user_model.objects.filter(is_staff=True).count(),
                    "badge",
                    link("core.view_user", "admin:core_user_changelist"),
                ),
            ],
        },
        {
            "title": "Activity (7d)",
            "icon": "monitoring",
            "metrics": [
                _metric(
                    "Exam attempts",
                    ExamAttempt.objects.filter(created_at__gte=week).count(),
                    "assignment_turned_in",
                    link(
                        "assessments.view_examattempt",
                        "admin:assessments_examattempt_changelist",
                    ),
                ),
                _metric(
                    "Practice sessions",
                    PracticeSession.objects.filter(started_at__gte=week).count(),
                    "exercise",
                ),
                _metric(
                    "Reviews completed",
                    QuestionReview.objects.filter(created_at__gte=week).count(),
                    "rate_review",
                    link(
                        "questions.view_questionreview",
                        "admin:questions_questionreview_changelist",
                    ),
                ),
            ],
        },
    ]


def dashboard_callback(request, context):
    user = request.user
    privileged = is_privileged(user)

    sections = _staff_sections(user) if privileged else []

    # Personal panel — everyone sees their own numbers only.
    sections.append(_my_work_section(user))

    # Contributor-only extras — staff never see this section.
    if not privileged and user.groups.filter(name="Contributor").exists():
        sections.append(_contributor_section(user))

    log_entries = LogEntry.objects.select_related("user", "content_type")
    if not privileged:
        log_entries = log_entries.filter(user=user)

    context["dashboard_sections"] = sections
    context["recent_log_entries"] = log_entries.order_by("-action_time")[:LOG_LIMIT]
    context["dashboard_privileged"] = privileged
    return context
