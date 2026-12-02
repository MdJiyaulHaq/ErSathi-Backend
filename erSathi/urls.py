"""
URL configuration for erSathi project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import home

admin.site.site_header = "Er Sathi Admin"
admin.site.index_title = "Admin"

# All API endpoints live under /api/v1/ — versioned namespace so future
# breaking changes ship under /api/v2/ without touching consumers.
api_v1_patterns = [
    path("", include("core.urls")),
    path("", include("taxonomy.urls")),
    path("study-materials/", include("study_materials.urls")),
    path("questions/", include("questions.urls")),
    path("assessments/", include("assessments.urls")),
    path("progress/", include("progress.urls")),
    path("gamification/", include("gamification.urls")),
    path("", include("engagement.urls")),
    path("auth/", include("djoser.urls")),
    path("auth/", include("djoser.urls.jwt")),
]

# Social OAuth (Google) — only mounted when credentials exist so a
# misconfigured deploy 404s cleanly instead of raising at request time.
if settings.SOCIAL_AUTH_GOOGLE_OAUTH2_KEY:
    api_v1_patterns += [
        path("auth/", include("djoser.social.urls")),
    ]

api_v1_patterns += [
    # API documentation
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", home, name="home"),
    # Admin-widget internals — not versioned, only used inside /admin/
    path("ckeditor5/", include("django_ckeditor_5.urls")),
    path("api/v1/", include(api_v1_patterns)),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

    # Debug Toolbar
    try:
        import debug_toolbar

        urlpatterns.append(path("__debug__/", include(debug_toolbar.urls)))
    except ImportError:
        pass
