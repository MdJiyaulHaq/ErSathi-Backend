"""
Django settings for erSathi project.

An engineering license preparation platform with exam management,
progress tracking, gamification, and educational content management.

For more information on this file, see
https://docs.djangoproject.com/en/5.1/topics/settings/

For the full list of settings and their values, see
https://docs.djangoproject.com/en/5.1/ref/settings/
"""

import os
from datetime import timedelta
from pathlib import Path

from django.urls import reverse_lazy

# ============================================================================
# BASE CONFIGURATION
# ============================================================================

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("SECRET_KEY")
DEBUG = os.environ.get("DEBUG", "False").lower() in ("true", "1", "yes")
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# Public site URL — drives the admin "Visit site" link and CORS.
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000")

if not DEBUG and not SECRET_KEY:
    raise RuntimeError(
        "SECRET_KEY is not set. Refusing to start with DEBUG=False — "
        "set it via the environment (.env)."
    )


# ============================================================================
# INSTALLED APPS
# ============================================================================

DJANGO_APPS = [
    # Unfold must precede django.contrib.admin — it overrides admin templates.
    "unfold",
    "unfold.contrib.filters",
    "unfold.contrib.forms",
    "unfold.contrib.inlines",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    # REST Framework & API
    "rest_framework",
    "drf_spectacular",
    # Authentication
    "djoser",
    # Social login (Google OAuth2 via djoser.social)
    "social_django",
    # Content Management
    "django_ckeditor_5",
    # API Tools
    "django_filters",
    "corsheaders",
]

if DEBUG:
    THIRD_PARTY_APPS.append("debug_toolbar")

LOCAL_APPS = [
    "core.apps.CoreConfig",
    "taxonomy.apps.TaxonomyConfig",
    "study_materials.apps.StudyMaterialsConfig",
    "questions.apps.QuestionsConfig",
    "assessments.apps.AssessmentsConfig",
    "progress.apps.ProgressConfig",
    "gamification.apps.GamificationConfig",
    "engagement.apps.EngagementConfig",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS


# ============================================================================
# AUTHENTICATION & PERMISSIONS
# ============================================================================

AUTH_USER_MODEL = "core.User"

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    # Google OAuth2 — djoser.social drives the authorization-code
    # exchange; this backend maps the Google profile onto User.
    "social_core.backends.google.GoogleOAuth2",
]

# ----------------------------------------------------------------------------
# Google OAuth2 — create a client in Google Cloud Console, set the env
# vars, done. With no key configured the /auth/o/ endpoints simply 404.
# ----------------------------------------------------------------------------
SOCIAL_AUTH_GOOGLE_OAUTH2_KEY = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "")
SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "")
# The only URI Google may bounce back to — the frontend's callback page.
SOCIAL_AUTH_ALLOWED_REDIRECT_URIS = [f"{FRONTEND_URL}/auth/callback"]
# Ask for exactly what we use — email + basic profile.
SOCIAL_AUTH_GOOGLE_OAUTH2_SCOPE = ["openid", "email", "profile"]

# ============================================================================
# MIDDLEWARE
# ============================================================================

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # CORS must run before CommonMiddleware so redirects/errors also get headers
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

if DEBUG:
    MIDDLEWARE.insert(0, "debug_toolbar.middleware.DebugToolbarMiddleware")

INTERNAL_IPS = ["127.0.0.1"]

ROOT_URLCONF = "erSathi.urls"

# ============================================================================
# TEMPLATES
# ============================================================================

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "erSathi.wsgi.application"

# ============================================================================
# CACHE CONFIGURATION (Valkey/Redis)
# ============================================================================

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        "KEY_PREFIX": "ersathi",
        "TIMEOUT": 300,  # 5 minutes default
    }
}

# ============================================================================
# DATABASE
# ============================================================================

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME"),
        "USER": os.environ.get("DB_USER"),
        "PASSWORD": os.environ.get("DB_PASSWORD"),
        "HOST": os.environ.get("DB_HOST", "db"),
        "PORT": os.environ.get("DB_PORT", "5432"),
        # Reuse connections across requests instead of paying a fresh
        # Postgres handshake on every request.
        "CONN_MAX_AGE": 60,
    }
}

# ============================================================================
# PASSWORD VALIDATION
# ============================================================================

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# ============================================================================
# INTERNATIONALIZATION & LOCALIZATION
# ============================================================================

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kathmandu"
USE_I18N = True
USE_TZ = True

