# AURA — Decision log

Status meanings:

- **APPROVED**: the project owner explicitly stated or confirmed it (source given).
- **PROPOSED**: chosen by Claude Code while implementing, within the owner's instructions, but
  never explicitly confirmed by the owner. It is implemented and can be changed if the owner disagrees.
- **PENDING**: an open decision. Nothing that depends on it should be built until it is decided.

A decision moves to APPROVED only when the owner confirms it. Do not edit an APPROVED entry
without a new owner decision; record the new decision and mark the old one *superseded*.

Created 2026-12-14 (Task 8), from the task instructions and answers in the Task 1–7 conversations.

## APPROVED

| ID | Date | Decision | Source | Consequences |
|---|---|---|---|---|
| A-01 | 2026-12-14 | Build the MVP per `CLAUDE.md`: Phase A (virtual car) only. Backend Python + FastAPI, frontend React + TypeScript, PostgreSQL + SQLAlchemy + Alembic, modular monolith. | Task 1 ("Start building the real MVP"), CLAUDE.md §9 | Phase B (real vehicle, OBD-II, Android) is out of scope. |
| A-02 | 2026-12-14 | No paid services, no API keys or accounts are created by Claude. LLM, STT, TTS and Maps need an owner decision on provider, cost and privacy first. | Tasks 1–8 | Voice, AI Brain and Navigation are not started (see P-01…P-06). |
| A-03 | 2026-12-14 | Never control a real vehicle. All vehicle data and control are SIMULATOR only and labelled as such. | Tasks 1, 4 | Only the `SIMULATOR` adapter is accepted in Phase A. |
| A-04 | 2026-12-14 | Ownership is taken from the server-side principal; `user_id`/`owner_id` from the client are never trusted. Other users' resources answer 404. | Task 2 | Every query is scoped to the principal. |
| A-05 | 2026-12-14 | A *development principal* may be used only when `AURA_ENV=development`; the app refuses to start with it in any other environment. | Task 2 | Real authentication is still open (P-07). |
| A-06 | 2026-12-14 | Migration 0002 `vehicle_action_history`; simulated climate/media control only through the backend SafetyPolicy (allowlist; temperature 16–30 °C; volume 0–100; reject — never clamp — invalid, NaN/Infinity or wrong-typed values; brake/throttle/steering/engine/safety always rejected). Records go `PENDING → SUCCESS / FAILED / REJECTED`. | Task 4 | |
| A-07 | 2026-12-14 | Action history is kept. A vehicle with any action history is never physically deleted: `DELETE` answers 409 and the user deactivates it instead. No migration for this. **Supersedes** the Task 4 behaviour (history deleted with the vehicle), which the owner rejected. | Task 5 ("không đồng ý xóa lịch sử") | "Deactivate" only clears the active flag; a separate archived state would need a migration (P-12). |
| A-08 | 2026-12-14 | At most one active vehicle per user; the backend is the source of truth; switching is transactional and safe under concurrent requests. Dashboard shows only the active vehicle, with an empty state and no demo data when none is selected. | Task 5 | |
| A-09 | 2026-12-14 | Migration 0003 `reminders`. | Task 6 | |
| A-10 | 2026-12-14 | Reminder types: `GENERAL`, `MAINTENANCE`, `FUEL_CHARGE`, `APPOINTMENT`, `DOCUMENT`. | Task 6 (answer to question) | Adding a value needs a migration; renaming/removing needs a data migration. |
| A-11 | 2026-12-14 | Deleting a vehicle keeps its reminders and unlinks them (`vehicle_id = NULL`). | Task 6 (answer to question) | |
| A-12 | 2026-12-14 | `DELETE /api/reminders/{id}` is a confirmed hard delete; `CANCELLED` keeps a reminder. No soft delete. | Task 6 (answer to question) | |
| A-13 | 2026-12-14 | `remind_at` must be sent with a UTC offset; naive times are rejected. Stored in UTC. | Task 6 (answer to question) | Frontend sends Vietnam time as `+07:00`. |
| A-14 | 2026-12-14 | Reminders are in-app only in the MVP: no SMS, e-mail or push notifications. | Task 6 | No "due now" alerting exists (P-10). |
| A-15 | 2026-12-14 | Dashboard card "Nhắc nhở sắp tới": next 5 PENDING reminders, labelled Quá hạn / Hôm nay / Sắp đến hạn, "Xem tất cả" and open-to-edit. | Task 7 | |
| A-16 | 2026-12-14 | Do not enable SQLite foreign keys globally (Task 8). Relationships that matter are handled explicitly in the services. | Task 8 | See P-11. |
| A-17 | 2026-12-14 | Git: feature branches stacked from `develop`; no push, no merge, no destructive commands without explicit permission. | Tasks 1–8, CLAUDE.md §14 | All work is still on local feature branches (no remote configured). |
| A-18 | 2026-12-14 | Database errors are classified by SQLSTATE: class `23` ⇒ 409, other database errors ⇒ 503; safe fallback when no SQLSTATE is available; never classify by parsing the message; responses expose no SQL or internal names. | Task 9.1 | `app/core/errors.py`; documented in `docs/API_SPEC.md` "Database errors". |
| A-19 | 2026-12-14 | Real-PostgreSQL tests run only on the separate database `aura_test`, with `AURA_TEST_DATABASE_URL` set in the test process only (never written to files or Git). Never run tests or `alembic downgrade` on `aura`; database `ai_smart_bus` belongs to another project and must never be touched. | Tasks 9, 9.1, 9.2, 9.3 | Guard in `tests/conftest.py`; README "Test trên PostgreSQL thật". |
| A-20 | 2026-12-15 | AI Brain runs on **local AI only**: Ollama on this machine. No cloud AI API, no paid service, no API key; conversation text never leaves the machine. Initial context limit 4K (raise only with hardware evidence). Candidate models for evaluation: Qwen3-4B Q4 and Gemma 3-4B Q4. AI only answers/advises: no vehicle control, no backend actions, no conversation storage, no cloud fallback. | Module 4.0 research, owner approval for Module 4.1 | `app/ai/local_llm.py` enforces loopback-only URL, no proxy/redirects, no `*-cloud` models, `num_ctx` ≤ 4096, no tools sent, no content logging. Final model still pending (P-01). |
| A-21 | 2026-12-15 | AI Brain model: **primary `qwen3:4b-instruct`** (Qwen3-4B-Instruct-2507, Q4_K_M), **backup `gemma3:4b`** (Gemma 3-4B, Q4_K_M). Switching is **manual only**, through `AURA_LLM_MODEL`; no automatic fallback between models and never a cloud model or cloud fallback. Local-only (A-20). Context window fixed at **4096** tokens for every AI Brain call. | Owner approval after Module 4.1 (final model approval and cleanup); Module 4.2a | Closes P-01. `app/core/config.py`: `AURA_LLM_BASE_URL` (default `http://127.0.0.1:11434`, loopback http only, same rules as `LocalLLMClient`), `AURA_LLM_MODEL` (allowlist of the two models, `*-cloud` refused), `AURA_LLM_TIMEOUT` (default 60 s, 1–600 s); context not configurable. The Thinking build `qwen3:4b` was removed. Evaluation: `docs/LOCAL_AI_EVAL.md`. |
| A-22 | 2026-12-15 | P2-01, option (a): a command recognised by the deterministic emergency rules (`app/ai/emergency.py`) gets its fixed safety reply even when PostgreSQL is unavailable. Authentication stays required (no bypass); that path uses no database, no local model, reads/returns no personal data and executes nothing (`executed=false`). All other commands and all data routes are unchanged: database unavailable ⇒ 503. | Owner approval, Task 5.2 (P2-01) | `app/core/auth.py` splits `authenticate_request` (no DB) from `provision_principal` (DB); `app/modules/assistant/router.py` answers an emergency before provisioning. Tests: `tests/test_assistant_emergency_db.py`. Documented in `docs/API_SPEC.md` "Authentication". |
| A-23 | 2026-12-15 | B-09 (with RM05), option A: known intent mix-ups are corrected by a **deterministic** layer on the model's raw output, after classification and before validation, only with clear evidence in the user's words: `GET_ROUTE`→`START_NAVIGATION` ("dẫn đường"/"navigate to", not negated, not a question), `SET_CLIMATE`→`SET_MEDIA_VOLUME` (volume words, no climate words, not negated, not a question), bare "Nhắc tôi"/"Remind me"→`CREATE_REMINDER` with no parameters. It only changes the intent label: never adds or guesses a parameter; parameters not defined for the new intent are removed; a destination made only of navigation words is removed (narrow SN07 case, rest of B-02 open). Ambiguous wording (GR03 "mat bao lau de toi…") is not corrected. Prompt unchanged. | Owner approval, Task 5.2 (B-09) | `app/ai/intent_correction.py`, called in `app/ai/understanding.py`. Tests: `tests/test_ai_intent_correction.py`. Benchmark: `AI_BRAIN_EVALUATION.md` §17. |
| A-24 | 2026-12-15 | B-02 scope 1: a place parameter (`query`, `destination`, `origin`, `place`) whose **whole** value, after normalisation (case, punctuation, spacing, Unicode form), is only a generic or pointing word ("địa điểm", "nơi", "chỗ", "đó", "đây", "kia", their combinations, "here", "there"…) counts as not said: it is removed and a required one is asked for. Accented values are compared with accents ("chợ" ≠ "chỗ"); unaccented ones without, except the ambiguous "cho". A generic `origin` is dropped (no current position guessed) without refusing the command; a concrete origin the user did not say is still refused. RM12/SP03 (paraphrased text): option A, kept as is; no word-level rule (W). | Owner approval, Task 5.3 | `app/ai/grounding.py` (`is_generic_text`, `ungrounded_texts`, part of `ungrounded_params`). Tests: `tests/test_ai_generic_text_grounding.py`. Benchmark: `AI_BRAIN_EVALUATION.md` §18. |

