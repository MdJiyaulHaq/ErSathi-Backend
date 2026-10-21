from django.urls import include, path
from rest_framework.routers import DefaultRouter

from study_materials.views import StudyMaterialViewSet

router = DefaultRouter()
router.register("", StudyMaterialViewSet, basename="study-materials")
urlpatterns = [
    path("", include(router.urls)),
]
