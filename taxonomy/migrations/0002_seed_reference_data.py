"""Seed the reference taxonomy: Engineering field + IOE-style programs.

Programs are now data rows — the old 14-entry DisciplineChoices enum
becomes seedable (and extendable) without code changes.
"""

from django.db import migrations
from django.utils.text import slugify

PROGRAMS = [
    ("CIVIL", "Civil Engineering"),
    ("COMP", "Computer Engineering"),
    ("BSE", "Software Engineering"),
    ("EEE", "Electrical and Electronics Engineering"),
    ("CHE", "Chemical Engineering"),
    ("ELEC", "Electrical Engineering"),
    ("ECE", "Electronics and Communication Engineering"),
    ("CIVR", "Civil and Rural Engineering"),
    ("ARCH", "Architecture Engineering"),
    ("AUTO", "Automobile Engineering"),
    ("ELEN", "Electronics Engineering"),
    ("MECH", "Mechanical Engineering"),
    ("AERO", "Aerospace Engineering"),
    ("AGRI", "Agricultural Engineering"),
]


def seed(apps, schema_editor):
    Field = apps.get_model("taxonomy", "Field")
    Program = apps.get_model("taxonomy", "Program")

    field, _ = Field.objects.get_or_create(
        name="Engineering",
        defaults={"slug": slugify("Engineering")},
    )
    for code, name in PROGRAMS:
        Program.objects.get_or_create(
            code=code,
            defaults={
                "field": field,
                "name": name,
                "slug": slugify(name),
            },
        )


def unseed(apps, schema_editor):
    # Reference data stays — it is the baseline catalog, not user data.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("taxonomy", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
