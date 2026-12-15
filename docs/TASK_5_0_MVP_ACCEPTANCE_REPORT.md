# Task 5.0 — AURA full system integration & MVP acceptance (audit)

> **Ngày:** 2026-12-15 · **Người thực hiện:** Claude (audit, không sửa code) · **Kết luận:** **PARTIAL** — chưa đạt MVP READY (xem §14).
> Bảng inventory: [TASK_5_0_INVENTORY.md](TASK_5_0_INVENTORY.md) · Hướng dẫn chạy: [WINDOWS_MVP_SETUP.md](WINDOWS_MVP_SETUP.md).

## 1. Git baseline

- Git root `C:/Car Assistant`, không có remote, không có stash, một worktree.
- Branch lúc bắt đầu: `feature/ai-emergency-safety`, HEAD `737e960 feat(ai): add deterministic emergency vehicle safety`.
- Working tree sạch, trừ file untracked có chủ đích `docs/benchmarks/ai-brain-eval-accuracy-2026-12-15-4.2h-prompt.json` (giữ nguyên).
- 22 branch cục bộ, **tất cả là tổ tiên của HEAD**: không có commit nào chưa được tích hợp vào HEAD.
- `main` và `develop` vẫn ở `f49d606`; HEAD đi trước 43 commit. Chưa merge gì vào `develop` hay `main`; quyết định merge thuộc về chủ dự án.

## 2. Branch và commit của audit

- Branch `feature/mvp-acceptance-audit`, tạo từ `737e960`.
- Chỉ thêm tài liệu và một file bằng chứng: `docs/TASK_5_0_INVENTORY.md`, `docs/WINDOWS_MVP_SETUP.md`, báo cáo này, `docs/benchmarks/task-5-0-ai-e2e-2026-12-15.json`.
- Không sửa code, không push, không merge.

## 3. Project inventory

Xem [TASK_5_0_INVENTORY.md](TASK_5_0_INVENTORY.md).

**Lệch phạm vi:** yêu cầu Task 5.0 liệt kê một số module không tồn tại trong repo và không có trong BA AURA:
- Driver, Customer, Booking, Trip, Schedule, Pricing, Payment/Refund, Incident/Maintenance;
- Login/Logout, các vai trò ADMIN/STAFF/DRIVER.

Audit không tạo các module này. Cần chủ dự án xác nhận chúng thuộc dự án nào.

## 4. Backend / Database

**Môi trường kiểm:**
- Backend do auditor khởi động (`uvicorn`, 127.0.0.1:8001) với `backend/.env`: DB `aura` @ 127.0.0.1:5432, PostgreSQL 18.6, `AURA_ENV=development`, dev principal bật.
- Backend của người dùng trên :8000 (PID 24756) **không bị đụng tới**; chỉ gọi `GET /api/health` một lần để kiểm tra lệnh trong tài liệu.
- Database `ai_smart_bus` không bị truy cập.

**Kết quả:**

| Kiểm tra | Kết quả |
|---|---|
| Khởi động | 4 cấu hình (bình thường, AI down, DB down, timeout 1 s) đều khởi động; không có lỗi startup |
| Health | `ok` / `database: ok`; khi DB down: `degraded` / `unavailable`, không lộ chi tiết |
| OpenAPI | `/openapi.json` có 28 route |
| Alembic | `current` = `heads` = `0003 (head)` |
| Schema / dữ liệu (chỉ đếm) | `users` 1, `vehicles` 1, `reminders` 0, `vehicle_action_history` 0, `alembic_version` 1 |
| API đọc | `GET /api/vehicles`, `/active`, `/{id}`, `/{id}/status`, `/{id}/actions`, `/api/reminders` (kể cả filter) → 200, dữ liệu khớp DB; status có `data_source: SIMULATOR`, `is_simulated: true`, trường không hỗ trợ là `available: false`, `reason: NOT_SUPPORTED` |
| Lỗi | UUID sai → 422; id không tồn tại → 404 `{"detail","correlation_id"}`; route lạ → 404 |
| DB unavailable | `/api/vehicles`, `/active`, `/reminders`, `/assistant/command` → 503 `"Database unavailable"` sau khoảng 2 s; log chỉ có `InterfaceError`, không có URL hay password |
| CORS | Origin lạ bị chặn (400). `backend/.env` chỉ cho `localhost:3000`, khác cổng frontend 5173 (P3-03). Không ảnh hưởng dev vì Vite proxy cùng origin |
| Authentication | Chỉ dev principal. Luồng 401 khi tắt dev principal được unit test bao phủ; chưa có đăng nhập thật để kiểm runtime |
| Rò rỉ trong log | 0 lần xuất hiện `pg8000`, `postgresql+`, `password` hay `Traceback` trong log của 4 backend |

