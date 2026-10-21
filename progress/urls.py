from django.urls import include, path
from rest_framework_nested import routers

from progress.views import ChapterProgressViewSet, QuestionAttemptViewSet

routers = routers.DefaultRouter()
routers.register(
    "question-attempts", QuestionAttemptViewSet, basename="question-attempts"
)
routers.register(
    "chapter-progress", ChapterProgressViewSet, basename="chapter-progress"
)
urlpatterns = [
    path("", include(routers.urls)),
]
