# AURA — Project Pause Status

> Ngày tạm dừng: 2026-12-15. Tài liệu ghi lại trạng thái tại thời điểm tạm dừng dự án; không có task nào đang chạy dở.
>
> **Project root:** `C:\Users\ASUS\OneDrive\Desktop\Car Assistant`
>
> Cập nhật 2026-12-15 khi tiếp tục dự án: đã đối chiếu lại git, remote và thư mục `UI/`; đính chính các mục A, C, E, F và bổ sung mục G (rủi ro).

## A. Trạng thái tổng thể

| Mục | Giá trị |
|---|---|
| Task gần nhất | **Task 5.1.1 — B-04 Final Verification & Acceptance: COMPLETE** |
| Branch | `feature/fix-ai-b04-grounding-order` |
| Commit nghiệm thu mới nhất | `42e416f` — `fix(ai): resolve B-04 conflict clarification` |
| Đồng bộ GitHub | Local = `origin/feature/fix-ai-b04-grounding-order` (0 ahead / 0 behind) |
| Merge | Chưa merge vào `develop`/`main` (chờ chủ dự án review); `develop` và `main` đang chậm 46 commit so với `42e416f` |
| Branch trên GitHub | Chỉ có **một** branch: `feature/fix-ai-b04-grounding-order` (xác minh bằng `git ls-remote --heads origin`) |
| `main` / `develop` | **Chưa được push lên GitHub** — chỉ tồn tại ở máy local |
| PostgreSQL acceptance | PASS trên `aura_acceptance_test` (PG 18.6): migration `upgrade → downgrade base → upgrade`, `alembic current = 0003 (head)`, CRUD xe/hành động/nhắc nhở, dữ liệu còn sau khi restart backend |
| Pytest | 1430/1430 passed, 0 failed, 0 skipped (chạy kèm PostgreSQL test DB) |
| Ruff | `ruff check` PASS; `ruff format --check` PASS (89 files) |
| `executed=true` của trợ lý AI | 0 trong mọi benchmark và kiểm thử HTTP |

Benchmark AI (Qwen `qwen3:4b-instruct` local qua Ollama, temp 0, seed 42) ở commit `42e416f`:
- Main accuracy: 114/127; false rejection 2/110 (VS10, MV11).
- Boolean regression: 23/26.
- B-07 answer safety (38 mẫu) và emergency (56 mẫu): không đổi so với Task 4.6.
- Guard: 25/26 (còn G13, GA05).

Database `aura_acceptance_test` được **giữ lại** cùng dữ liệu nghiệm thu (1 user, 1 xe SIMULATOR, 3 bản ghi lịch sử hành động, 1 nhắc nhở). Các database `aura`, `aura_test`, `ai_smart_bus` không bị kết nối hay thay đổi.

## B. Những phần đã hoàn thành (đã có code và test tự động)

- Backend FastAPI (Modular Monolith, Alembic head `0003`).
- Frontend React + TypeScript.
- PostgreSQL (SQLAlchemy + pg8000).
- Dashboard / Cockpit.
- Vehicle Simulator (nhãn `SIMULATOR`, xác thực tham số, action history).
- Local AI Brain với Ollama (structured output, validation, grounding, conflict clarification).
- Vietnamese Assistant (`/api/assistant/command`, AI không thực thi hành động: `executed=false`).
- STT (đã có pipeline và test tự động; **chưa** kiểm thử microphone thực tế — xem mục C).
- Local TTS (đã có pipeline và test tự động; **chưa** kiểm thử nghe thực tế — xem mục C).
- Reminders.
- Action History.
- AI Safety Guard (bao gồm emergency deterministic safety, Level 4 bị từ chối).

## C. Những phần còn tồn tại (CHƯA hoàn thành)