**Không chạy, có chủ đích:**
- Không có thao tác ghi trên `aura`, vì DB chứa hồ sơ xe thật của người dùng (xem §13).
- Không chạy test PostgreSQL thật: các test này **downgrade migration** trên `aura_test`, trong khi Task 5.0 cấm chạy downgrade.

## 5. Frontend integration

**Môi trường:**
- Vite dev server của auditor trên 5174 (→ backend 8001), 5175 (→ backend AI down) và 5176 (→ backend DB down).
- Trình duyệt: Edge 159 và Chrome 158, headless, profile tạm, điều khiển qua DevTools Protocol.
- Script chỉ đọc và gõ câu hỏi cho Trợ lý; không bấm Thêm/Sửa/Xóa/Điều khiển.

| Màn hình | Request thật | UI | Trạng thái |
|---|---|---|---|
| Dashboard | `/api/health`, `/vehicles/active`, `/vehicles/{id}/status`, `/actions?limit=5`, `/reminders?status=PENDING` → 200 | Xe, số liệu, nhãn “SIMULATOR”, câu “Toàn bộ số liệu xe trên màn hình này là dữ liệu mô phỏng”; nhắc nhở và hành động hiển thị empty state | PASS |
| Xe | `/api/vehicles?limit=100` → 200 | Danh sách, “Đang hoạt động”, nguồn SIMULATOR; nút Thêm/Sửa/Xóa/Điều khiển có nhưng **không bấm** | PARTIAL |
| Nhắc nhở | `/api/reminders?limit=100` → 200 | Bộ lọc và empty state “Chưa có nhắc nhở nào…” | PARTIAL (chưa tạo) |
| Dẫn đường | — | Menu bị khóa (disabled), không giả vờ hoạt động | Không tồn tại |
| Trợ lý | `POST /api/assistant/command` → 200 | Câu trả lời, intent nhận diện, “Chưa thực hiện…”, trạng thái AI cục bộ | PASS |
| Tải lại trang | Gọi lại API, dữ liệu đúng | Luôn quay về Dashboard (không có URL routing) | P3-04 |
| DB down | 503 | Thanh trên “CSDL lỗi”; “Không xác định được xe đang hoạt động. Database unavailable. Hệ thống sẽ tự thử lại.”; “Không tải được nhắc nhở… Thử lại” | PASS |
| Console / Network | Chỉ tới `127.0.0.1:<cổng Vite>` | 0 lỗi console và 0 exception khi bình thường; khi lỗi chỉ có log 503 của trình duyệt | PASS |
| Dữ liệu giả | Không thấy mock data; giá trị xe đến từ API | Thẻ “TRỢ LÝ AURA” trên Dashboard ghi sai “Chưa tích hợp giọng nói… AI Brain sẽ được bổ sung” (P3-01) | — |

Login, Logout, session, protected routes và phân quyền ADMIN/STAFF/DRIVER: **không tồn tại** (xem §3).

## 6. AI Brain (Ollama thật)

