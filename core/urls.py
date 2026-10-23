from django.urls import include, path
from rest_framework_nested import routers

from core import views


app_name = "core"
router = routers.DefaultRouter()
router.register(
    "student-profiles", views.StudentProfileViewSet, basename="student-profile"
)
router.register(
    "notifications", views.NotificationViewSet, basename="notification"
)
router.register(
    "role-applications", views.RoleApplicationViewSet, basename="role-application"
)

urlpatterns = [
    path("", include(router.urls)),
]
