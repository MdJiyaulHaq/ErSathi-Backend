"""Seed realistic dev data across all apps (idempotent).

Data lives in ``core/management/seed_data.py``; per-domain logic in
``core/management/seeders.py``. This command only orchestrates —
``--fresh`` wipes seeded tables, then each domain seeder runs in
FK-safe order.
"""

import random

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.management import seeders
from core.management.seed_data import SEED, STUDENT_PASSWORD
from taxonomy.models import Program


class Command(BaseCommand):
    help = "Seed realistic dev data across all apps (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fresh",
            action="store_true",
            help="Delete all seeded rows first (dev only).",
        )

    def handle(self, *args, **opts):
        random.seed(SEED)
        if opts["fresh"]:
            self.stdout.write("Wiping seedable tables…")
            seeders.wipe()

        rng = random.Random(SEED)
        today = timezone.localdate()
        now = timezone.now()

        seeders.seed_programs()
        programs = list(Program.objects.filter(is_active=True))
        if not programs:
            self.stderr.write("No programs — run migrations first.")
            return

        users, md, contrib = seeders.seed_users(rng, programs)
        self.stdout.write(f"users: {len(users)}")

        chapters, topic_map = seeders.seed_taxonomy(rng)
        questions = seeders.seed_questions(topic_map, md, contrib)
        self.stdout.write(f"questions: {len(questions)}")

        seeders.seed_progress(
            rng, users, questions, chapters, list(topic_map.values()), now
        )
        seeders.seed_gamification(rng, users, md, today)
        seeders.seed_engagement(rng, users, questions)
        seeders.seed_notifications(users)
        seeders.seed_exams(questions, now, md)
        seeders.seed_materials(chapters, md)

        counts = {m.__name__: m.objects.count() for m in seeders.COUNTED_MODELS}
        self.stdout.write(self.style.SUCCESS("Seed complete:"))
        for name, n in counts.items():
            self.stdout.write(f"  {name}: {n}")
        self.stdout.write(f"student password: {STUDENT_PASSWORD}")
