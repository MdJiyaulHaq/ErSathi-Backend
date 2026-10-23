from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand

from taxonomy.models import Chapter, Subject, Topic
from study_materials.models import StudyMaterial
from questions.models import (
    AnswerOption,
    Question,
    QuestionReview,
    QuestionStem,
)
from assessments.models import Exam, ExamAttempt
from progress.models import ChapterProgress, QuestionAttempt
from gamification.models import Badge

# Groups retired by the consolidation — members lose the bundled
# permissions; privileges now come only from the canonical groups.
LEGACY_GROUPS = ["Academic Staff", "Student Support Staff"]


class Command(BaseCommand):
    help = "Creates default user groups and assigns permissions"

    def handle(self, *args, **kwargs):
        # Canonical groups
        admin_group, _ = Group.objects.get_or_create(name="Administrators")
        content_manager_group, _ = Group.objects.get_or_create(
            name="Content Managers"
        )
        contributor_group, _ = Group.objects.get_or_create(name="Contributor")

        # Retire legacy groups — removes them (and their bundled
        # permissions) from every member account.
        removed, _ = Group.objects.filter(name__in=LEGACY_GROUPS).delete()
        if removed:
            self.stdout.write(f"Removed {removed} legacy group objects")

        # Get content types for all models
        study_material_ct = ContentType.objects.get_for_model(StudyMaterial)
        subject_ct = ContentType.objects.get_for_model(Subject)
        chapter_ct = ContentType.objects.get_for_model(Chapter)
        topic_ct = ContentType.objects.get_for_model(Topic)
        question_ct = ContentType.objects.get_for_model(Question)
        answer_ct = ContentType.objects.get_for_model(AnswerOption)
        stem_ct = ContentType.objects.get_for_model(QuestionStem)
        review_ct = ContentType.objects.get_for_model(QuestionReview)
        exam_ct = ContentType.objects.get_for_model(Exam)
        exam_attempt_ct = ContentType.objects.get_for_model(ExamAttempt)
        badge_ct = ContentType.objects.get_for_model(Badge)
        progress_ct = ContentType.objects.get_for_model(ChapterProgress)
        question_attempt_ct = ContentType.objects.get_for_model(QuestionAttempt)

        # Content Managers — full question-bank and content surface:
        # they author questions, run the review, curate
        # taxonomy and materials, and can view attempts/progress.
        content_manager_permissions = [
            *Permission.objects.filter(content_type=study_material_ct),
            *Permission.objects.filter(content_type=subject_ct),
            *Permission.objects.filter(content_type=chapter_ct),
            *Permission.objects.filter(content_type=topic_ct),
            *Permission.objects.filter(content_type=question_ct),
            *Permission.objects.filter(content_type=answer_ct),
            *Permission.objects.filter(content_type=stem_ct),
            *Permission.objects.filter(content_type=review_ct),
            *Permission.objects.filter(content_type=exam_ct),
            *Permission.objects.filter(content_type=badge_ct),
            Permission.objects.get(
                content_type=exam_attempt_ct, codename="view_examattempt"
            ),
            Permission.objects.get(
                content_type=progress_ct, codename="view_chapterprogress"
            ),
            Permission.objects.get(
                content_type=question_attempt_ct, codename="view_questionattempt"
            ),
        ]
        content_manager_group.permissions.set(content_manager_permissions)

        # Contributors — students who log into the admin to author
        # question drafts. Object-level scoping in QuestionAdmin
        # restricts them to their own drafts; review gates stay with
        # Content Managers. Taxonomy view perms are needed for the
        # chapter/subject/topic pickers in the admin form.
        contributor_permissions = [
            Permission.objects.get(
                content_type=question_ct, codename="add_question"
            ),
            Permission.objects.get(
                content_type=question_ct, codename="change_question"
            ),
            Permission.objects.get(
                content_type=question_ct, codename="view_question"
            ),
            Permission.objects.get(
                content_type=answer_ct, codename="add_answeroption"
            ),
            Permission.objects.get(
                content_type=answer_ct, codename="change_answeroption"
            ),
            Permission.objects.get(
                content_type=answer_ct, codename="view_answeroption"
            ),
            Permission.objects.get(
                content_type=chapter_ct, codename="view_chapter"
            ),
            Permission.objects.get(
                content_type=subject_ct, codename="view_subject"
            ),
            Permission.objects.get(content_type=topic_ct, codename="view_topic"),
        ]
        contributor_group.permissions.set(contributor_permissions)

        # Administrators get all permissions
        admin_permissions = Permission.objects.all()
        admin_group.permissions.set(admin_permissions)

        self.stdout.write(
            self.style.SUCCESS("Successfully set up user groups and permissions")
        )