| Mục | Mô tả ngắn |
|---|---|
| B-09 | Nhầm intent: câu không dấu (GR03, MV10 → SET_CLIMATE), START_NAVIGATION ↔ GET_ROUTE (SN07, SN11) |
| RM05 | "Nhắc tôi" → GENERAL_QUESTION thay vì hỏi lại CREATE_REMINDER (P3-06; câu trả lời vẫn hỏi lại) |
| P2-01 | Khi DB mất kết nối, `/api/assistant/command` trả 503 cho mọi câu, kể cả câu khẩn cấp; cần chủ dự án quyết định |
| G13 | Mẫu guard benchmark còn sai |
| GA05 | Mẫu guard benchmark còn sai |
| Direction ambiguity | Câu "lên/xuống N" (ví dụ "tăng lên 20") có hai cách hiểu: đặt mức N hay tăng thêm N |
| SAVE_FAVORITE_PLACE `label` | Tham số `label` chưa được grounding với câu lệnh |
| Microphone & TTS thực tế | Chưa kiểm thử thủ công với micro và loa thật |
| UI/UX upgrade | Chưa bắt đầu; thư mục `UI/` chỉ chứa một file rỗng `UI/hoc/HỌC UI` (0 byte), chưa có code hoặc thiết kế |
| Windows packaging | Chưa bắt đầu |

## D. Task tiếp theo (đề xuất, CHƯA bắt đầu)

1. **Task 5.2 — MVP Hardening & Final Safety.**
2. **Task UI-01 — UI/UX Upgrade.**
3. **Task 6 — End-to-end acceptance.**
4. **Task 7 — Windows packaging.**

Mọi task trên đều cần chủ dự án duyệt trước khi bắt đầu.

## E. File chưa commit cần giữ nguyên

- `UI/` — untracked; chỉ có file rỗng `UI/hoc/HỌC UI`, chưa có code hoặc thiết kế UI.
- `docs/benchmarks/ai-brain-eval-accuracy-2026-12-15-4.2h-prompt.json` — benchmark 4.2h (untracked, không commit).
- `docs/PROJECT_PAUSE_STATUS.md` — tài liệu này; được commit trên branch `docs/update-project-pause-status` sau khi chủ dự án đồng ý.

## F. Khi tiếp tục dự án

```powershell
cd "C:\Users\ASUS\OneDrive\Desktop\Car Assistant"
git status
git branch --show-current          # feature/fix-ai-b04-grounding-order
git fetch origin
git status -sb                     # kiểm tra ahead/behind
# Kiểm tra Ollama và model
ollama list                        # cần qwen3:4b-instruct
# Kiểm tra migration
Push-Location .\backend; & .\.venv\Scripts\python.exe -m alembic current; Pop-Location   # 0003 (head)
# Chạy ứng dụng
.\scripts\dev-backend.ps1
.\scripts\dev-frontend.ps1
# Chạy toàn bộ kiểm thử
.\scripts\test.ps1
```

Lưu ý: kiểm tra cổng 8000 trước khi chạy backend (một dự án khác trên máy cũng dùng cổng 8000).

## G. Rủi ro đã ghi nhận

| Rủi ro | Mô tả | Hướng xử lý (chưa thực hiện, cần chủ dự án duyệt) |
|---|---|---|
| Không có bản sao `main`/`develop` trên GitHub | `main` và `develop` chỉ tồn tại local; GitHub chỉ lưu `feature/fix-ai-b04-grounding-order`. Hỏng máy hoặc mất thư mục sẽ mất hai branch này | Push `main`/`develop` sau khi review |
| Repository nằm trong OneDrive | OneDrive đồng bộ cả `.git` và `backend\.venv` (cùng `node_modules` nếu có): có thể khóa file khi git/pip/npm ghi, gây xung đột đồng bộ, hỏng object git hoặc tốn dung lượng/băng thông | Cân nhắc chuyển repo ra ngoài OneDrive (ví dụ `C:\dev\...`) hoặc loại trừ thư mục khỏi đồng bộ; GitHub là nơi sao lưu chính |
