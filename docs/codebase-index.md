# Codebase index

Map of the ErSathi backend — what lives where, and how to find the
tests for any module.

## Layout

```
erSathi/            Django project package
  settings.py         env-driven config, DRF, spectacular, media/static
  urls.py             router wiring: /api/<app>/ per domain
  celery.py           async tasks (none active yet)
<app>/               one package per domain; all follow the same shape
  models.py           entities + business rules (clean(), FSMs)
  serializers.py      DRF serializers — SerializerMethodFields carry
                      return-type hints for schema generation
  views.py            ModelViewSets; permissions on the class
  services.py         business logic extracted from views (where needed)
  admin.py            django-admin registrations + gates
  urls.py             app router (nested where the domain is nested)
  tests/              pytest package — one file per concern (below)
conftest.py          shared fixtures: users, api client, taxonomy tree,
                     questions, exam
docs/                schema.md, admin-test-plan.md, db-schema, this file
nginx/               prod reverse-proxy config
templates/           minimal templates (admin overrides only)
scripts/             seed/ops scripts
```

## Apps

| App | Owns | Key surfaces |
|---|---|---|
| `core` | User, StudentProfile, Notification, RoleApplication; contribution limits | `/api/users/`, `/api/notifications/`, `/api/role-applications/` |
| `taxonomy` | Program → Subject → Chapter → Topic tree | `/api/programs/`, `/api/subjects/`, `/api/chapters/`, `/api/topics/` |
| `questions` | Question, AnswerOption, review workflow, contribution/review caps | `/api/questions/`, `/api/questions/{id}/reviews/` |
| `assessments` | Exam, ExamSection, SectionItem/Pool, ExamAttempt; frozen papers, grading, negative marking | `/api/exams/`, `/api/exam-attempts/` |
| `study_materials` | StudyMaterial (file or external URL; exactly one scope) | `/api/study-materials/` |
| `engagement` | Like, Comment, Bookmark, Tag, UserNote, FlaggedItem | `/api/engagement/...` |
| `progress` | ChapterProgress, QuestionAttempt, SkillMastery, StudyGoal, PracticeSession | `/api/progress/`, `/api/question-attempts/` |
| `gamification` | Badge, PointsLedger, streaks, leaderboards | `/api/leaderboard/` |

## Tests — `<app>/tests/`

Every app's tests live in a package, one file per concern — never a
loose `tests.py`:

```
core/tests/
  conftest.py            app-scoped fixtures (e.g. assessments' exam
                         fixture, study_materials' material fixture)
  test_<domain>.py       one Test class (or tightly related pair) per
                         file, named for the thing under test
```

Shared fixtures used across apps live in the root `conftest.py`;
app-scoped fixtures live in `<app>/tests/conftest.py`.

| App | Test files |
|---|---|
| `core` | admin_bridge, contribution_limits, notifications, onboarding, password_reset, permissions, profile_gate, profile_serializer, role_applications, social_auth |
| `questions` | admin_gates, answer_options, caps, review_workflow, serializers, visibility |
| `taxonomy` | api, tree |
| `assessments` | attempt_api, explanation_reveal, frozen_paper, grading, start_rules |
| `study_materials` | permissions, scope_validation |
| `engagement` | bookmarks, comments, flagged_items, likes, notes, tags |
| `progress` | attempt_serializer, chapter_progress, practice_service, skill_mastery, study_goal |
| `gamification` | contribution_rewards, leaderboard, points, streak |

Run: `docker compose exec -T web pytest -q`

## Media & static

User uploads (`MEDIA_ROOT`, gitignored, served at `/media/` via nginx
in prod) are namespaced by domain — every `upload_to` is a subdir:

| Dir | Source |
|---|---|
| `media/avatars/` | `core.User.avatar` |
| `media/badges/icons/` | `gamification.Badge.icon` |
| `media/study_materials/` | `study_materials.StudyMaterial.file` |

Rules for new upload fields: always `upload_to="<domain>/"` — never
the media root. `MEDIA_STORAGE=s3` swaps the backend for S3 without
changing paths.

Static: `STATICFILES_DIRS` picks up `static/` if present (currently
unused); collectstatic output lands in `staticfiles/` (gitignored).
Admin customization lives in `templates/`.

## Conventions

- Schema: serializer method-fields must carry a return-type hint (or
  `@extend_schema_field`) — `manage.py spectacular` must stay at
  zero warnings.
- Migrations: `makemigrations --check` runs in pre-commit.
- Lint/format: black + isort + flake8 via pre-commit.
