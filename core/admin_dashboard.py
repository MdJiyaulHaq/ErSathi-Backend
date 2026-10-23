"""Unfold dashboard callback — surfaces what staff should act on today.

Injected into the admin index template context by
``UNFOLD["DASHBOARD_CALLBACK"]``; rendered by ``templates/admin/index.html``.
"""

from django.db.models import Count, Q
from django.urls import reverse_lazy


def dashboard_callback(request, context):
    from engagement.models import FlaggedItem
    from questions.models import Question

    # Review queue
    question_counts = Question.objects.aggregate(
        in_review=Count("pk", filter=Q(status="in_review")),
        draft=Count("pk", filter=Q(status="draft")),
        published=Count("pk", filter=Q(status="published")),
    )
    # Flag triage — "open" means nobody has looked at it yet
    open_flags = FlaggedItem.objects.filter(status=FlaggedItem.Status.OPEN).count()

    context["dashboard_metrics"] = [
        {
            "label": "Questions in review",
            "value": question_counts["in_review"],
            "icon": "fact_check",
            "link": str(
                reverse_lazy("admin:questions_question_changelist")
            )
            + "?status__exact=in_review",
            "accent": question_counts["in_review"] > 0,
        },
        {
            "label": "Open flags",
            "value": open_flags,
            "icon": "flag",
            "link": str(reverse_lazy("admin:engagement_flaggeditem_changelist"))
            + "?status__exact=open",
            "accent": open_flags > 0,
        },
        {
            "label": "Draft questions",
            "value": question_counts["draft"],
            "icon": "edit_note",
            "link": str(reverse_lazy("admin:questions_question_changelist"))
            + "?status__exact=draft",
        },
        {
            "label": "Published questions",
            "value": question_counts["published"],
            "icon": "quiz",
            "link": str(reverse_lazy("admin:questions_question_changelist"))
            + "?status__exact=published",
        },
    ]
    return context