# ============================================================================
# STATIC & MEDIA FILES
# ============================================================================

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"] if (BASE_DIR / "static").exists() else []
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Media backend: local filesystem by default. Set MEDIA_STORAGE=s3 to
# store uploads (avatars, CKEditor images) in S3-compatible object
# storage — AWS_* vars below, with AWS_S3_ENDPOINT_URL for R2/MinIO.
MEDIA_STORAGE = os.environ.get("MEDIA_STORAGE", "filesystem")

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

if MEDIA_STORAGE == "s3":
    STORAGES["default"]["BACKEND"] = "storages.backends.s3boto3.S3Boto3Storage"
    AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
    AWS_STORAGE_BUCKET_NAME = os.environ.get("AWS_STORAGE_BUCKET_NAME")
    AWS_S3_REGION_NAME = os.environ.get("AWS_S3_REGION_NAME", "auto")
    AWS_S3_ENDPOINT_URL = os.environ.get("AWS_S3_ENDPOINT_URL")
    AWS_LOCATION = os.environ.get("AWS_S3_LOCATION", "media")
    AWS_S3_FILE_OVERWRITE = False
    AWS_QUERYSTRING_AUTH = False  # avatars are public — no signed URLs

# CKEditor 5 uploads handled via MEDIA_ROOT

# ============================================================================
# DEFAULT PRIMARY KEY FIELD TYPE
# ============================================================================

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ============================================================================
# REST FRAMEWORK & API CONFIGURATION
# ============================================================================

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    # Only authentication by default — every viewset declares its own
    # permission classes. DjangoModelPermissions is intentionally NOT a
    # global default (DRF docs: it silently 403s write ops for users
    # without model perms and is easy to misconfigure).
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        # Per-IP anon + per-user rates; env-overridable — heavy dev
        # sessions (many page loads = many API calls) exhaust the
        # defaults quickly. Raise DRF_USER_RATE locally instead of
        # lowering protections in prod.
        "anon": os.environ.get("DRF_ANON_RATE", "100/day"),
        "user": os.environ.get("DRF_USER_RATE", "1000/day"),
        # Flag submissions — spam vector beyond the per-target uniques;
        # 10/day is generous for honest reporters, cheap for pranksters.
        "flags": os.environ.get("DRF_FLAG_RATE", "10/day"),
    },
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardPagination",
    "PAGE_SIZE": 10,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
}

# ============================================================================
# JWT CONFIGURATION
# ============================================================================

SIMPLE_JWT = {
    "AUTH_HEADER_TYPES": ("Bearer",),
    "ACCESS_TOKEN_LIFETIME": timedelta(days=5),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=5),
    # /auth/jwt/create/ — restores soft-deleted accounts inside grace.
    "TOKEN_OBTAIN_SERIALIZER": "core.serializers.TokenObtainPairSerializer",
}

DJOSER = {
    "SERIALIZERS": {
        "current_user": "core.serializers.CurrentUserSerializer",
    },
    # Emailed link lands on the frontend's /reset-password page —
    # djoser str.format()s the {uid}/{token} placeholders.
    "PASSWORD_RESET_CONFIRM_URL": (
        f"{FRONTEND_URL}/reset-password?uid={{uid}}&token={{token}}"
    ),
    # djoser.social validates the callback URI against its OWN conf
    # object (this dict), not the top-level setting — both must exist:
    # this one for ProviderAuthView's check, the top-level copy for
    # social_core's redirect sanitization during the callback.
    "SOCIAL_AUTH_ALLOWED_REDIRECT_URIS": [f"{FRONTEND_URL}/auth/callback"],
}

# ============================================================================
# EMAIL — password-reset links
# ============================================================================
# Dev prints mail to the docker log (no SMTP needed); production takes
# real SMTP settings from the environment.
EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND",
    (
        "django.core.mail.backends.console.EmailBackend"
        if DEBUG
        else "django.core.mail.backends.smtp.EmailBackend"
    ),
)
DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL", "Er Sathi <no-reply@ersathi.com>"
)
EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True").lower() in (
    "true",
    "1",
    "yes",
)

# Password-reset link lifetime — Django defaults to 3 days; one hour
# keeps the emailed-token window tight.
PASSWORD_RESET_TIMEOUT = 60 * 60

# Social auth stores the OAuth state nonce in the session — the
# cross-origin callback fetch needs credentials, and Lax still allows
# the top-level GET redirect back from Google.
SESSION_COOKIE_SAMESITE = "Lax"

# ============================================================================
# SPECTACULAR (DRF API DOCUMENTATION)
# ============================================================================

