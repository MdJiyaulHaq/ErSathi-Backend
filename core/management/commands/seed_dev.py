"""Populate the dev database with realistic mock data.

Covers every app: taxonomy subjects/chapters/topics, users + student
profiles, question bank, progress tracking, gamification, engagement and
assessments. Idempotent — safe to re-run; existing rows are reused via
get_or_create on deterministic keys, and volume tables are only filled
once.

Usage: python manage.py seed_dev [--fresh]
  --fresh  wipe seeded data first (destructive — dev only)
"""

import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand
from django.utils import timezone

from assessments.models import Exam, ExamSection, SectionItem
from core.models import Notification, StudentProfile
from engagement.models import (
    BookmarkedItem,
    Comment,
    FlaggedItem,
    LikedItem,
    Tag,
    TaggedItem,
    UserNote,
)
from gamification.models import Badge, Leaderboard, Point, Streak, UserBadge
from progress.models import (
    ChapterProgress,
    QuestionAttempt,
    ReviewCard,
    ReviewLog,
    SkillMastery,
    StudyGoal,
)
from questions.models import AnswerOption, Question, QuestionStem
from study_materials.models import StudyMaterial
from taxonomy.models import Chapter, Field, Program, Subject, Topic

User = get_user_model()
SEED = 42
STUDENT_PASSWORD = "student123"

STUDENTS = [
    ("aakash", "Aakash", "Shrestha"),
    ("anisha", "Anisha", "Karki"),
    ("bikash", "Bikash", "Tamang"),
    ("deepika", "Deepika", "Adhikari"),
    ("hari", "Hari", "Paudel"),
    ("kabita", "Kabita", "Gurung"),
    ("manish", "Manish", "Bhattarai"),
    ("nirmala", "Nirmala", "Rai"),
    ("prabin", "Prabin", "Magar"),
    ("sabina", "Sabina", "Thapa"),
    ("sagar", "Sagar", "KC"),
    ("sunita", "Sunita", "Dahal"),
    ("sushant", "Sushant", "Pandey"),
    ("tara", "Tara", "Lama"),
    ("ujjwal", "Ujjwal", "Basnet"),
    ("yojana", "Yojana", "Maharjan"),
    ("roshan", "Roshan", "Shah"),
]

SUBJECTS = [
    # (code, name, program codes, is_core)
    ("EM101", "Engineering Mathematics I", ["CIVIL", "COMP", "MECH", "EEE"], True),
    ("EP101", "Engineering Physics", ["CIVIL", "COMP", "MECH"], True),
    ("CS201", "Computer Programming", ["COMP", "BSE"], True),
    ("CS202", "Data Structures and Algorithms", ["COMP", "BSE"], True),
    ("EE201", "Digital Logic", ["COMP", "EEE", "ECE"], True),
    ("ME201", "Engineering Mechanics", ["MECH", "CIVIL"], True),
    ("CE201", "Structural Analysis", ["CIVIL"], True),
    ("CS301", "Database Management Systems", ["COMP", "BSE"], False),
]

# Marks weightage per subject code — mirrors a plausible syllabus split.
SUBJECT_WEIGHTS = {
    "EM101": 8,
    "EP101": 6,
    "CS201": 6,
    "CS202": 10,
    "EE201": 6,
    "ME201": 8,
    "CE201": 10,
    "CS301": 6,
}

# Chapter weightage cycles by position — realistic non-uniform marks.
CHAPTER_WEIGHTS = [4, 8, 6, 10]

CHAPTERS = {
    "EM101": [
        "Limits and Continuity",
        "Differentiation",
        "Integration",
        "Differential Equations",
    ],
    "EP101": [
        "Simple Harmonic Motion",
        "Wave Optics",
        "Electrostatics",
        "Electromagnetism",
    ],
    "CS201": [
        "Control Flow and Functions",
        "Pointers and Memory",
        "File Handling",
        "OOP Basics",
    ],
    "CS202": [
        "Arrays and Strings",
        "Linked Lists",
        "Trees and Graphs",
        "Sorting Algorithms",
    ],
    "EE201": [
        "Logic Gates",
        "Boolean Algebra",
        "Combinational Circuits",
        "Sequential Circuits",
    ],
    "ME201": ["Statics of Particles", "Rigid Body Equilibrium", "Friction", "Dynamics"],
    "CE201": [
        "Influence Lines",
        "Deflection of Beams",
        "Indeterminate Structures",
        "Truss Analysis",
    ],
    "CS301": ["Relational Model", "SQL Queries", "Normalization", "Transactions"],
}

