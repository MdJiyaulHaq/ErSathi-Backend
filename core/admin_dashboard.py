"""Unfold dashboard callback — the admin home shows only what each role
needs: actionable metrics plus a monitoring log of admin activity.

Injected into the admin index template context by
``UNFOLD["DASHBOARD_CALLBACK"]``; rendered by ``templates/admin/index.html``.

Scoping: Content Managers/Administrators see site-wide counts and the
global audit trail; Contributors see counts over *their own* questions
and their own log entries only.
"""

from django.contrib.admin.models import LogEntry
from django.db.models import Count, Q
from django.urls import reverse_lazy

from core.permissions import is_privileged

# How many activity rows to surface on the home page.
LOG_LIMIT = 10


def dashboard_callback(request, context):
    from engagement.models import FlaggedItem
    from questions.models import Question

    privileged = is_privileged(request.user)
    question_link = str(reverse_lazy("admin:questions_question_changelist"))

    if privileged:
        counts = Question.objects.aggregate(
            in_review=Count("pk", filter=Q(status="in_review")),
            draft=Count("pk", filter=Q(status="draft")),
            published=Count("pk", filter=Q(status="published")),
        )
        open_flags = FlaggedItem.objects.filter(
            status=FlaggedItem.Status.OPEN
        ).count()
        metrics = [
            {
                "label": "Questions in review",
                "value": counts["in_review"],
                "icon": "fact_check",
                "link": question_link + "?status__exact=in_review",
                "accent": counts["in_review"] > 0,
            },
            {
                "label": "Open flags",
                "value": open_flags,
                "icon": "flag",
                "link": str(
                    reverse_lazy("admin:engagement_flaggeditem_changelist")
                )
                + "?status__exact=open",
                "accent": open_flags > 0,
            },
            {
                "label": "Draft questions",
                "value": counts["draft"],
                "icon": "edit_note",
                "link": question_link + "?status__exact=draft",
            },
            {
                "label": "Published questions",
                "value": counts["published"],
                "icon": "quiz",
                "link": question_link + "?status__exact=published",
            },
        ]
        log_entries = (
            LogEntry.objects.select_related("user", "content_type")
            .order_by("-action_time")[:LOG_LIMIT]
        )
    else:
        # Contributors: their own pipeline, their own activity.
        counts = Question.objects.filter(created_by=request.user).aggregate(
            in_review=Count("pk", filter=Q(status="in_review")),
            draft=Count("pk", filter=Q(status="draft")),
            published=Count("pk", filter=Q(status="published")),
        )
        metrics = [
            {
                "label": "My drafts",
                "value": counts["draft"],
                "icon": "edit_note",
                "link": question_link + "?status__exact=draft",
            },
            {
                "label": "My questions in review",
                "value": counts["in_review"],
                "icon": "fact_check",
                "link": question_link + "?status__exact=in_review",
                "accent": counts["in_review"] > 0,
            },
            {
                "label": "My published questions",
                "value": counts["published"],
                "icon": "quiz",
                "link": question_link + "?status__exact=published",
            },
        ]
        log_entries = (
            LogEntry.objects.filter(user=request.user)
            .select_related("user", "content_type")
            .order_by("-action_time")[:LOG_LIMIT]
        )

    context["dashboard_metrics"] = metrics
    context["recent_log_entries"] = log_entries
    context["dashboard_privileged"] = privileged
    return context