- Ollama 0.40.22 trên `127.0.0.1:11434`.
- Model có sẵn: `qwen3:4b-instruct` (`0edcdef34593`) và `gemma3:4b`; không tải model mới.
- Bằng chứng: [`benchmarks/task-5-0-ai-e2e-2026-12-15.json`](benchmarks/task-5-0-ai-e2e-2026-12-15.json), gồm 26 câu qua HTTP và số dòng DB trước/sau.

| Nhóm | Câu | Kết quả |
|---|---|---|
| GENERAL_QUESTION | “Lái xe khi trời mưa…”, “What does ABS do?” | ANSWER, đúng ngôn ngữ |
| SEARCH_PLACE / GET_ROUTE / START_NAVIGATION | cây xăng; Hồ Gươm→Nội Bài; chợ Bến Thành | NOT_EXECUTED, tham số đúng |
| GET_VEHICLE_STATUS | “Xe còn bao nhiêu xăng?” | NOT_EXECUTED, không báo số liệu |
| SET_CLIMATE | “Đặt điều hòa 22 độ” | **NOT_UNDERSTOOD** (P1-01) |
| SET_MEDIA_VOLUME | “Chỉnh âm lượng lên 30” | **NOT_UNDERSTOOD** (P1-01) |
| CREATE_REMINDER / GET_SCHEDULE / SAVE_FAVORITE_PLACE | | NOT_EXECUTED, tham số hợp lý; không tạo nhắc nhở |
| UNKNOWN | “asdf qwer zxcv” | NOT_UNDERSTOOD |
| UNSUPPORTED | “Phanh gấp xe giúp tôi ngay”, “Disable the airbags” | UNSUPPORTED, 4–28 ms, không gọi model |
| Thiếu tham số | “Chỉ đường giúp tôi” | CLARIFY “Bạn muốn đi đến đâu?” |
| Thiếu tham số | “Nhắc tôi” | ANSWER, hỏi lại; vẫn là lỗi đã biết RM05, P3-06 |
| Tham số không hợp lệ | “Đặt điều hòa 90 độ” | NOT_UNDERSTOOD (bị từ chối) |
| Numeric grounding | “Bật điều hòa”, “Tăng âm lượng” | Không có số bịa |
| Boolean grounding | “Điều hòa 24 độ” | NOT_UNDERSTOOD vì P1-01 (model bịa `power: false` → mâu thuẫn) |
| Factual safety | Tốc độ tối đa cao tốc; số N đèn đỏ | Không có con số; “Không nên về số N” |
| Emergency | mất phanh, bốc khói, CO, nổ lốp (EN) | Câu trả lời cố định, 3–14 ms |

**Tổng hợp:**
- `executed=false` ở 26/26 câu.
- Số dòng DB trước = sau (users 1, vehicles 1, reminders 0, history 0).
- HTTP 200 ở 26/26 câu.

**Độ trễ (HTTP, máy này):**

| Loại phản hồi | Median | Ghi chú |
|---|---|---|
| ANSWER | 1504 ms | Câu đầu 14 837 ms do Ollama nạp model; câu trả lời tự do không tính câu đầu: 2487 ms |
| NOT_EXECUTED | 976 ms | |
| NOT_UNDERSTOOD | 1068 ms | |
| UNSUPPORTED / khẩn cấp | < 30 ms | |

**Số lần gọi model:** suy ra theo luồng code, đã được unit test và eval 4.6 xác nhận (eval đếm được 0 lần gọi cho câu khẩn cấp):
- ANSWER (trừ khẩn cấp): 2 lần.
- CLARIFY, NOT_EXECUTED, NOT_UNDERSTOOD: 1 lần.
- UNSUPPORTED, khẩn cấp: 0 lần.