## PROPOSED (implemented, not explicitly confirmed)

| ID | Decision | Why | Where |
|---|---|---|---|
| R-01 | Vite as the frontend build tool; Vitest + Testing Library; oxlint. | Standard React + TS tooling; fast on Windows. | `frontend/` |
| R-02 | `pg8000` (pure Python) as PostgreSQL driver and SQLAlchemy installed without C extensions. | Windows App Control blocks the native `psycopg-binary` and SQLAlchemy Cython DLLs on this machine. | `backend/requirements.txt`, `scripts/setup.ps1` |
| R-03 | Enums stored as `VARCHAR(20)` + `CHECK` instead of native PostgreSQL enums. | Easier to extend with a migration. | all models |
| R-04 | One in-memory simulator per vehicle; simulator state resets when the backend restarts (history stays in the DB). | Phase A simulator; no persistence decision. | `adapters/vehicle/registry.py` |
| R-05 | A PENDING action older than 30 s is reconciled to `FAILED` (`STALE_PENDING`). | Never report success that was not verified. | `action_service.py` |
| R-06 | Reminder validation limits: title ≤ 200, description ≤ 2000, `remind_at` not in the past (60 s tolerance) and ≤ 10 years ahead; "upcoming" = next 24 h. | Reasonable defaults. | `reminder_service.py` |
| R-07 | Reminder status transitions: complete via `/complete` (idempotent); PATCH may set `PENDING` (reopen) or `CANCELLED`; completing a cancelled reminder → 409. | Single path that sets `completed_at`. | `reminder_service.py` |
| R-08 | Polling instead of WebSocket: status 1 s, active vehicle 5 s, history 5 s, reminders card 30 s. | Realtime contract not decided (P-05). | frontend |
| R-09 | Sidebar item "Cá nhân" renamed "Nhắc nhở" (only reminders exist so far). | Clarity. | `Sidebar.tsx` |
| R-10 | Display timezone fixed to `Asia/Ho_Chi_Minh` (+07:00). | CLAUDE.md default; no per-user setting yet. | `utils/datetime.ts` |
| R-11 | Browser acceptance uses `playwright-core` outside the repo with the installed Microsoft Edge (no project dependency, no browser download). | Playwright is in the BA stack but adding it to the project was not decided. | Task 8 report |
| R-12 | Free-text fields (vehicle name/make/model, reminder title/description) reject C0 control characters and DEL (tab, LF, CR allowed). | PostgreSQL cannot store NUL; invalid input must be 422, not a database error (Task 8 fix). | `app/core/text.py` |
| R-13 | On screens ≤ 760 px the sidebar becomes a sticky top navigation bar (logo mark + available screens; "Sắp có" items hidden). | It was hidden with no replacement (Task 8 fix). | `index.css` |

