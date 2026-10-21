from django.urls import include, path
from rest_framework_nested import routers

from core import views

from .views import StudentProfileViewSet

app_name = "core"
router = routers.DefaultRouter()
router.register(
    "student-profiles", views.StudentProfileViewSet, basename="student-profile"
)

urlpatterns = [
    path("", include(router.urls)),
]