SPECTACULAR_SETTINGS = {
    "TITLE": "ErSathi API",
    "DESCRIPTION": "An engineering license preparation platform with exam management, progress tracking, and gamification.",
    "VERSION": "1.0.2",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVERS": [
        {"url": "http://localhost:8000", "description": "Local Development"},
        {"url": "https://api.ersathi.com", "description": "Production"},
    ],
    # Five models each define a `status` TextChoices — name them
    # explicitly so the schema doesn't collapse them to
    # "Status644Enum". ExamAttempt.Status and PracticeSession.Status
    # share identical values and merge into one component, so a
    # single neutral name covers both.
    "ENUM_NAME_OVERRIDES": {
        "QuestionStatusEnum": "questions.models.Question.Status",
        "RoleApplicationStatusEnum": "core.models.RoleApplication.Status",
        "AttemptStatusEnum": "assessments.models.ExamAttempt.Status",
        "FlaggedItemStatusEnum": "engagement.models.FlaggedItem.Status",
        # Exam.feedback_mode and ExamAttempt.mode share this choice
        # class — one name covers both (same enum, two field names).
        "FeedbackModeEnum": "assessments.models.Exam.FeedbackMode",
    },
}

# ============================================================================
# CORS CONFIGURATION
# ============================================================================

CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    FRONTEND_URL,
]
# Social sign-in fetches carry the session cookie (the OAuth state
# nonce) — the browser drops it unless the API opts in.
CORS_ALLOW_CREDENTIALS = True

# ============================================================================
# PRODUCTION SECURITY
# ============================================================================

# nginx always sets X-Forwarded-Proto ($scheme), so trusting it is safe here.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Env-driven, comma-separated — extend on the server, e.g. https://api.ersathi.com
CSRF_TRUSTED_ORIGINS = os.environ.get(
    "CSRF_TRUSTED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
).split(",")

# Enable once TLS terminates at nginx (HTTPS_ENABLED=true in .env).
# Kept off by default: current prod deploy serves plain HTTP and enabling
# these prematurely would break logins (secure cookies never sent).
HTTPS_ENABLED = os.environ.get("HTTPS_ENABLED", "False").lower() in ("true", "1", "yes")
if HTTPS_ENABLED:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000  # 1 year
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

# ============================================================================
# CKEDITOR 5 CONFIGURATION
# ============================================================================

# Uploads land in MEDIA_ROOT (served by nginx at /media/ in prod)
CKEDITOR_5_FILE_STORAGE = "django.core.files.storage.FileSystemStorage"
CKEDITOR_5_UPLOAD_FILE_TYPES = ["jpeg", "jpg", "png", "gif", "webp", "svg"]
CKEDITOR_5_FILE_UPLOAD_PERMISSION = "staff"  # only admin staff can upload

CKEDITOR_5_CONFIGS = {
    "default": {
        "toolbar": [
            "heading",
            "|",
            "bold",
            "italic",
            "underline",
            "strikethrough",
            "fontSize",
            "fontColor",
            "fontBackgroundColor",
            "|",
            "bulletedList",
            "numberedList",
            "todoList",
            "|",
            "outdent",
            "indent",
            "blockQuote",
            "|",
            "link",
            "insertTable",
            "codeBlock",
            "mediaEmbed",
            "imageUpload",
            "horizontalLine",
            "|",
            "undo",
            "redo",
            "sourceEditing",
        ],
        "heading": {
            "options": [
                {
                    "model": "paragraph",
                    "title": "Paragraph",
                    "class": "ck-heading_paragraph",
                },
                {
                    "model": "heading2",
                    "view": "h2",
                    "title": "Heading 2",
                    "class": "ck-heading_heading2",
                },
                {
                    "model": "heading3",
                    "view": "h3",
                    "title": "Heading 3",
                    "class": "ck-heading_heading3",
                },
                {
                    "model": "heading4",
                    "view": "h4",
                    "title": "Heading 4",
                    "class": "ck-heading_heading4",
                },
            ]
        },
        "table": {
            "contentToolbar": [
                "tableColumn",
                "tableRow",
                "mergeTableCells",
                "tableProperties",
                "tableCellProperties",
            ]
        },
        "image": {
            "toolbar": [
                "imageTextAlternative",
                "toggleImageCaption",
                "imageStyle:inline",
                "imageStyle:block",
                "imageStyle:side",
            ]
        },
        "htmlSupport": {
            "allow": [
                {
                    "name": r".*",
                    "attributes": True,
                    "classes": True,
                    "styles": True,
                }
            ]
        },
        "language": "en",
    }
}