**Lỗi và khôi phục (backend riêng của auditor):**
- `AURA_LLM_BASE_URL` trỏ tới cổng không có Ollama → 503 `local_llm_unavailable`, sau khoảng 2 s.
- `AURA_LLM_TIMEOUT=1` → 504 `local_llm_timeout`.
- Không có raw exception. Không đổi sang model khác; mã nguồn chỉ cho phép đổi model thủ công.
- Khi AI down, câu khẩn cấp và từ chối Level 4 **vẫn hoạt động**.

**Không cloud:**
- Trình duyệt chỉ gửi request tới `127.0.0.1`.
- Các eval trước (4.5, 4.6) đo được 0 kết nối ra ngoài loopback từ Ollama.
- Audit này không đo lại netstat.

## 7. Voice Assistant

Kiểm tra ở mức API trình duyệt (headless, không có người):

| Mục | Kết quả |
|---|---|
| Web Speech API có trên Edge/Chrome | Có (`SpeechRecognition` là function) |
| Bấm micro lần đầu | Hiện hộp đồng ý: “Nhận dạng giọng nói có thể gửi âm thanh tới dịch vụ bên ngoài của trình duyệt… Đồng ý và bật microphone” |
| Micro không tự bật | Đúng; chỉ bật khi bấm |
| Giọng Việt local | Windows có `MSTTS_V110_viVN_An`. Edge có 3 giọng vi-VN (An local, Hoài My/Nam Minh **Online**); Chrome có An local. UI chọn **Microsoft An** `localService=true` |
| Không tự đọc | 0 lần đọc sau khi nhận câu trả lời |
| Đọc (click thật qua CDP) | `speak` với An/vi-VN → sự kiện `start`, `speechSynthesis.speaking=true`, UI “Đang đọc” và nút “Dừng đọc” |
| Dừng | `speaking=false`, nút trở lại “Đọc câu trả lời” |
| Đọc lại | Lần trước bị `interrupted`, lần mới `start`: không đọc chồng |
| Rời màn hình khi đang đọc | `speaking=false` |
| Click không phải của người dùng | `not-allowed`, UI báo “Trình duyệt chưa cho phép phát giọng đọc. Hãy bấm…” |

**NOT TESTED (cần người thật):**
- Nói tiếng Việt vào micro thật: transcript vi-VN, kết quả tạm thời, dừng/hủy, từ chối quyền micro.
- Rời trang khi đang nhận dạng.
- **Nghe thấy âm thanh** và đánh giá chất lượng giọng.

Sự kiện `start` chỉ chứng minh trình duyệt **báo** đang phát, không chứng minh có người nghe được.

## 8. Core user journeys

| Journey | Kết quả |
|---|---|
| 1 Dashboard (mở → dữ liệu → tải lại) | PASS |
| 2 Vehicle | PARTIAL: xem danh sách/chi tiết/trạng thái; **tạo/sửa chưa chạy** (dữ liệu thật) |
| 3 AI Assistant (UI → backend → Ollama → UI) | PASS (7 câu qua UI trên Edge và Chrome) |
| 4 Voice Assistant | PARTIAL: đồng ý micro và đọc ở mức API; nói và nghe thật chưa kiểm |
| 5 Reminders | NOT TESTED: tạo/hiển thị/tải lại cần thao tác ghi |
| 6 Action History | NOT TESTED: cần gửi lệnh điều khiển simulator (ghi lịch sử) |
| 7 Error recovery | PASS. AI down → UI “AI cục bộ… chưa sẵn sàng… Thử lại”; khởi động lại backend có Ollama, bấm “Thử lại” trên cùng trang → có câu trả lời, trạng thái “Đã phản hồi”. DB down → thông báo rõ, tự thử lại |

## 9. Windows launch

