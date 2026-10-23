"""Shared helpers for the admin action-chip pattern.

Every review/moderation changelist renders state-aware action chips
(one-click links to Unfold detail actions). These helpers keep the
rendering, modal attrs, navigation, and boolean-toggle plumbing in one
place — per-admin `row_actions` methods just describe WHICH chips a row
gets, not how they're built.
"""

from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html, mark_safe
from django.utils.http import url_has_allowed_host_and_scheme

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

    Redirects to the referer only when it's a same-host admin URL —
    a plain '/admin/' substring check would accept
    https://evil.com/admin/ as a valid redirect target.
    """
    referer = request.META.get("HTTP_REFERER", "")
    if "/admin/" in referer and url_has_allowed_host_and_scheme(
        referer, allowed_hosts={request.get_host()}
    ):
        return redirect(referer)
    return redirect(reverse(changelist_url_name, args=args))


def toggle_field(admin_obj, request, object_id, field, value, msg, changelist_url_name):
    """Flip a boolean field, message the admin, and return.

    Shared hide/restore and activate/deactivate pattern — the calling
    admin supplies the field and target state.
    """
    obj = admin_obj.get_object(request, object_id)
    setattr(obj, field, value)
    # updated_at only when the model actually has it — hardcoding it
    # crashes on models without the field (FieldError on save).
    fields = [field]
    if any(f.name == "updated_at" for f in obj._meta.fields):
        fields.append("updated_at")
    obj.save(update_fields=fields)
    messages.success(request, msg)
    return back_to_referer(request, changelist_url_name)
