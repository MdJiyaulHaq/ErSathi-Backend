"""Seed the official IOE BE/B.Arch entrance syllabus for 2083."""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.html import format_html, format_html_join
from django.utils.text import slugify

from core.management.ioe_entrance_2083 import (
    PROGRAMS,
    PROGRAMS_SOURCE,
    SUBJECTS,
    SYLLABUS_SOURCE,
)
from taxonomy.models import Chapter, Field, Program, Subject, Topic


class Command(BaseCommand):
    help = "Seed the official IOE BE/B.Arch entrance syllabus for 2083."

    @transaction.atomic
    def handle(self, *args, **options):
        engineering, _ = Field.objects.get_or_create(
            name="Engineering",
            defaults={
                "slug": slugify("Engineering"),
                "description": "IOE BE/B.Arch entrance preparation.",
            },
        )

        program_codes = []
        for code, name in PROGRAMS:
            Program.objects.update_or_create(
                code=code,
                defaults={
                    "field": engineering,
                    "name": name,
                    "slug": slugify(name),
                    "description": (
                        f"Listed in IOE admission 2083. Source: {PROGRAMS_SOURCE}"
                    ),
                    "is_active": True,
                },
            )
            program_codes.append(code)

        Program.objects.filter(field=engineering).exclude(
            code__in=program_codes
        ).update(is_active=False)
        programs = Program.objects.filter(field=engineering, code__in=program_codes)

        chapter_count = 0
        topic_count = 0
        for subject_data in SUBJECTS:
            source_description = (
                f"Official IOE BE/B.Arch Entrance Examination 2083 syllabus. "
                f"Full marks: {subject_data['marks']}. Source: {SYLLABUS_SOURCE}"
            )
            subject, _ = Subject.objects.update_or_create(
                code=subject_data["code"],
                defaults={
                    "name": subject_data["name"],
                    "is_core": True,
                    "weight": subject_data["marks"],
                    "description": source_description,
                },
            )
            subject.programs.set(programs)

            for number, (title, topic_names) in enumerate(
                subject_data["chapters"], start=1
            ):
                content = format_html(
                    "<p>Official IOE BE/B.Arch Entrance Examination "
                    "2083 syllabus.</p>"
                    "<ul>{}</ul>"
                    '<p>Source: <a href="{}">IOE admission booklet</a></p>',
                    format_html_join(
                        "",
                        "<li>{}</li>",
                        ((topic_name,) for topic_name in topic_names),
                    ),
                    SYLLABUS_SOURCE,
                )
                chapter, _ = Chapter.objects.update_or_create(
                    subject=subject,
                    chapter_number=number,
                    defaults={
                        "title": title,
                        "slug": slugify(title),
                        "content": content,
                        "learning_objectives": "",
                        "estimated_duration_hours": 0,
                        "weight": 1,
                    },
                )
                for order, topic_name in enumerate(topic_names, start=1):
                    topic_slug = slugify(topic_name)
                    if len(topic_slug) > 50:
                        suffix = f"-{order}"
                        topic_slug = (
                            f"{topic_slug[:50 - len(suffix)].rstrip('-')}{suffix}"
                        )
                    Topic.objects.update_or_create(
                        chapter=chapter,
                        name=topic_name,
                        defaults={"order": order, "slug": topic_slug},
                    )
                    topic_count += 1
                chapter_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(program_codes)} active IOE programs, "
                f"{len(SUBJECTS)} subjects, {chapter_count} chapters, "
                f"and {topic_count} syllabus topics. No questions were imported."
            )
        )
