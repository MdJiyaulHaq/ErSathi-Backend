"""Shared helpers for the admin action-chip pattern.

Every review/moderation changelist renders state-aware action chips
(one-click links to Unfold detail actions). These helpers keep the
rendering, modal attrs, navigation, and boolean-toggle plumbing in one
place — per-admin `row_actions` methods just describe WHICH chips a row
gets, not how they're built.
"""

from urllib.parse import urlsplit

from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html, mark_safe

from core.permissions import is_admin, is_privileged

# Shared chip geometry — inline styles because arbitrary Tailwind
# values (min-w-[80px]) aren't in Unfold's compiled CSS.
CHIP_STYLE = "min-width:80px;font-size:11px"
CHIP_BASE = "inline-flex justify-center items-center px-2 py-1 rounded font-semibold"

CHIP_VARIANTS = {
    "primary": "bg-primary-600 text-white hover:bg-primary-700",
    "danger": "border border-red-500 text-red-600 hover:bg-red-50",
    "outline": "border border-primary-500 text-primary-600 hover:bg-primary-50",
    "neutral": "border border-base-300 text-base-600 hover:bg-base-100",
}


# Status-pill tones — mirror unfold/helpers/label.html so badges look
# identical whether they come from `display(label=)` or these helpers.
STATUS_TONES = {
    "info": "bg-blue-100 text-blue-700 dark:bg-blue-500/20 dark:text-blue-400",
    "danger": "bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-400",
    "warning": (
        "bg-orange-100 text-orange-700 " "dark:bg-orange-500/20 dark:text-orange-400"
    ),
    "success": (
        "bg-green-100 text-green-700 " "dark:bg-green-500/20 dark:text-green-400"
    ),
    "primary": (
        "bg-primary-100 text-primary-700 "
        "dark:bg-primary-500/20 dark:text-primary-400"
    ),
    "default": "bg-base-500/8 text-base-700 dark:bg-base-500/20 dark:text-base-200",
}


def status_badge(text, tone="default"):
    """Render a non-clickable status pill — same markup unfold uses for
    `display(label=...)` columns, for places that build HTML by hand
    (row_actions fallback text, inline readonly fields)."""
    return format_html(
        '<span class="inline-block font-semibold h-6 leading-6 px-2 '
        'rounded-default text-[11px] uppercase whitespace-nowrap {}">'
        "{}</span>",
        STATUS_TONES[tone],
        text,
    )


def action_chip(url, label, variant="neutral", attrs="", gap=True):
    """Render one action chip as a link.

    `attrs` carries the data-* hooks verbatim — e.g.
    'data-modal data-field="decision_note"' for reason dialogs.
    """
    gap_class = "mr-1" if gap else ""
    return format_html(
        '<a href="{}" {} class="{} {} {} " ' 'style="{}">{}</a>',
        url,
        mark_safe(attrs),
        CHIP_BASE,
        CHIP_VARIANTS[variant],
        gap_class,
        CHIP_STYLE,
        label,
    )


def modal_attrs(title, confirm, message, field=None):
    """Build the data-* attr string for the shared action modal.

    `field` set → dialog adds the required-reason textarea and POSTs;
    omitted → plain confirm that navigates.
    """
    attrs = (
        f'data-modal data-title="{title}" data-confirm="{confirm}"'
        f' data-message="{message}"'
    )
    if field:
        attrs += f' data-field="{field}"'
    return attrs


def back_to_referer(request, changelist_url_name, *args):
    """Return to wherever the action was triggered — the filtered
    changelist for row clicks, the form for detail clicks.

    The referer is only honored when it is same-host and under
    /admin/ — a substring match would let an external URL containing
    '/admin/' redirect the admin off-site.
    """
    referer = request.META.get("HTTP_REFERER", "")
    if referer:
        parts = urlsplit(referer)
        if parts.netloc == request.get_host() and parts.path.startswith("/admin/"):
            return redirect(referer)
    return redirect(reverse(changelist_url_name, args=args))


def require_privileged(admin_obj, request):
    """Gate a detail action to privileged staff (CM/Admin).

    Unfold dispatches object actions WITHOUT checking model
    permissions — a staff user with no rights on the model can hit
    the URL directly and mutate. Call this first in every handler;
    it messages the user and returns False when blocked.
    """
    if is_privileged(request.user):
        return True
    messages.error(
        request,
        "You don't have permission to perform this action.",
    )
    return False


def require_admin(admin_obj, request):
    """Same gate, Administrators only — for moderation surfaces whose
    changelist itself is off-limits to CMs (engagement data) and for
    role decisions. Gates must match the view permission boundary."""
    if is_admin(request.user):
        return True
    messages.error(
        request,
        "Only Administrators can perform this action.",
    )
    return False


def toggle_field(
    admin_obj,
    request,
    object_id,
    field,
    value,
    msg,
    changelist_url_name,
    admin_only=False,
):
    """Flip a boolean field, message the admin, and return.

    Shared hide/restore and activate/deactivate pattern — the calling
    admin supplies the field and target state. The model must have an
    ``updated_at`` field (standard project mixin).

    ``admin_only=True`` gates on is_admin — use for surfaces where CMs
    lack view permission anyway (engagement data). Defaults to
    privileged (CM/Admin) for content surfaces.
    """
    gate = require_admin if admin_only else require_privileged
    if not gate(admin_obj, request):
        return back_to_referer(request, changelist_url_name)
    obj = admin_obj.get_object(request, object_id)
    setattr(obj, field, value)
    obj.save(update_fields=[field, "updated_at"])
    messages.success(request, msg)
    return back_to_referer(request, changelist_url_name)
