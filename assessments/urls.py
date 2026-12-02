from django.urls import include, path
from rest_framework_nested import routers

from . import views

# Root router
router = routers.DefaultRouter()
router.register("exams", views.ExamViewSet, basename="exam")

# Nested routers: sections (staff CRUD) and attempts (owner/staff read,
# created via POST /exams/<pk>/start/)
exam_router = routers.NestedDefaultRouter(router, r"exams", lookup="exam")
exam_router.register("attempts", views.ExamAttemptViewSet, basename="exam-attempts")
exam_router.register("sections", views.ExamSectionViewSet, basename="exam-sections")

urlpatterns = [
    path("", include(router.urls)),
    path("", include(exam_router.urls)),
]