TOPICS = {
    "Limits and Continuity": [
        "Epsilon-Delta Definition",
        "L'Hôpital's Rule",
        "Continuity Tests",
    ],
    "Differentiation": ["Chain Rule", "Implicit Differentiation", "Maxima and Minima"],
    "Integration": [
        "Substitution Method",
        "Integration by Parts",
        "Definite Integrals",
    ],
    "Differential Equations": [
        "First Order ODEs",
        "Separable Equations",
        "Linear ODEs",
    ],
    "Arrays and Strings": [
        "Two Pointer Technique",
        "Sliding Window",
        "String Matching",
    ],
    "Linked Lists": ["Traversal", "Reversal", "Cycle Detection"],
    "Trees and Graphs": ["BFS and DFS", "Binary Search Trees", "Shortest Path"],
    "Sorting Algorithms": ["Merge Sort", "Quick Sort", "Heap Sort"],
    "Logic Gates": [
        "Universal Gates",
        "Gate-Level Minimization",
        "Half and Full Adders",
    ],
    "Boolean Algebra": ["De Morgan's Laws", "Karnaugh Maps", "SOP and POS Forms"],
}

QUESTION_BANK = [
    # (topic, question text, [correct, wrong, wrong, wrong], difficulty, explanation)
    (
        "Epsilon-Delta Definition",
        "What does lim(x→a) f(x) = L mean in the epsilon-delta sense?",
        [
            "For every ε>0 there exists δ>0 such that |x−a|<δ implies |f(x)−L|<ε",
            "For every δ>0 there exists ε>0 such that |f(x)−L|<ε implies |x−a|<δ",
            "f(x) equals L for all x near a",
            "f(x) is continuous at every point",
        ],
        "medium",
        "Outputs can be made arbitrarily close to L by picking δ in terms of ε.",
    ),
    (
        "Epsilon-Delta Definition",
        "What is a valid first step when proving a limit via epsilon-delta?",
        [
            "Work backwards from |f(x)−L|<ε to find a bound on |x−a|",
            "Assume δ = ε and substitute",
            "Differentiate f(x)",
            "Set x equal to a",
        ],
        "easy",
        "Scratch work starts from the target inequality to find δ from ε.",
    ),
    (
        "L'Hôpital's Rule",
        "L'Hôpital's rule applies directly to which indeterminate forms?",
        [
            "0/0 and ∞/∞",
            "0×∞ and ∞−∞",
            "1^∞ and 0^0",
            "All of the above without manipulation",
        ],
        "medium",
        "Only 0/0 and ∞/∞ qualify directly; others need algebraic manipulation first.",
    ),
    (
        "Chain Rule",
        "What is the derivative of sin(3x²)?",
        ["6x·cos(3x²)", "cos(3x²)", "3x·cos(3x²)", "6x·cos(6x)"],
        "easy",
        "Chain rule: outer derivative cos(3x²) times inner derivative 6x.",
    ),
    (
        "Chain Rule",
        "If y = ln(u) and u = x² + 1, what is dy/dx?",
        ["2x / (x² + 1)", "1 / (x² + 1)", "2x·ln(x² + 1)", "ln(2x)"],
        "easy",
        "dy/dx = (1/u)·du/dx = 2x/(x²+1).",
    ),
    (
        "Integration by Parts",
        "∫ x·eˣ dx equals:",
        ["eˣ(x − 1) + C", "x·eˣ + C", "eˣ(x + 1) + C", "x²eˣ / 2 + C"],
        "medium",
        "With u=x, dv=eˣdx: ∫xeˣdx = xeˣ − ∫eˣdx = eˣ(x−1) + C.",
    ),
    (
        "Definite Integrals",
        "What is ∫₀¹ 3x² dx?",
        ["1", "3", "1/3", "0"],
        "easy",
        "∫3x²dx = x³, evaluated 0→1 gives 1.",
    ),
    (
        "Merge Sort",
        "What is the worst-case time complexity of merge sort?",
        ["O(n log n)", "O(n²)", "O(n)", "O(log n)"],
        "easy",
        "Merge sort divides in half log n times and merges in O(n) per level.",
    ),
    (
        "Merge Sort",
        "Which property does merge sort have that quicksort lacks by default?",
        ["Stable ordering", "In-place sorting", "O(1) space", "Adaptive behavior"],
        "medium",
        "Merge sort is stable; standard in-place quicksort is not.",
    ),
    (
        "Quick Sort",
        "Quicksort's worst case occurs when:",
        [
            "The pivot is always the smallest or largest element",
            "The array is already sorted randomly",
            "There are many duplicate keys",
            "The array has odd length",
        ],
        "medium",
        "Unbalanced partitions (e.g. sorted input, first-element pivot) → O(n²).",
    ),
    (
        "Two Pointer Technique",
        "Two pointers on a sorted array can find a pair summing to a target in:",
        ["O(n)", "O(n²)", "O(n log n)", "O(log n)"],
        "easy",
        "Start at both ends and move pointers inward — one pass suffices.",
    ),
    (
        "Cycle Detection",
        "Floyd's cycle detection in a linked list uses:",
        [
            "A slow and a fast pointer",
            "A hash set of visited nodes",
            "Recursion with a stack",
            "Reversing the list",
        ],
        "medium",
        "If fast ever meets slow, a cycle exists — O(1) extra space.",
    ),
    (
        "BFS and DFS",
        "BFS on an unweighted graph finds:",
        [
            "The shortest path by edge count",
            "The minimum spanning tree",
            "The longest path",
            "Topological order",
        ],
        "easy",
        "BFS expands level by level, so the first discovery is the shortest hop count.",
    ),
    (
        "Binary Search Trees",
        "An inorder traversal of a BST yields:",
        [
            "Keys in ascending order",
            "Keys in descending order",
            "Level-order output",
            "Postorder output",
        ],
        "easy",
        "Left–root–right on a BST visits nodes sorted ascending.",
    ),
    (
        "Universal Gates",
        "Which gate alone can implement any Boolean function?",
        ["NAND", "AND", "OR", "XOR"],
        "easy",
        "NAND (and NOR) are universal: NOT, AND and OR all reduce to them.",
    ),
    (
        "De Morgan's Laws",
        "¬(A AND B) is equivalent to:",
        ["¬A OR ¬B", "¬A AND ¬B", "A OR B", "¬(A OR B)"],
        "easy",
        "De Morgan: complement of a product is the sum of complements.",
    ),
    (
        "Karnaugh Maps",
        "A K-map groups cells in powers of:",
        ["2", "3", "4", "10"],
        "medium",
        "Groups must be rectangular and sized 1, 2, 4, 8… cells.",
    ),
    (
        "Statics of Particles",
        "For a particle in equilibrium, the vector sum of forces must be:",
        ["Zero", "Equal to its weight", "Nonzero", "Constant"],
        "easy",
        "ΣF = 0 is the equilibrium condition for a particle.",
    ),
    (
        "Friction",
        "The maximum static friction force equals:",
        [
            "μs × normal force",
            "μk × normal force",
            "Weight of the body",
            "Applied force",
        ],
        "medium",
        "Static friction caps at μsN; beyond it the body slides.",
    ),
    (
        "Relational Model",
        "A primary key must be:",
        ["Unique and not null", "Only unique", "Only not null", "An integer"],
        "easy",
        "Primary keys uniquely identify tuples and may not contain NULLs.",
    ),
]