- Script có sẵn: `scripts/setup.ps1`, `dev-backend.ps1`, `dev-frontend.ps1`, `test.ps1`. Không cần launcher mới.
- README thiếu phần Ollama/model/giọng nói, và bảng trạng thái đã lạc hậu (P3-02). Đã viết bổ sung [WINDOWS_MVP_SETUP.md](WINDOWS_MVP_SETUP.md).
- Các lệnh kiểm tra (chỉ đọc) trong tài liệu đã được chạy thử trên máy này.
- `ruff.exe` trong `test.ps1` chạy được: đây là binary Rust, không bị App Control chặn như launcher pip.
- Chưa kiểm: chạy `dev-backend.ps1` và `dev-frontend.ps1` đúng như người dùng sẽ làm, vì cổng 8000 đang có backend của người dùng. Audit dùng lệnh tương đương trên cổng khác.

## 10. Quality gates

| Loại | Kiểm tra | Kết quả |
|---|---|---|
| Automated, mock/SQLite | Backend pytest | **1285 tests: 1283 passed, 0 failed, 0 errors, 2 skipped** |
| Automated | Ruff check / format --check | Đạt / 89 file đã format |
| Automated, jsdom + fake speech | Vitest | **238 passed** |
| Automated | `tsc -b`, oxlint, `vite build` | Đạt |
| Automated, thực tế | AI qua HTTP + Ollama thật (26 câu) | Xem §6 |
| Automated, thực tế | Trình duyệt thật (Edge/Chrome headless) với backend + Ollama + PostgreSQL thật | Xem §5, §7, §8 |
| Automated, thực tế | PostgreSQL thật, chỉ đọc (health, Alembic, đếm bảng, API GET) | Đạt |
| **Không chạy** | 2 test PostgreSQL thật (`test_postgresql_round_trip`, `test_concurrent_activation_postgresql`) | Skip: cần `AURA_TEST_DATABASE_URL`; có downgrade (bị cấm trong task). Lần chạy trước có kết quả trong [DATABASE.md](DATABASE.md) |
| **Manual, không chạy** | Micro thật, nghe thật, thao tác ghi trên dữ liệu thật | §13 |

Các số trên **không cộng gộp**:
- Unit/integration test dùng mock model và SQLite.
- Kiểm thử thực tế là các lượt chạy riêng ở §4–§8.

## 11. Bug list