# ============================================================================
# LOGGING CONFIGURATION
# ============================================================================

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {module} {process:d} {thread:d} {message}",
            "style": "{",
        },
        "simple": {
            "format": "{levelname} {asctime} {module} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "formatter": "simple",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}


# ============================================================================
# UNFOLD — ADMIN THEME
# ============================================================================
# Colors mirror the frontend accent (#0a84ff light / #409cff dark) so the
# admin reads as the same product. Sidebar navigation groups are configured
# here too — grouped by domain, not by app name.

UNFOLD = {
    "SITE_TITLE": "Er Sathi",
    "SITE_HEADER": "Er Sathi Admin",
    "SITE_SUBHEADER": "Content & review console",
    # "Visit site" links — env-driven, never hardcoded.
    "SITE_URL": FRONTEND_URL,
    # Dashboard metrics: pending reviews, open flags, question counts.
    "DASHBOARD_CALLBACK": "core.admin_dashboard.dashboard_callback",
    # Sidebar grouped by domain — reviewers think "question bank",
    # not Django app names.
    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "Content bank",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Questions",
                        "icon": "quiz",
                        "link": reverse_lazy("admin:questions_question_changelist"),
                        "permission": "core.permissions.nav_view_questions",
                    },
                    {
                        "title": "Question stems",
                        "icon": "article",
                        "link": reverse_lazy("admin:questions_questionstem_changelist"),
                        "permission": "core.permissions.nav_view_questionstems",
                    },
                    {
                        "title": "Question reviews",
                        "icon": "fact_check",
                        "link": reverse_lazy(
                            "admin:questions_questionreview_changelist"
                        ),
                        "permission": "core.permissions.nav_view_questionreviews",
                    },
                    {
                        "title": "Study materials",
                        "icon": "library_books",
                        "link": reverse_lazy(
                            "admin:study_materials_studymaterial_changelist"
                        ),
                        "permission": "core.permissions.nav_view_studymaterials",
                    },
                    {
                        "title": "Fields",
                        "icon": "school",
                        "link": reverse_lazy("admin:taxonomy_field_changelist"),
                        "permission": "core.permissions.nav_view_fields",
                    },
                    {
                        "title": "Programs",
                        "icon": "grid_view",
                        "link": reverse_lazy("admin:taxonomy_program_changelist"),
                        "permission": "core.permissions.nav_view_programs",
                    },
                    {
                        "title": "Subjects",
                        "icon": "subject",
                        "link": reverse_lazy("admin:taxonomy_subject_changelist"),
                        "permission": "core.permissions.nav_view_subjects",
                    },
                    {
                        "title": "Chapters",
                        "icon": "menu_book",
                        "link": reverse_lazy("admin:taxonomy_chapter_changelist"),
                        "permission": "core.permissions.nav_view_chapters",
                    },
                    {
                        "title": "Topics",
                        "icon": "topic",
                        "link": reverse_lazy("admin:taxonomy_topic_changelist"),
                        "permission": "core.permissions.nav_view_topics",
                    },
                ],
            },
            {
                "title": "Exams",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Exams",
                        "icon": "assignment",
                        "link": reverse_lazy("admin:assessments_exam_changelist"),
                        "permission": "core.permissions.nav_view_exams",
                    },
                    {
                        "title": "Exam sections",
                        "icon": "view_list",
                        "link": reverse_lazy(
                            "admin:assessments_examsection_changelist"
                        ),
                        "permission": "core.permissions.nav_view_examsections",
                    },
                    {
                        "title": "Exam attempts",
                        "icon": "rate_review",
                        "link": reverse_lazy(
                            "admin:assessments_examattempt_changelist"
                        ),
                        "permission": "core.permissions.nav_view_examattempts",
                    },
                ],
            },
            {
                "title": "Progress",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Chapter progress",
                        "icon": "trending_up",
                        "link": reverse_lazy(
                            "admin:progress_chapterprogress_changelist"
                        ),
                        "permission": "core.permissions.nav_view_chapterprogress",
                    },
                    {
                        "title": "Question attempts",
                        "icon": "checklist",
                        "link": reverse_lazy(
                            "admin:progress_questionattempt_changelist"
                        ),
                        "permission": "core.permissions.nav_view_questionattempts",
                    },
                    {
                        "title": "Skill mastery",
                        "icon": "psychology",
                        "link": reverse_lazy("admin:progress_skillmastery_changelist"),
                        "permission": "core.permissions.nav_view_skillmastery",
                    },
                    {
                        "title": "Review cards",
                        "icon": "style",
                        "link": reverse_lazy("admin:progress_reviewcard_changelist"),
                        "permission": "core.permissions.nav_view_reviewcards",
                    },
                    {
                        "title": "Review logs",
                        "icon": "history",
                        "link": reverse_lazy("admin:progress_reviewlog_changelist"),
                        "permission": "core.permissions.nav_view_reviewlogs",
                    },
                    {
                        "title": "Study goals",
                        "icon": "track_changes",
                        "link": reverse_lazy("admin:progress_studygoal_changelist"),
                        "permission": "core.permissions.nav_view_studygoals",
                    },
                ],
            },
            {
                "title": "Gamification",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Badges",
                        "icon": "military_tech",
                        "link": reverse_lazy("admin:gamification_badge_changelist"),
                        "permission": "core.permissions.nav_view_badges",
                    },
                    {
                        "title": "User badges",
                        "icon": "workspace_premium",
                        "link": reverse_lazy("admin:gamification_userbadge_changelist"),
                        "permission": "core.permissions.nav_view_userbadges",
                    },
                    {
                        "title": "Points",
                        "icon": "bolt",
                        "link": reverse_lazy("admin:gamification_point_changelist"),
                        "permission": "core.permissions.nav_view_points",
                    },
                    {
                        "title": "Leaderboard",
                        "icon": "leaderboard",
                        "link": reverse_lazy(
                            "admin:gamification_leaderboard_changelist"
                        ),
                        "permission": "core.permissions.nav_view_leaderboards",
                    },
                    {
                        "title": "Streaks",
                        "icon": "local_fire_department",
                        "link": reverse_lazy("admin:gamification_streak_changelist"),
                        "permission": "core.permissions.nav_view_streaks",
                    },
                ],
            },
            {
                "title": "Engagement",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Tags",
                        "icon": "sell",
                        "link": reverse_lazy("admin:engagement_tag_changelist"),
                        "permission": "core.permissions.nav_view_tags",
                    },
                    {
                        "title": "Tagged items",
                        "icon": "label",
                        "link": reverse_lazy("admin:engagement_taggeditem_changelist"),
                        "permission": "core.permissions.nav_view_taggeditems",
                    },
                    {
                        "title": "Likes",
                        "icon": "favorite",
                        "link": reverse_lazy("admin:engagement_likeditem_changelist"),
                        "permission": "core.permissions.nav_view_likeditems",
                    },
                    {
                        "title": "Flagged items",
                        "icon": "flag",
                        "link": reverse_lazy("admin:engagement_flaggeditem_changelist"),
                        "permission": "core.permissions.nav_view_flaggeditems",
                    },
                    {
                        "title": "Bookmarks",
                        "icon": "bookmark",
                        "link": reverse_lazy(
                            "admin:engagement_bookmarkeditem_changelist"
                        ),
                        "permission": "core.permissions.nav_view_bookmarkeditems",
                    },
                    {
                        "title": "Comments",
                        "icon": "comment",
                        "link": reverse_lazy("admin:engagement_comment_changelist"),
                        "permission": "core.permissions.nav_view_comments",
                    },
                    {
                        "title": "Notes",
                        "icon": "sticky_note_2",
                        "link": reverse_lazy("admin:engagement_usernote_changelist"),
                        "permission": "core.permissions.nav_view_usernotes",
                    },
                ],
            },
            {
                "title": "Accounts",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Users",
                        "icon": "groups",
                        "link": reverse_lazy("admin:core_user_changelist"),
                        "permission": "core.permissions.nav_view_users",
                    },
                    {
                        "title": "Student profiles",
                        "icon": "id_card",
                        "link": reverse_lazy("admin:core_studentprofile_changelist"),
                        "permission": "core.permissions.nav_view_studentprofiles",
                    },
                    {
                        "title": "Notifications",
                        "icon": "notifications",
                        "link": reverse_lazy("admin:core_notification_changelist"),
                        "permission": "core.permissions.nav_view_notifications",
                    },
                    {
                        "title": "Role applications",
                        "icon": "how_to_reg",
                        "link": reverse_lazy("admin:core_roleapplication_changelist"),
                        "permission": "core.permissions.nav_view_roleapplications",
                    },
                    {
                        "title": "Groups",
                        "icon": "admin_panel_settings",
                        "link": reverse_lazy("admin:auth_group_changelist"),
                        "permission": "core.permissions.nav_view_groups",
                    },
                ],
            },
        ],
    },
    "COLORS": {
        "primary": {
            "50": "239 246 255",
            "100": "219 234 254",
            "200": "191 219 254",
            "300": "147 197 253",
            "400": "96 165 250",
            "500": "10 132 255",
            "600": "0 113 227",
            "700": "0 94 195",
            "800": "30 64 175",
            "900": "30 58 138",
            "950": "23 37 84",
        },
    },
}
