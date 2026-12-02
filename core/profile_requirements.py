"""Profile-completeness policy for staff-facing role applications.

Contributors and Content Managers get Django-admin access, so the same
identity bar applies to both: a real name, a university, and a
reachable phone number. Kept as a shared constant rather than a
per-role map — split it only if a future role genuinely diverges.

No imports from core.models at module level — the model layer imports
THIS module, so the dependency points one way.
"""

# Field names on core.StudentProfile that must be non-empty before a
# role application is accepted. `program` is intentionally absent — it
# is a non-null FK, always set when a profile exists.
REQUIRED_PROFILE_FIELDS = ("first_name", "last_name", "university", "phone")


def required_field_labels() -> list[str]:
    """Human-readable labels for every required field.

    Usable without a profile instance (e.g. the /me payload for a
    profile-less user). Local import — core.models imports this module.
    """
    from core.models import StudentProfile

    return [
        str(StudentProfile._meta.get_field(name).verbose_name).capitalize()
        for name in REQUIRED_PROFILE_FIELDS
    ]
