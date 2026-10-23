from django.urls import include, path
from rest_framework_nested import routers

from .views import AnswerOptionViewSet, QuestionStemViewSet, QuestionViewSet

router = routers.DefaultRouter()
router.register("options", AnswerOptionViewSet, basename="answer-options")
router.register("stems", QuestionStemViewSet, basename="question-stems")
router.register("", QuestionViewSet, basename="questions")


urlpatterns = [
    path("", include(router.urls)),
]
