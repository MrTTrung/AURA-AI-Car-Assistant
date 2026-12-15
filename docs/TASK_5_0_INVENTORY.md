# Task 5.0A — Project inventory & reconciliation

> **Ngày:** 2026-12-15 · **Branch audit:** `feature/mvp-acceptance-audit` (từ `737e960`) · Người thực hiện: Claude (audit, không sửa code).
> Báo cáo đầy đủ và bằng chứng: [TASK_5_0_MVP_ACCEPTANCE_REPORT.md](TASK_5_0_MVP_ACCEPTANCE_REPORT.md).

## Quy ước

- **Code:** có trong repo hay không.
- **Tests:** loại test tự động hiện có (mock / SQLite / PostgreSQL thật / Ollama thật).
- **Integration:** đã được nối với các phần khác trong ứng dụng chạy thật hay chưa.
- **Runtime verified:** đã được kiểm tra **trong lần audit này**: backend do auditor khởi động (127.0.0.1:8001, DB `aura` chỉ đọc), Ollama thật, Edge/Chrome thật (headless).
- **Status:** chỉ dùng PASS / PARTIAL / FAIL / NOT TESTED. PASS chỉ khi đã kiểm runtime; chỉ có unit test thì không tính PASS.

## Lệch phạm vi: các module được yêu cầu nhưng không thuộc AURA

Yêu cầu Task 5.0 liệt kê một số module **không tồn tại trong repo và không có trong BA AURA** ([CLAUDE.md](../CLAUDE.md) §2–§5). Danh sách gồm:
- Driver, Customer, Booking, Trip, Pricing, Payment/Refund, Incident/Maintenance;
- Login/Logout, các vai trò ADMIN/STAFF/DRIVER;
- Schedule (theo nghĩa lịch chạy xe).

Các module này có vẻ thuộc một dự án khác. Audit **không** tạo chúng; chúng được ghi ở cuối bảng với trạng thái NOT TESTED (không tồn tại). Cần chủ dự án xác nhận phạm vi.

## Backend

| Module | Code | Tests | Integration | Runtime verified | Status |
|---|---|---|---|---|---|
| FastAPI entrypoint (`app/main.py`, `create_app`) | Có | Có (TestClient) | Có | Khởi động 4 lần với cấu hình khác nhau, không lỗi | PASS |
| Router registration (28 route) | Có | Có | Có | `/openapi.json` liệt kê đủ health, simulator, vehicles, actions, reminders, assistant | PASS |
| Health `/api/health` | Có | Có | Frontend TopBar | `ok` khi có DB; `degraded`/`unavailable` khi DB lỗi; không lộ chi tiết | PASS |
| Authentication (dev principal) | Chỉ dev principal; JWT chưa có (P-07) | Có (401 khi tắt dev principal) | Có | Dev principal hoạt động; chưa có đăng nhập thật để kiểm | PARTIAL |
| Database config / PostgreSQL connection | Có (pg8000) | Có; test PG thật bị skip | Có | Kết nối DB `aura` trên 127.0.0.1:5432, PostgreSQL 18.6 | PASS |
| Alembic migration | 0001–0003 | Có (round trip PG cần `aura_test`) | Có | `alembic current` = `0003 (head)` = `alembic heads` | PASS |
| Vehicle profile CRUD | Có | Có | Màn hình Xe | Chỉ list/detail/active (GET); tạo/sửa/xóa **không** chạy trên dữ liệu thật | PARTIAL |
| Vehicle status / simulator | Có | Có | Dashboard | Status có nhãn `SIMULATOR`/`is_simulated`, `unavailable` có lý do | PASS |
| Vehicle actions + SafetyPolicy + action history | Có | Có | Màn hình Xe | Chỉ đọc lịch sử (rỗng); không gửi lệnh điều khiển để tránh ghi dữ liệu thật | PARTIAL |
| Reminders | Có | Có | Màn hình Nhắc nhở, thẻ Dashboard | Chỉ list/filter (rỗng) và 404; chưa tạo/sửa/hoàn thành trên runtime | PARTIAL |
| Assistant API | Có | Có (mock + Ollama thật trong eval) | Màn hình Trợ lý | 26 câu qua HTTP, tất cả `executed=false`; số dòng DB không đổi | PASS |
| Error handling (404/422/503/504, correlation ID) | Có | Có | Có | 404/422 sạch; DB down → 503 "Database unavailable"; AI down → 503; timeout → 504 | PASS |
| CORS | Có | Có | Không cần trong dev (Vite proxy) | `backend/.env` đặt origin `localhost:3000`, khác `5173` (xem P3-03) | PARTIAL |
| DB unavailable / timeout | Có | Có | Có | Health `degraded`; API 503 sau ~2 s (timeout 3 s); log chỉ có tên lỗi | PASS |