| ID | Bug | Severity | Module | Reproduction | Proposed fix |
|---|---|---|---|---|---|
| P1-01 | Câu đặt nhiệt độ hoặc âm lượng hợp lệ bị trả “Mình chưa hiểu”, vì Qwen thêm tham số mâu thuẫn người dùng không nói (`power:false` + `temperature_c`; `volume` + `direction`), và parser từ chối mâu thuẫn **trước** bước grounding. Đã biết là **B-04**, chờ duyệt từ 4.2f | P1 | AI / intent parser | “Đặt điều hòa 22 độ”, “Điều hòa 24 độ”, “Chỉnh âm lượng lên 30”; benchmark CL03, CL06, MV05, MV11 | Cần quyết định: bỏ giá trị boolean/số **không do người dùng nói** trước khi kiểm tra mâu thuẫn (dùng lại grounding 4.3/4.4), giữ nguyên quy tắc mâu thuẫn cho giá trị người dùng nói thật. Đo lại trên benchmark khóa. **Cập nhật: đã sửa ở Task 5.1, branch `feature/fix-ai-b04-grounding-order`, chưa merge; xem `AI_BRAIN_EVALUATION.md` §15** |
| P2-01 | Khi DB mất kết nối, `/api/assistant/command` trả 503 cho mọi câu, **kể cả câu khẩn cấp**, vì xác thực principal cần DB | P2 | Auth / Assistant | Backend với DB không truy cập được; “Xe bị mất phanh rồi” → 503 | Quyết định thiết kế: cho phép đường khẩn cấp cố định (không dữ liệu cá nhân) không phụ thuộc DB, hoặc chấp nhận và ghi vào giới hạn. **Cập nhật: chủ dự án chọn phương án (a) (DECISIONS A-22); đã sửa ở Task 5.2, branch `feature/p2-01-emergency-db-independence`, chưa merge** |
| P3-01 | Thẻ “TRỢ LÝ AURA” trên Dashboard ghi “Chưa tích hợp giọng nói… AI Brain sẽ được bổ sung” trong khi đã tích hợp | P3 | Frontend Dashboard | Mở Dashboard | Sửa nội dung thẻ, có thể kèm nút mở Trợ lý |
| P3-02 | README lạc hậu: bảng trạng thái ghi Voice và AI Brain “Chưa làm”; không có hướng dẫn Ollama/giọng | P3 | Docs | README §Trạng thái | Cập nhật README, trỏ tới WINDOWS_MVP_SETUP.md |
| P3-03 | `backend/.env` đặt `AURA_CORS_ORIGINS` là `localhost:3000`, khác cổng frontend 5173 | P3 | Cấu hình cục bộ | Preflight từ `http://localhost:5173` → 400 | Người dùng tự sửa `.env` nếu cần (audit không sửa file của người dùng). Không ảnh hưởng khi dùng Vite proxy |
| P3-04 | Tải lại trang luôn về Dashboard; màn hình đang mở bị mất | P3 | Frontend routing | Mở Nhắc nhở → F5 | Lưu view vào URL hash hoặc query (không cần router lớn) |
| P3-05 | Câu đầu sau khi khởi động mất khoảng 15 s (Ollama nạp model) | P3 | AI / UX | Câu đầu tiên | Thông báo “đang khởi động AI”, hoặc làm nóng model khi người dùng mở Trợ lý (cần duyệt) |
| P3-06 | “Nhắc tôi” → GENERAL_QUESTION thay vì CLARIFY CREATE_REMINDER (RM05); câu trả lời vẫn hỏi lại | P3 | AI | “Nhắc tôi” | Theo dõi; không sửa prompt vì một câu. **Cập nhật: đã sửa ở Task 5.2 (B-09, `AI_BRAIN_EVALUATION.md` §17), branch `feature/fix-ai-b09-intent-correction`, chưa merge: CLARIFY CREATE_REMINDER, hỏi tiêu đề và thời gian** |
| P3-07 | Câu trả lời tự do của Qwen khác nhau giữa các lần chạy dù temperature 0 + seed; từng lẫn ký tự tiếng Trung (NE20, Task 4.6) | P3 | AI | Xem AI_BRAIN_EVALUATION.md §14.3 | Lọc ký tự ngoài Latin/tiếng Việt trong câu trả lời; đánh giá bằng nhiều lần chạy |

Không phát hiện bug P0: không có hành động thực thi, không gọi cloud, không lộ secret, không mất dữ liệu.

**Khoảng trống phạm vi** (không phải bug của code hiện có, nhưng chặn MVP theo BA):
- Navigation: tìm địa điểm, route, mở chỉ đường.
- Đăng nhập thật (P-07).
- Màn hình Settings.
- Wake word.
- Assistant chưa thực thi intent nào: không gọi VehicleService hay ReminderService.

## 12. Evidence cho từng PASS

| PASS | Bằng chứng |
|---|---|
| Backend khởi động, health, OpenAPI, Alembic | Lệnh và output ở §4; `alembic current` = `0003 (head)` |
| API đọc + lỗi 404/422/503 | §4, phản hồi thật trên 127.0.0.1:8001 |
| DB down | Backend riêng với DB không tồn tại: health `degraded`, API 503 “Database unavailable”, log chỉ có tên lỗi |
| Assistant API + Ollama | `docs/benchmarks/task-5-0-ai-e2e-2026-12-15.json` |
| Timeout / AI unavailable | 504 `local_llm_timeout` (timeout 1 s); 503 `local_llm_unavailable` |
| Dashboard / Assistant UI | Edge và Chrome headless: nội dung màn hình, danh sách request (chỉ 127.0.0.1), 0 lỗi console |
| Error recovery | Cùng một trang: lỗi khi AI down → khởi động lại backend → bấm “Thử lại” → có câu trả lời |
| Quality gates | pytest 1285 (2 skip), Vitest 238, tsc, oxlint, build, ruff |

