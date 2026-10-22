from django.urls import include, path
from rest_framework.routers import DefaultRouter

from progress.views import (
    ChapterProgressViewSet,
    PracticeSessionViewSet,
    QuestionAttemptViewSet,
    ReviewCardViewSet,
    SkillMasteryViewSet,
    StudyGoalViewSet,
)

router = DefaultRouter()
router.register(
    "question-attempts", QuestionAttemptViewSet, basename="question-attempts"
)
router.register(
    "practice-sessions", PracticeSessionViewSet, basename="practice-sessions"
)
router.register(
    "chapter-progress", ChapterProgressViewSet, basename="chapter-progress"
)
router.register("skill-mastery", SkillMasteryViewSet, basename="skill-mastery")
router.register("review-cards", ReviewCardViewSet, basename="review-cards")
router.register("study-goals", StudyGoalViewSet, basename="study-goals")

urlpatterns = [
    path("", include(router.urls)),
]