BADGES = [
    ("Contributor", "Had a question published in the bank"),
    ("First Steps", "Answered your first question"),
    ("Week Warrior", "7-day practice streak"),
    ("Sharp Shooter", "90% accuracy over 50 questions"),
    ("Marathoner", "30-day streak"),
    ("Bookworm", "Completed 5 chapters"),
    ("Exam Ready", "Finished a full mock exam"),
]

NOTIFICATIONS = [
    ("STREAK", "Your 3-day streak is going strong — keep it up!", None),
    ("BADGE", "You earned a new badge: Sharp Shooter", "/profile"),
    ("ANNOUNCEMENT", "New chapter added: Differential Equations in EM101", None),
    ("SYSTEM", "Your weekly summary is ready — 42 questions this week", None),
    ("REVIEW", "5 cards are due for spaced-repetition review", "/practice"),
    ("EXAM", "Entrance mock exam opens this Sunday at 10 AM", None),
    ("MATERIAL", "New study material uploaded for Structural Analysis", None),
    ("SYSTEM", "Don't forget to set your daily question goal", "/goals"),
]

NOTE_BODIES = [
    "Remember: distribute the minus sign before expanding brackets.",
    "Revise L'Hôpital cases — only 0/0 and ∞/∞ apply directly.",
    "Draw the free-body diagram first; it halves the confusion.",
    "Merge sort = stable; quicksort = faster in practice.",
    "NAND universality question shows up every year.",
    "Check units twice — marks lost on unit slips.",
]

