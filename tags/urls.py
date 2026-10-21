from django.urls import include, path
from rest_framework_nested import routers

# from tags.views import TagViewSet
from tags.views import TagViewSet

routers = routers.DefaultRouter()
routers.register("", TagViewSet, basename="tag")

urlpatterns = [
    path("", include(routers.urls)),
]