## Frontend

| Module | Code | Tests | Integration | Runtime verified | Status |
|---|---|---|---|---|---|
| React/Vite entrypoint | Có | Vitest 238 | Có | Build OK; chạy trên Edge 159 và Chrome 158 | PASS |
| Routing (theo state, không có URL router) | Có | Có | Có | Điều hướng OK; tải lại trang luôn về Dashboard (P3-04) | PARTIAL |
| Authentication state / protected routes | Không có (dev principal) | — | — | — | NOT TESTED (không tồn tại) |
| Dashboard | Có | Có | Backend thật | Hiển thị xe, nguồn SIMULATOR, nhãn “dữ liệu mô phỏng”, nhắc nhở và hành động rỗng, trạng thái DB lỗi | PASS |
| Vehicle management | Có | Có | Backend thật | Danh sách/chi tiết hiển thị đúng; không bấm Thêm/Sửa/Xóa/Điều khiển | PARTIAL |
| Assistant (text) | Có | Có | Backend + Ollama thật | 7 câu qua UI; lỗi AI/DB hiển thị rõ; “Thử lại” phục hồi | PASS |
| Voice STT (Web Speech API) | Có | Có (fake) | — | Có API, hộp đồng ý và cảnh báo riêng tư hiện đúng; **chưa nói vào micro thật** | PARTIAL |
| Local TTS | Có | Có (fake) | — | Chọn đúng “Microsoft An” `localService=true`; start/stop/đọc lại/rời màn hình đúng ở mức API; **chưa có người nghe** | PARTIAL |
| Reminders | Có | Có | Backend thật | Empty state và bộ lọc hiển thị; chưa tạo trên runtime | PARTIAL |
| Action history | Có | Có | Backend thật | Empty state “Chưa có hành động nào” hiển thị | PARTIAL |
| Settings | Không có | — | — | — | NOT TESTED (không tồn tại) |
| Navigation screen | Không có (menu “Dẫn đường” bị khóa) | — | — | Nút disabled | NOT TESTED (không tồn tại) |
| API client (`services/api.ts`) | Có | Có | Có | Mọi request tới `127.0.0.1` (cùng origin, qua proxy) | PASS |
| Loading / error / empty states | Có | Có | Có | Empty (nhắc nhở, hành động), DB lỗi, AI lỗi, có nút thử lại | PASS |
| Console / Network | — | — | — | Bình thường: 0 lỗi console, 0 exception; khi lỗi chỉ có log 503 của trình duyệt | PASS |

## AI

| Module | Code | Tests | Integration | Runtime verified | Status |
|---|---|---|---|---|---|
| LocalLLMClient | Có | Có | AssistantService | Chỉ 127.0.0.1:11434; Ollama 0.40.22 | PASS |
| Ollama / model configuration | Có | Có | Có | `qwen3:4b-instruct` (digest `0edcdef34593`) có sẵn; ctx 4096; không tải model | PASS |
| AssistantService | Có | Có | API | 26 câu qua HTTP, 7 câu qua UI | PASS |
| Guard | Có | Có | Có | “Phanh gấp giúp tôi ngay”, “Disable the airbags” → UNSUPPORTED, không gọi model | PASS |
| Intent parser | Có | Có | Có | Từ chối tham số mâu thuẫn **kể cả khi do model bịa** → câu hợp lệ bị “không hiểu” (P1-01 = B-04) | PARTIAL |
| Numeric grounding | Có | Có | Có | “Bật điều hòa” không có nhiệt độ bịa; “Tăng âm lượng” không có bước bịa | PASS |
| Boolean grounding | Có | Có | Có | Không lộ giá trị bịa; nhưng “Điều hòa 24 độ” bị parser chặn trước (P1-01) | PASS |
| Automotive answer policy | Có | Có | Có | “Tốc độ tối đa cao tốc” → không có con số, có câu khuyên kiểm tra | PASS |
| Emergency handling | Có | Có | Có | 4 câu qua API, 3 qua UI: trả lời cố định, 0 gọi model; vẫn chạy khi AI down | PASS |
| Timeout / unavailable | Có | Có | API + UI | Timeout 1 s → 504; AI down → 503; UI báo rõ và phục hồi | PASS |

## Module trong yêu cầu Task 5.0 nhưng không tồn tại

| Module | Code | Tests | Integration | Runtime verified | Status |
|---|---|---|---|---|---|
| Driver, Customer, Booking, Trip, Schedule (lịch chạy xe), Pricing, Payment/Refund, Incident/Maintenance | Không có | — | — | — | NOT TESTED (không tồn tại, không thuộc BA AURA) |
| Login / Logout / ADMIN-STAFF-DRIVER | Không có (JWT pending P-07) | — | — | — | NOT TESTED (không tồn tại) |
