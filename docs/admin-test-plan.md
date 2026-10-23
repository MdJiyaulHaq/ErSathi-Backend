# Admin Panel — Verification Test Plan

Coverage matrix: roles × surfaces. Roles = anonymous, Contributor,
Content Manager, Administrator (superuser).

## 1. Access control (per role)

| Surface | Anon | Contributor | CM | Admin |
|---|---|---|---|---|
| `/admin/` login | denied | ok | ok | ok |
| Questions list | — | own only | all | all |
| Question change | — | own drafts only | all | all |
| Question submit/approve/reject | — | own draft submit | all | all |
| Taxonomy/Exams/Materials | — | read-only | rw | all |
| Progress/Gamification | — | none | read | all |
| Engagement (flags/comments/…)| — | none | none | all |
| Accounts (Users/Groups/RoleApps)| — | none | none | all |
| Role decisions | — | none | none | all |
| Computed tables (attempts, points…) | — | none | read | read+add-off |

## 2. Workflow tests

- Question: draft → Submit → Approve / Reject (reason required)
- RoleApplication: pending → Approve (role granted) / Reject (note required)
- FlaggedItem: open → Review → Resolve / Dismiss — stamping verified
- Comment: Hide / Restore; StudyMaterial: Activate / Deactivate
- Every action opens the confirm dialog; reject actions require reason

## 3. UI checks

- Sidebar groups: Content bank / Exams / Progress / Gamification /
  Engagement / Accounts — each renders only for permitted models
- No duplicate nav entries (`show_all_applications` off)
- Chips equal width, modal on row + detail actions
- Filters/search/read-only computed fields consistent

## 4. Security checks

- Direct-URL access to action endpoints without permission → blocked
  (verified per-role via mutation matrix: roleapp-approve,
  flag-resolve, comment-hide, q-approve-other)
- Referer redirect same-host only
- status fields read-only on changeforms (no stamping bypass)
- UUID PKs on externally-addressable models (no IDOR enumeration)

## 5. Consistency checks

- Pagination uniform across changelists (framework default 100)
- Oldest-first ordering on queues, newest-first on logs

## Known limitation

- `FlaggedItem.object_id` is `PositiveIntegerField` — UUID-keyed models
  (Comment, Like, Bookmark, Note, User, RoleApplication) can't be
  flagged. A schema change (char/UUID-flexible object_id) is needed
  before comment flagging works end-to-end.