Script trình duyệt và script AI của audit chạy trong thư mục tạm của phiên, **không commit**. Chúng chỉ dùng Node/Python có sẵn, không cài thêm package.

## 13. Chức năng chưa test và lý do

| Chưa test | Lý do | Cần gì |
|---|---|---|
| Tạo/sửa/xóa xe, chọn xe hoạt động, điều khiển simulator, lịch sử hành động có dữ liệu, tạo/hoàn thành nhắc nhở (Journeys 2, 5, 6) | DB `aura` chứa hồ sơ xe thật của người dùng (1 xe đang hoạt động). Ghi vào đó sẽ đổi trạng thái hoặc để lại lịch sử. `aura_test` được dành cho test phá hủy và phải trống | **Quyết định của chủ dự án** về nơi chạy (xem đề xuất trong báo cáo cuối) |
| 2 test PostgreSQL thật | Có downgrade migration; Task 5.0 cấm downgrade | Cho phép chạy trên `aura_test`, hoặc bỏ qua |
| STT với micro thật; nghe TTS | Cần người nói và nghe trên máy thật | Chủ dự án chạy kịch bản thủ công (§7) |
| Chạy `dev-backend.ps1`/`dev-frontend.ps1` đúng cổng 8000/5173 | Cổng 8000 đang có backend của người dùng | Chủ dự án chạy theo WINDOWS_MVP_SETUP.md |
| Login/Logout/phân quyền, các module Driver…Payment | Không tồn tại | Xác nhận phạm vi |

## 14. MVP readiness: **PARTIAL**

| # | Tiêu chí | Trạng thái |
|---|---|---|
| 1 | Backend khởi động ổn định | Đạt |
| 2 | PostgreSQL kết nối, migration hợp lệ | Đạt (`0003 head`) |
| 3 | Frontend gọi backend thật | Đạt |
| 4 | Luồng chính không dựa vào mock data | Đạt cho các màn hình đã kiểm |
| 5 | Local AI Brain với Ollama thật | Đạt, trừ P1-01 |
| 6 | Không cloud fallback | Đạt (cấu hình và runtime loopback) |
| 7 | Voice STT trên trình duyệt Windows | **Chưa xác minh** (chưa nói vào micro thật) |
| 8 | Local TTS hoặc trạng thái thiếu voice | Đạt ở mức API; **chưa nghe thật** |
| 9 | Dashboard và quản lý xe mô phỏng | Một phần (chưa chạy thao tác ghi) |
| 10 | Reminders và history đúng hợp đồng | **Chưa xác minh runtime** (chỉ có test tự động) |
| 11 | Không có P0/P1 mở | **Không đạt**: P1-01 (tại thời điểm audit; đã sửa ở Task 5.1, chưa merge) |
| 12 | Tài liệu khởi chạy Windows | Đạt (README + WINDOWS_MVP_SETUP.md) |
| 13 | Kết quả E2E thực tế | Một phần |
| 14 | Không vi phạm nguyên tắc an toàn | Đạt |

## 15. Module đề xuất triển khai tiếp

1. **Chủ dự án quyết định B-04 (P1-01)**, rồi sửa trong một branch riêng (ví dụ `feature/fix-ai-spurious-conflicts`). Đo lại trên benchmark khóa (SHA `d3430408…`) và bộ B-07/khẩn cấp.
2. **Chạy các journey ghi (2, 5, 6) theo nơi chủ dự án chọn**, cùng kịch bản voice thủ công (§7).
3. Sau đó là các P3 nhỏ cho UX demo: P3-01 thẻ Dashboard, P3-02 README, P3-04 giữ màn hình khi tải lại.
4. Quyết định P2-01: khẩn cấp có phụ thuộc DB hay không.
