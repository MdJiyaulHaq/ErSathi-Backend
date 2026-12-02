"""Domain seeders for ``manage.py seed_dev``.

Each function owns one domain, is idempotent (get_or_create /
update_or_create / count guards), and returns the objects downstream
seeders need. The command wires them in FK-safe order.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from assessments.models import Exam, ExamSection, SectionItem
from core.management.seed_data import (
    BADGES,
    CHAPTER_WEIGHTS,
    CHAPTERS,
    COMMENT_BODIES,
    NOTE_BODIES,
    NOTIFICATIONS,
    QUESTION_BANK,
    STUDENT_PASSWORD,
    STUDENTS,
    SUBJECT_WEIGHTS,
    SUBJECTS,
    TOPICS,
)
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

# FK-safe wipe order — children before parents, seeded tables only.
WIPE_ORDER = (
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
)

# Models echoed in the final count report.
COUNTED_MODELS = (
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


def wipe():
    """Delete all seeded rows (dev only)."""
    for m in WIPE_ORDER:
        m.objects.all().delete()
    User.objects.filter(username__in=[s[0] for s in STUDENTS]).delete()


def seed_programs():
    """Medical-side programs; Engineering ships via migration."""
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


def seed_users(rng, programs):
    """Students, the dev superuser, a contributor and a Content Manager.

    Returns (users, md, contrib) — users includes `md` when present;
    contrib is the draft author for the review flow.
    """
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
    Group.objects.get_or_create(name="Contributor")[0].user_set.add(contrib)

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
    Group.objects.get_or_create(name="Content Managers")[0].user_set.add(manager)

    return users, md, contrib


def seed_taxonomy(rng):
    """Subjects → chapters → topics.

    Returns (chapters, topic_map) — topic_map keys names to Topic rows
    for the question bank's topic references.
    """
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
    return chapters, {t.name: t for t in topics}


def seed_questions(topic_map, md, contrib):
    """Published question bank + one contributor draft at the review gate."""
    for i in range(6):
        QuestionStem.objects.get_or_create(
            title=f"Worked example {i + 1}",
            defaults={
                "content": "A typical exam-style scenario to analyse.",
                "created_by": md,
            },
        )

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
            for pos, opt_text in enumerate(["O(n)", "O(log n)", "O(n²)", "O(1)"]):
                AnswerOption.objects.create(
                    question=draft_q,
                    text=opt_text,
                    is_correct=(pos == 0),
                    position=pos,
                )

    return questions


def seed_progress(rng, users, questions, chapters, topics, now):
    """Attempts, chapter progress, mastery, review cards, study goals."""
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


def seed_gamification(rng, users, md, today):
    """Badges, points ledger, leaderboards, streaks."""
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
                "last_active_date": today - timedelta(days=rng.choice([0, 0, 0, 1])),
            },
        )


def seed_engagement(rng, users, questions):
    """Tags, likes, bookmarks, notes, flags, comments (with replies)."""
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
                TaggedItem.objects.create(tag=t, question=q)

    if not LikedItem.objects.exists():
        for u in users:
            for q in rng.sample(questions, min(4, len(questions))):
                LikedItem.objects.get_or_create(user=u, question=q)

    if not BookmarkedItem.objects.exists():
        for u in users:
            for q in rng.sample(questions, min(3, len(questions))):
                BookmarkedItem.objects.get_or_create(user=u, question=q)

    if not UserNote.objects.exists():
        for u in users[:8]:
            q = rng.choice(questions)
            UserNote.objects.create(user=u, question=q, body=rng.choice(NOTE_BODIES))

    if not FlaggedItem.objects.exists():
        reasons = [r[0] for r in FlaggedItem.Reason.choices]
        for i, u in enumerate(users[:5]):
            FlaggedItem.objects.create(
                user=u,
                question=questions[i],
                reason=reasons[i % len(reasons)],
                detail="Flagged during review of practice set.",
            )

    if not Comment.objects.exists():
        parents = []
        for i, body in enumerate(COMMENT_BODIES[:9]):
            c = Comment.objects.create(
                user=users[i % len(users)],
                question=questions[i % len(questions)],
                body=body,
            )
            parents.append(c)
        for i, body in enumerate(COMMENT_BODIES[9:]):
            Comment.objects.create(
                user=users[(i + 3) % len(users)],
                question_id=parents[i].question_id,
                parent=parents[i],
                body=body,
            )


def seed_notifications(users):
    """One announcement-ish notification per user, every third read."""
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


def seed_exams(questions, now, md):
    """Four open exams, each with two fixed sections pinned to the bank."""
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


def seed_materials(chapters, md):
    """Chapter notes, a program syllabus, a subject sheet, videos.

    Scope: chapter notes, program syllabus, video links — past papers /
    practice sets live in the Exams section instead.
    """
    comp = Program.objects.filter(code="COMP").first()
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
                    "Complete IOE syllabus for the Computer " "Engineering program."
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
                "description": ("Walkthrough video covering the chapter essentials."),
                "material_type": "VIDEO",
                "chapter": ch,
                "external_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "created_by": md,
            },
        )