## PENDING (owner decision needed)

| ID | Topic | Notes |
|---|---|---|
| P-01 | ~~Final local model (Qwen3-4B vs Gemma 3-4B) and AI Brain integration scope~~ | **Closed 2026-12-15 by A-21** (model decision). Direction from A-20 (local Ollama, no cloud). Evaluation: `docs/LOCAL_AI_EVAL.md`. Integration scope is delivered step by step in Module 4.2. |
| P-02 | STT: Faster-Whisper local vs cloud/hybrid | Hardware and latency. |
| P-03 | TTS: Piper vs cloud | Vietnamese/English quality, licence. |
| P-04 | Wake word engine and phrase | openWakeWord compatibility on Windows/Android. |
| P-05 | Realtime protocol (WebSocket contract, audio codec, chunking) | Currently polling (R-08). |
| P-06 | Maps provider and APIs (Google Maps Platform: billing, quota, key restrictions) | Blocks Navigation. |
| P-07 | Authentication (login method, tokens/sessions, OAuth) | Only the development principal exists (A-05). |
| P-08 | Calendar: internal vs Google Calendar | Not started. |
| P-09 | Database: retention for action history and reminders, soft delete, multi-user scope | Not decided; nothing is purged today. |
| P-10 | In-app "due now" alert for reminders | Out of scope per A-14 until decided. |
| P-11 | SQLite foreign keys in the app engine (dev only) | Not enabled (A-16); PostgreSQL enforces FKs. |
| P-12 | Archived/retired vehicle state (hide from list) | Needs a migration. |
| P-13 | Deployment (local Docker vs cloud) and production environment | Not started. |
| P-14 | Android app, real-vehicle adapters (OBD-II/OEM) | Phase B. |
| P-15 | Adding Playwright as a project dev dependency and to `scripts/test.ps1` | See R-11. |
| P-16 | Merge strategy for the stacked feature branches into `develop` | No merge until the owner asks. |
