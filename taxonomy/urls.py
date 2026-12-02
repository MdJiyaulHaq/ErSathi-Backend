from django.urls import include, path
from rest_framework_nested import routers

from .views import (
    ChapterViewSet,
    FieldViewSet,
    ProgramViewSet,
    SubjectViewSet,
    TopicViewSet,
)

router = routers.DefaultRouter()
router.register("fields", FieldViewSet, basename="fields")
router.register("programs", ProgramViewSet, basename="programs")
router.register("subjects", SubjectViewSet, basename="subjects")
# Flat chapters route for deep links (/practice?chapter=N) — the
# nested /subjects/<id>/chapters/ route stays for browsing.
router.register("chapters", ChapterViewSet, basename="chapters")

subject_router = routers.NestedDefaultRouter(router, "subjects", lookup="subject")
subject_router.register("chapters", ChapterViewSet, basename="subject-chapters")

chapter_router = routers.NestedDefaultRouter(
    subject_router, "chapters", lookup="chapter"
)
chapter_router.register("topics", TopicViewSet, basename="chapter-topics")

urlpatterns = [
    path("", include(router.urls)),
    path("", include(subject_router.urls)),
    path("", include(chapter_router.urls)),
]
