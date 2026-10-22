# ErSathi Database Schema

Generated from live model introspection (Oct 2026). Mermaid ER diagram plus
per-app field tables. `FK`/`1:1` = required unless noted, `?` = nullable,
`GFK` = generic foreign key (content_type + object_id).

## Entity-Relationship Diagram

```mermaid
erDiagram
    User ||--o| StudentProfile : "1:1 student_profile"
    User ||--o| Streak : "1:1 streak"
    User ||--o| StudyGoal : "1:1 study_goal"
    User ||--o{ Notification : notifications
    User ||--o{ Point : points
    User ||--o{ Leaderboard : leaderboard_entries
    User ||--o{ UserBadge : badges
    User ||--o{ ChapterProgress : chapter_progress
    User ||--o{ QuestionAttempt : question_attempts
    User ||--o{ SkillMastery : skill_mastery
    User ||--o{ ReviewCard : review_cards
    User ||--o{ LikedItem : liked_items
    User ||--o{ UserNote : notes
    User ||--o{ BookmarkedItem : bookmarks
    User ||--o{ FlaggedItem : flags
    User ||--o{ Comment : comments

    Field ||--o{ Program : programs
    Subject }o--o{ Program : "M2M programs"
    Subject }o--o{ Subject : "M2M prerequisites"
    Subject ||--o{ Chapter : chapters
    Chapter ||--o{ Topic : topics
    Chapter ||--o{ Question : questions
    Chapter ||--o{ StudyMaterial : materials
    Chapter ||--o{ ChapterProgress : student_progress
    Topic ||--o{ Question : questions
    Topic ||--o{ SkillMastery : masteries

    QuestionStem ||--o{ Question : "0..n stem group"
    Question ||--o{ Question : "supersedes chain"
    Question ||--o{ AnswerOption : options
    Question ||--o{ QuestionReview : reviews
    Question ||--o{ QuestionAttempt : attempts
    Question ||--o{ ReviewCard : review_cards
    Question ||--o{ UserNote : notes
    AnswerOption ||--o{ QuestionAttempt : selected_answer
    ReviewCard ||--o{ ReviewLog : logs
    Badge ||--o{ UserBadge : users

    BookmarkedItem }o..o{ "any model" : "GFK (whitelist)"
    LikedItem }o..o{ "any model" : GFK
    FlaggedItem }o..o{ "any model" : GFK
    TaggedItem }o..o{ "any model" : GFK
    Comment }o..o{ "any model" : GFK
    Point }o..o{ "any model" : "GFK source"
```

## core

### `core_user`
| field | type | notes |
|---|---|---|
| id | BigAuto | pk |
| username, email | char | unique |
| password, first_name, last_name | char | |
| is_superuser, is_staff, is_active | bool | is_active=False = soft-deleted |
| last_login, date_joined, modified_at | dt | |
| groups, user_permissions | M2M | auth |

### `core_studentprofile`
| field | type | notes |
|---|---|---|
| user | 1:1 → User | `student_profile` |
| first_name, last_name, university | char | |
| program | FK → Program | `students` |
| show_feedback_immediately | bool | instant vs results-at-end |
| practice_question_count | small int | session size pref |
| phone | char | E.164 |
| date_of_birth, bio, avatar | — | optional |
| deleted_at | dt? | soft-delete marker |
| registration_date, last_active | dt | |

### `core_notification`
| field | type | notes |
|---|---|---|
| user | FK → User | `notifications` |
| type | choices | event kind |
| message, link | text/char? | link is ad-hoc URL string |
| is_read, read_at | bool/dt? | |

## taxonomy

### `taxonomy_field` → `taxonomy_program`
- **Field**: name*, slug*, description
- **Program**: field FK (`programs`), name*, code*, slug*, description, is_active

### `taxonomy_subject`
- name*, slug*, code*, is_core, weight, description?
- **M2M `programs`** — a subject serves many programs
- **M2M `prerequisites`** — self-referential

### `taxonomy_chapter`
- subject FK (`chapters`), title, slug, chapter_number, content, video_url,
  learning_objectives, estimated_duration_hours, weight
- **unique**: (subject, chapter_number), (subject, slug)

### `taxonomy_topic`
- chapter FK (`topics`), name, slug, order, description
- **unique**: (chapter, name), (chapter, slug)

## questions

### `questions_questionstem`
- title, content, created_by → User — shared context for question groups (passages/cases)

### `questions_question`
- question_type choices, stem FK?, chapter FK, topic FK?
- text, explanation, marks, difficulty choices + difficulty_score float? (IRT hook)
- status choices (draft→review→published pipeline)
- **supersedes** self-FK — edits fork a new row, keeping attempt history stable
- indexes: (chapter,status) (topic,status) (status,difficulty)

### `questions_answeroption`
- question FK (`options`), text, is_correct, position, shuffle

### `questions_questionreview`
- question FK, step choices (2-gate workflow), reviewer FK, decision, comment
- idx (question, step)

## progress

### `progress_chapterprogress`
- user FK, chapter FK, completion_percentage, start/completion_date, last_accessed
- **unique (user, chapter)**

### `progress_questionattempt`
- user FK, question FK, selected_answer FK?, is_correct, source choices,
  answered_at, time_taken
- idx (user, question); **no session grouping — attempts are loose rows**

### `progress_skillmastery`
- user FK, topic FK, level choices (not_started→mastered), mastery_points,
  questions_attempted/correct, last_reviewed_at
- **unique (user, topic)**

### `progress_reviewcard` / `progress_reviewlog`
- ReviewCard: user+question uniq, due_at, interval_days, ease_factor, reps, lapses (FSRS-style)
- ReviewLog: card FK, rating, is_correct, selected_option?, time_taken?, source

### `progress_studygoal`
- 1:1 user, daily_question_target, is_active

## gamification

- **Badge**: name*, icon, active, created_by
- **UserBadge**: user+badge uniq, awarded_at, active
- **Point**: user, value, reason, type choices, GFK `source` — immutable ledger,
  idx (user, created_at)
- **Leaderboard**: user, period choices, period_key, total_points —
  materialized aggregate, uniq (user,period,period_key), idx (period,period_key,-total_points)
- **Streak**: 1:1 user, current/longest counts, last_active_date

## engagement

All generic: `content_type` + `object_id` (+ GenericForeignKey).

- **Tag / TaggedItem**: label*, slug*; uniq (tag, ct, oid)
- **LikedItem**: uniq (user, ct, oid) — approval signal
- **UserNote**: user + (question XOR topic) + body — clean() enforces XOR
- **FlaggedItem**: uniq (user,ct,oid), reason, status, resolved_at/by — moderation
- **BookmarkedItem**: uniq (user, ct, oid) — personal retrieval queue
- **Comment**: self-FK parent (one-level replies), is_deleted soft-delete

## study_materials

- **StudyMaterial**: title, description, material_type, chapter FK, file,
  created_by, is_active