COMMENT_BODIES = [
    "This explanation finally made it click for me.",
    "Can anyone share a shortcut for this type?",
    "The trick is in the sign convention — careful.",
    "Solved it by elimination. Option 3 is impossible dimensionally.",
    "This appeared in last year's entrance paper too.",
    "I keep making the same mistake here — any tips?",
    "Great question, the distractors are really well designed.",
    "Note: μ applies to the *normal* force, not weight on inclines.",
]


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
            for m in (
                ReviewLog,
                ReviewCard,
                QuestionAttempt,
                ChapterProgress,
                SkillMastery,
                StudyGoal,
                Point,
                UserBadge,
                Leaderboard,
                Streak,
                TaggedItem,
                LikedItem,
                UserNote,
                FlaggedItem,
                BookmarkedItem,
                Comment,
                Notification,
                ExamSection,
                Exam,
                StudyMaterial,
                AnswerOption,
                Question,
                QuestionStem,
                Topic,
                Chapter,
                StudentProfile,
            ):
                m.objects.all().delete()
            User.objects.filter(username__in=[s[0] for s in STUDENTS]).delete()

        rng = random.Random(SEED)
        today = timezone.localdate()
        now = timezone.now()

        # --- fields + programs (Medical side; Engineering ships via migration)
        medical, _ = Field.objects.get_or_create(name="Medical")
        for code, name in [
            ("MBBS", "Bachelor of Medicine, Bachelor of Surgery"),
            ("BDS", "Bachelor of Dental Surgery"),
            ("BNS", "BSc Nursing"),
            ("BPHARM", "Bachelor of Pharmacy"),
            ("BPH", "Bachelor of Public Health"),
        ]:
            Program.objects.get_or_create(
                code=code, defaults={"name": name, "field": medical}
            )

        # --- users + profiles ------------------------------------------
        programs = list(Program.objects.filter(is_active=True))
        if not programs:
            self.stderr.write("No programs — run migrations first.")
            return
        users = []
        for uname, first, last in STUDENTS:
            u, _ = User.objects.get_or_create(
                username=uname,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "email": f"{uname}@example.com",
                },
            )
            u.set_password(STUDENT_PASSWORD)
            u.save()
            users.append(u)
            StudentProfile.objects.get_or_create(
                user=u,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "university": rng.choice(
                        ["IOE Pulchowk", "IOE Thapathali", "Kathmandu University"]
                    ),
                    "program": rng.choice(programs),
                },
            )
        md = User.objects.filter(username="md").first()
        if md:
            users.append(md)
            StudentProfile.objects.get_or_create(
                user=md,
                defaults={
                    "university": "IOE Pulchowk",
                    "program": Program.objects.get(code="COMP"),
                },
            )

        # A question-writer account to exercise the contributor → review
        # flow. Group created here too so seeding works before
        # setup_groups has run.
        contrib, _ = User.objects.get_or_create(
            username="contributor",
            defaults={
                "email": "contributor@ersathi.dev",
                "first_name": "Ram",
                "last_name": "Bhattarai",
            },
        )
        contrib.set_password(STUDENT_PASSWORD)
        # is_staff is required for admin login — object-level scoping in
        # QuestionAdmin still restricts them to their own drafts.
        contrib.is_staff = True
        contrib.save()
        Group.objects.get_or_create(name="Contributor")[0].user_set.add(
            contrib
        )

        # A Content Manager who runs the review.
        manager, _ = User.objects.get_or_create(
            username="content_manager",
            defaults={
                "email": "cm@ersathi.dev",
                "first_name": "Sita",
                "last_name": "Adhikari",
            },
        )
        manager.set_password(STUDENT_PASSWORD)
        manager.is_staff = True
        manager.save()
        Group.objects.get_or_create(name="Content Managers")[
            0
        ].user_set.add(manager)

        self.stdout.write(f"users: {len(users)}")

        # --- taxonomy ---------------------------------------------------
        subjects = []
        for code, name, pcodes, core in SUBJECTS:
            s, _ = Subject.objects.get_or_create(
                code=code, defaults={"name": name, "is_core": core}
            )
            s.weight = SUBJECT_WEIGHTS.get(code, 4)
            s.save(update_fields=["weight"])
            s.programs.set(Program.objects.filter(code__in=pcodes))
            subjects.append(s)

        chapters = []
        for subj in subjects:
            for i, title in enumerate(CHAPTERS[subj.code], start=1):
                c, _ = Chapter.objects.get_or_create(
                    subject=subj,
                    chapter_number=i,
                    defaults={
                        "title": title,
                        "content": (
                            f"<p>{title}: core concepts, derivations "
                            "and worked examples.</p>"
                        ),
                        "learning_objectives": f"<p>Understand {title.lower()}.</p>",
                        "estimated_duration_hours": rng.randint(2, 6),
                    },
                )
                c.weight = CHAPTER_WEIGHTS[(i - 1) % len(CHAPTER_WEIGHTS)]
                c.save(update_fields=["weight"])
                chapters.append(c)

        topics = []
        for ch in chapters:
            for j, tname in enumerate(TOPICS.get(ch.title, []), start=1):
                t, _ = Topic.objects.get_or_create(
                    chapter=ch, name=tname, defaults={"order": j}
                )
                topics.append(t)
        topic_map = {t.name: t for t in topics}

        # --- question bank ----------------------------------------------
        stems = []
        for i in range(6):
            st, _ = QuestionStem.objects.get_or_create(
                title=f"Worked example {i + 1}",
                defaults={
                    "content": "A typical exam-style scenario to analyse.",
                    "created_by": md,
                },
            )
            stems.append(st)

        q_ct = ContentType.objects.get_for_model(Question)
        questions = []
        for tname, text, opts, diff, expl in QUESTION_BANK:
            topic = topic_map.get(tname)
            if not topic:
                continue
            q, created = Question.objects.get_or_create(
                text=text,
                defaults={
                    "question_type": Question.QuestionType.SINGLE_BEST_ANSWER,
                    "chapter": topic.chapter,
                    "topic": topic,
                    "difficulty": diff,
                    "explanation": expl,
                    "marks": 1,
                    "status": Question.Status.PUBLISHED,
                    "created_by": md,
                },
            )
            if created:
                for pos, opt_text in enumerate(opts):
                    AnswerOption.objects.create(
                        question=q,
                        text=opt_text,
                        is_correct=(pos == 0),
                        position=pos,
                    )
            questions.append(q)
        self.stdout.write(f"questions: {len(questions)}")

        # One contributor-authored draft sitting at the review gate.
        draft_topic = topic_map.get("Traversal")
        if draft_topic:
            draft_q, created = Question.objects.get_or_create(
                text=(
                    "What is the time complexity of traversing a singly "
                    "linked list of n nodes?"
                ),
                defaults={
                    "question_type": Question.QuestionType.SINGLE_BEST_ANSWER,
                    "chapter": draft_topic.chapter,
                    "topic": draft_topic,
                    "difficulty": "easy",
                    "explanation": "Each of the n nodes is visited once — O(n).",
                    "marks": 1,
                    "status": Question.Status.DRAFT,
                    "created_by": contrib,
                },
            )
            if created:
                for pos, opt_text in enumerate(
                    ["O(n)", "O(log n)", "O(n²)", "O(1)"]
                ):
                    AnswerOption.objects.create(
                        question=draft_q,
                        text=opt_text,
                        is_correct=(pos == 0),
                        position=pos,
                    )

        # --- progress -----------------------------------------------------
        if QuestionAttempt.objects.count() < 10 and questions:
            attempts = []
            for u in users:
                for q in rng.sample(questions, min(10, len(questions))):
                    correct = q.options.filter(is_correct=True).first()
                    wrong = q.options.filter(is_correct=False).first()
                    good = rng.random() < 0.65
                    attempts.append(
                        QuestionAttempt(
                            user=u,
                            question=q,
                            selected_answer=correct if good else wrong,
                            is_correct=good,
                            source=rng.choice(["practice", "practice", "review"]),
                            time_taken=rng.randint(8, 90),
                        )
                    )
            QuestionAttempt.objects.bulk_create(attempts)

        for u in users:
            for ch in rng.sample(chapters, min(4, len(chapters))):
                pct = rng.randint(5, 95)
                ChapterProgress.objects.get_or_create(
                    user=u,
                    chapter=ch,
                    defaults={"completion_percentage": pct},
                )

        for u in users:
            for t in rng.sample(topics, min(5, len(topics))):
                attempted = rng.randint(3, 15)
                correct = rng.randint(1, attempted)
                lvl = rng.choice(
                    [
                        SkillMastery.Level.ATTEMPTED,
                        SkillMastery.Level.FAMILIAR,
                        SkillMastery.Level.PROFICIENT,
                        SkillMastery.Level.MASTERED,
                    ]
                )
                SkillMastery.objects.get_or_create(
                    user=u,
                    topic=t,
                    defaults={
                        "level": lvl,
                        "mastery_points": rng.randint(10, 95),
                        "questions_attempted": attempted,
                        "questions_correct": correct,
                    },
                )

        # Review cards — a few already overdue so the dashboard banner shows
        due_qs = questions[:12]
        for i, u in enumerate(users):
            start = i % 4
            end = start + 3
            for q in due_qs[start:end]:
                card, created = ReviewCard.objects.get_or_create(
                    user=u,
                    question=q,
                    defaults={
                        "due_at": now - timedelta(days=rng.randint(0, 3)),
                        "interval_days": rng.randint(1, 7),
                        "reps": rng.randint(1, 6),
                    },
                )
                if created and rng.random() < 0.6:
                    ReviewLog.objects.create(
                        card=card,
                        rating=rng.randint(2, 5),
                        is_correct=rng.random() < 0.7,
                        source="practice",
                        time_taken=rng.randint(10, 60),
                    )

        for u in users:
            StudyGoal.objects.get_or_create(
                user=u,
                defaults={"daily_question_target": rng.choice([10, 15, 20, 30])},
            )

        # --- gamification -------------------------------------------------
        badges = []
        for name, desc in BADGES:
            b, _ = Badge.objects.get_or_create(
                name=name, defaults={"description": desc, "created_by": md}
            )
            badges.append(b)
        for u in users:
            for b in rng.sample(badges, rng.randint(1, 3)):
                UserBadge.objects.get_or_create(user=u, badge=b)

        for u in users:
            for _ in range(rng.randint(1, 3)):
                Point.objects.get_or_create(
                    user=u,
                    reason=rng.choice(
                        [
                            "Daily practice bonus",
                            "Badge earned",
                            "Exam completion",
                            "Streak milestone",
                        ]
                    ),
                    defaults={
                        "value": rng.choice([5, 10, 15, 20]),
                        "type": rng.choice(["EXAM", "BADGE", "BONUS", "SYSTEM"]),
                    },
                )

        week_key = f"{today.isocalendar().year}-W{today.isocalendar().week:02d}"
        month_key = f"{today.year}-{today.month:02d}"
        for u in users:
            weekly = rng.randint(15, 320)
            monthly = weekly + rng.randint(50, 400)
            alltime = monthly + rng.randint(100, 800)
            for period, key, pts in (
                ("weekly", week_key, weekly),
                ("monthly", month_key, monthly),
                ("all_time", "all", alltime),
            ):
                Leaderboard.objects.update_or_create(
                    user=u,
                    period=period,
                    defaults={"period_key": key, "total_points": pts},
                )

        for u in users:
            cur = rng.randint(1, 12)
            Streak.objects.update_or_create(
                user=u,
                defaults={
                    "current_count": cur,
                    "longest_count": max(cur, rng.randint(cur, 30)),
                    "last_active_date": today
                    - timedelta(days=rng.choice([0, 0, 0, 1])),
                },
            )

        # --- engagement ---------------------------------------------------
        tags = []
        for label in [
            "important",
            "tricky",
            "formula",
            "past-paper",
            "must-revise",
            "common-mistake",
        ]:
            t, _ = Tag.objects.get_or_create(label=label, defaults={"slug": label})
            tags.append(t)

        if not TaggedItem.objects.exists():
            for t in tags:
                for q in rng.sample(questions, min(3, len(questions))):
                    TaggedItem.objects.create(tag=t, content_type=q_ct, object_id=q.id)

        if not LikedItem.objects.exists():
            for u in users:
                for q in rng.sample(questions, min(4, len(questions))):
                    LikedItem.objects.get_or_create(
                        user=u, content_type=q_ct, object_id=q.id
                    )

        if not BookmarkedItem.objects.exists():
            for u in users:
                for q in rng.sample(questions, min(3, len(questions))):
                    BookmarkedItem.objects.get_or_create(
                        user=u, content_type=q_ct, object_id=q.id
                    )

        if not UserNote.objects.exists():
            for u in users[:8]:
                q = rng.choice(questions)
                UserNote.objects.create(
                    user=u, question=q, body=rng.choice(NOTE_BODIES)
                )

        if not FlaggedItem.objects.exists():
            reasons = [r[0] for r in FlaggedItem.Reason.choices]
            for i, u in enumerate(users[:5]):
                FlaggedItem.objects.create(
                    user=u,
                    content_type=q_ct,
                    object_id=questions[i].id,
                    reason=reasons[i % len(reasons)],
                    detail="Flagged during review of practice set.",
                )

        if not Comment.objects.exists():
            parents = []
            for i, body in enumerate(COMMENT_BODIES[:9]):
                c = Comment.objects.create(
                    user=users[i % len(users)],
                    content_type=q_ct,
                    object_id=questions[i % len(questions)].id,
                    body=body,
                )
                parents.append(c)
            for i, body in enumerate(COMMENT_BODIES[9:]):
                Comment.objects.create(
                    user=users[(i + 3) % len(users)],
                    content_type=q_ct,
                    object_id=parents[i].object_id,
                    parent=parents[i],
                    body=body,
                )

        # --- notifications --------------------------------------------------
        if not Notification.objects.filter(type="ANNOUNCEMENT").exists():
            for i, u in enumerate(users):
                ntype, msg, link = NOTIFICATIONS[i % len(NOTIFICATIONS)]
                Notification.objects.create(
                    user=u,
                    type=ntype,
                    message=msg,
                    link=link,
                    is_read=(i % 3 == 0),
                )

        # --- assessments + study materials ---------------------------------
        comp = Program.objects.filter(code="COMP").first()
        exams = [
            ("IOE Entrance Mock — Set A", "ENTRANCE", comp, 120, 40),
            ("Data Structures Weekly Quiz", "CHAPTER", comp, 20, 40),
            ("Engineering Math Subject Test", "SUBJECT", None, 60, 50),
            ("IOE Past Paper 2078", "PAST", None, 120, 40),
        ]
        for title, etype, prog, dur, pass_s in exams:
            e, _ = Exam.objects.get_or_create(
                title=title,
                defaults={
                    "exam_type": etype,
                    "program": prog,
                    "duration": dur,
                    "pass_score": pass_s,
                    "opens_at": now - timedelta(days=3),
                    "closes_at": now + timedelta(days=14),
                    "created_by": md,
                },
            )
            secs = []
            for pos, sec in enumerate(
                ["Section A — Concepts", "Section B — Applied"], start=1
            ):
                s, _ = ExamSection.objects.get_or_create(
                    exam=e,
                    title=sec,
                    defaults={"position": pos, "kind": "fixed"},
                )
                secs.append(s)
            # Pin published questions into the fixed sections — half into
            # Section A, the rest into Section B — so a frozen paper
            # actually has questions to draw from.
            half = (len(questions) + 1) // 2
            for s_obj, chunk in zip(secs, (questions[:half], questions[half:])):
                for pos, q in enumerate(chunk, start=1):
                    SectionItem.objects.get_or_create(
                        section=s_obj,
                        question=q,
                        defaults={"position": pos},
                    )

        # Materials scope: chapter notes, program syllabus, video links —
        # past papers / practice sets live in the Exams section instead.
        for ch in chapters[:10]:
            StudyMaterial.objects.update_or_create(
                title=f"{ch.title} — Revision Notes",
                defaults={
                    "description": "Condensed notes for quick revision.",
                    "material_type": "NOTE",
                    "chapter": ch,
                    "file": f"study_materials/{ch.slug}-notes.pdf",
                    "created_by": md,
                },
            )
        if comp:
            StudyMaterial.objects.get_or_create(
                title="BE Computer Engineering — Full Syllabus",
                defaults={
                    "description": (
                        "Complete IOE syllabus for the Computer "
                        "Engineering program."
                    ),
                    "material_type": "SYLLABUS",
                    "program": comp,
                    "file": "study_materials/comp-syllabus.pdf",
                    "created_by": md,
                },
            )
        # Subject-wide material — not tied to a single chapter.
        if chapters:
            subj = chapters[0].subject
            StudyMaterial.objects.get_or_create(
                title=f"{subj.name} — Formula Sheet",
                defaults={
                    "description": "All key formulas in one reference sheet.",
                    "material_type": "NOTE",
                    "subject": subj,
                    "file": "study_materials/formula-sheet.pdf",
                    "created_by": md,
                },
            )
        for ch in chapters[10:14]:
            StudyMaterial.objects.get_or_create(
                title=f"{ch.title} — Explained (Video)",
                defaults={
                    "description": (
                        "Walkthrough video covering the chapter essentials."
                    ),
                    "material_type": "VIDEO",
                    "chapter": ch,
                    "external_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "created_by": md,
                },
            )

        counts = {
            m.__name__: m.objects.count()
            for m in (
                User,
                StudentProfile,
                Subject,
                Chapter,
                Topic,
                QuestionStem,
                Question,
                AnswerOption,
                QuestionAttempt,
                ChapterProgress,
                SkillMastery,
                ReviewCard,
                ReviewLog,
                StudyGoal,
                Badge,
                UserBadge,
                Point,
                Leaderboard,
                Streak,
                Tag,
                TaggedItem,
                LikedItem,
                UserNote,
                FlaggedItem,
                BookmarkedItem,
                Comment,
                Notification,
                Exam,
                ExamSection,
                StudyMaterial,
            )
        }
        self.stdout.write(self.style.SUCCESS("Seed complete:"))
        for name, n in counts.items():
            self.stdout.write(f"  {name}: {n}")
        self.stdout.write(f"student password: {STUDENT_PASSWORD}")
