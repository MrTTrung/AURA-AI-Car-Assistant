# AURA — AI Car Assistant

Trợ lý ô tô ưu tiên giọng nói (voice-first). Repository này đang ở **Phase A — Virtual Car Assistant**:
mọi dữ liệu xe đến từ **Vehicle Simulator** và luôn được gắn nhãn `SIMULATOR`.

> Yêu cầu sản phẩm và quy tắc làm việc: xem [CLAUDE.md](CLAUDE.md).

## Trạng thái hiện tại (v0.1.0)

| Thành phần | Trạng thái |
|---|---|
| Backend FastAPI, health check, correlation ID, CORS theo môi trường | ✅ Có |
| Vehicle Simulator (đỗ/chạy, mất kết nối, lỗi, reset) | ✅ Có — dữ liệu mô phỏng |
| Cockpit Dashboard (React) hiển thị trạng thái xe mô phỏng | ✅ Có |
| PostgreSQL + SQLAlchemy + Alembic (`users`, `vehicles`, `vehicle_action_history`, `reminders`) | ✅ Migration 0001–0003, đã kiểm thử trên PostgreSQL 18.6 ([kết quả](docs/DATABASE.md#postgresql-verification)) |
| Vehicle Profile CRUD `/api/vehicles` (kiểm tra quyền sở hữu) + màn hình "Xe" | ✅ Có |
| Điều khiển điều hòa/media **mô phỏng** qua SafetyPolicy + lịch sử hành động (migration 0002) | ✅ Có — chỉ SIMULATOR |
| Nhắc nhở `/api/reminders` + màn hình "Nhắc nhở" (chỉ hiển thị trong ứng dụng) | ✅ Có |
| Thẻ "Nhắc nhở sắp tới" trên Dashboard (5 nhắc nhở đang chờ gần nhất) | ✅ Có |
| Voice (wake word, STT, TTS), AI Brain, Navigation | ⏳ Chưa làm |
| Xác thực người dùng | 🟡 Development principal (chỉ môi trường dev); JWT chưa làm |
| Xe thật / OBD-II / Android | ⛔ Ngoài phạm vi Phase A |

## Cấu trúc

```text
backend/            FastAPI (Python 3.11)
  app/
    core/           cấu hình, logging, correlation ID
    api/            health check
    adapters/vehicle/  hợp đồng VehicleAdapter + SIMULATOR
    modules/vehicle/   schema, service, router simulator
    modules/personal/  reminders (schema, service, router)
    database/       engine/session, Base
    models/         SQLAlchemy models
  alembic/          migrations
  tests/            pytest
frontend/           React + TypeScript + Vite (Cockpit UI)
scripts/            setup / chạy dev / chạy test (PowerShell)
docs/               API_SPEC.md, DATABASE.md
```

## Yêu cầu hệ thống (Windows)

- Windows 10/11, PowerShell 5.1+
- Python **3.11** (kiểm tra: `py -3.11 --version`)
- Node.js **20+** (đã kiểm thử với Node 26) và npm
- PostgreSQL **16+** (đã kiểm thử offline với 18) — *tùy chọn*: dashboard và simulator chạy được khi chưa có DB
- Git

## Cài đặt lần đầu

Mở PowerShell tại thư mục dự án (`C:\Car Assistant`):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Script sẽ:
1. Tạo `backend\.venv` bằng Python 3.11 và cài `backend\requirements-dev.txt`.
2. Tạo `backend\.env` từ `backend\.env.example` **nếu chưa có** (không bao giờ ghi đè).
3. Chạy `npm ci` trong `frontend\`.

> **Lưu ý Windows Smart App Control:** máy có bật App Control có thể chặn DLL biên dịch của
> SQLAlchemy và `psycopg-binary`. Vì vậy dự án dùng SQLAlchemy bản pure-Python
> (`DISABLE_SQLALCHEMY_CEXT=1`, `--no-binary sqlalchemy`) và driver PostgreSQL **pg8000** (pure-Python).

## Cấu hình PostgreSQL (tùy chọn nhưng nên làm)

1. Tạo user và database. Mở `psql` bằng user `postgres` (lệnh hỏi mật khẩu `postgres` bạn đặt khi cài PostgreSQL):

   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -h localhost
   ```

   Trong `psql` (dùng `\password` để mật khẩu **không** nằm trong lịch sử lệnh):

   ```sql
   CREATE ROLE aura LOGIN;          -- nếu báo "already exists" thì bỏ qua dòng này
   \password aura
   CREATE DATABASE aura OWNER aura;       -- database phát triển
   CREATE DATABASE aura_test OWNER aura;  -- database thử nghiệm riêng, chỉ cho test
   \q
   ```

2. Sửa `backend\.env` (thay `MAT_KHAU_MANH`; nếu mật khẩu có `@ : / % # ?` thì phải
   URL-encode, ví dụ `@` → `%40`):

   ```ini
   AURA_DATABASE_URL=postgresql+pg8000://aura:MAT_KHAU_MANH@localhost:5432/aura
   ```

   File `.env` đã nằm trong `.gitignore` — **không commit** file này. Backend chỉ đọc `.env`
   khi khởi động: sau khi sửa, dừng (Ctrl+C) và chạy lại `scripts\dev-backend.ps1`.

3. Chạy migration:

   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m alembic current      # phải hiện: 0003 (head)
   ```

   Lệnh `alembic` dùng `AURA_DATABASE_URL` (biến môi trường của phiên nếu có, nếu không thì từ
   `backend\.env`), nên phải chạy trong thư mục `backend`.
   **Không chạy `alembic downgrade`** trên database phát triển (`aura`) hoặc production: downgrade
   xóa bảng và dữ liệu. Downgrade chỉ được kiểm thử trên database test riêng (xem [Kiểm thử](#kiểm-thử)).

Nếu chưa cấu hình DB, để trống `AURA_DATABASE_URL=`; health check sẽ báo `not_configured`
và các API cần DB (như `/api/vehicles`) trả `503`.

## Development principal (đăng nhập tạm cho môi trường dev)

API `/api/vehicles` yêu cầu danh tính người dùng. Khi chưa có đăng nhập thật, thêm vào `backend\.env`:

```ini
AURA_ENV=development
AURA_DEV_PRINCIPAL_ENABLED=true
```

Backend sẽ coi mọi request là của một người dùng dev cố định (tự tạo trong DB ở lần dùng đầu).
**Chỉ được bật khi `AURA_ENV=development`** — nếu bật ở môi trường khác, backend từ chối khởi động.
Nếu không bật, `/api/vehicles` trả `401`.

### Khắc phục nhanh

| Triệu chứng | Nguyên nhân thường gặp |
|---|---|
| `/api/vehicles`, `/api/reminders` trả `401` | Thiếu `AURA_DEV_PRINCIPAL_ENABLED=true` trong `backend\.env` (file tạo trước Task 2 không có dòng này), hoặc chưa khởi động lại backend |
| Health check: `database: unavailable` | Sai mật khẩu/URL trong `AURA_DATABASE_URL` (PostgreSQL báo `28P01 password authentication failed`), database chưa tạo, hoặc chưa khởi động lại backend |
| API trả `503` sau khi kết nối được | Chưa chạy `alembic upgrade head` |
| Không kết nối được dù mật khẩu đúng (host bị hiểu sai) | Mật khẩu chứa `@ : / % # ?` nhưng chưa URL-encode trong `AURA_DATABASE_URL`, ví dụ `@` phải viết `%40` |

## Chạy dự án

Mở **hai** cửa sổ PowerShell:

```powershell
# Cửa sổ 1 - backend: http://127.0.0.1:8000  (API docs: /docs)
powershell -ExecutionPolicy Bypass -File scripts\dev-backend.ps1

# Cửa sổ 2 - frontend: http://localhost:5173
powershell -ExecutionPolicy Bypass -File scripts\dev-frontend.ps1
```

Mở trình duyệt tại **http://localhost:5173**. Vite chuyển tiếp `/api/*` sang backend nên không cần cấu hình CORS khi dev.

### Kiểm tra nhanh

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
Invoke-RestMethod http://127.0.0.1:8000/api/vehicles/active
```

Dashboard hiển thị **xe đang hoạt động** (do backend quyết định). Lần đầu: vào màn hình **Xe** →
**Thêm xe** → **Chọn làm xe hoạt động**. Chưa chọn xe thì Dashboard hiện hướng dẫn, không hiện số liệu mẫu.
Trên Dashboard, khung **Điều khiển Simulator** cho phép kết nối/ngắt kết nối và bắt đầu chạy/dừng
xe mô phỏng. Khi mất kết nối hoặc lỗi, mọi số liệu hiển thị `—` kèm lý do.

Xe đã có lịch sử hành động **không thể xóa** (lịch sử được giữ lại); dùng **Bỏ chọn hoạt động** để ngừng dùng xe.

## Kiểm thử

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Chạy: `ruff check`, `ruff format --check`, `pytest` (backend) và `oxlint`, `tsc`, `vitest`, `vite build` (frontend).

Test thường dùng SQLite trong bộ nhớ và **không bao giờ** đọc `backend\.env` hay kết nối `aura`.

### Test trên PostgreSQL thật

Hai test integration (`test_postgresql_round_trip`: upgrade/downgrade migration và constraint;
`test_concurrent_activation_postgresql`: chọn xe đồng thời) chạy trên PostgreSQL thật (đã kiểm thử
với PostgreSQL 18.6, driver pg8000) khi có biến `AURA_TEST_DATABASE_URL`; nếu không có, chúng
được bỏ qua (`2 skipped`).

Quy tắc an toàn:
- Chỉ dùng một database **riêng, trống, có chữ `test` trong tên** (ví dụ `aura_test`, tạo ở bước
  [Cấu hình PostgreSQL](#cấu-hình-postgresql-tùy-chọn-nhưng-nên-làm)). Test **xóa bảng** trong database này.
- **Không bao giờ** trỏ vào `aura` (database phát triển), database production hoặc database của dự án khác.
- Test tự **từ chối chạy** (báo lỗi, không bỏ qua) nếu URL không phải PostgreSQL, tên database
  không có `test` (kiểm tra *trước khi* kết nối) hoặc database có bảng khác ngoài `alembic_version`.
- Chỉ đặt biến trong **phiên PowerShell hiện tại**. Không ghi mật khẩu thật vào `.env.example`,
  README, script hay Git.

PowerShell (nhập mật khẩu ẩn, tự URL-encode, không lưu vào lịch sử lệnh):

```powershell
cd backend
$sec = Read-Host "Mat khau PostgreSQL cua user aura" -AsSecureString
$plain = [System.Net.NetworkCredential]::new("", $sec).Password
$env:AURA_TEST_DATABASE_URL = "postgresql+pg8000://aura:$([uri]::EscapeDataString($plain))@127.0.0.1:5432/aura_test"
Remove-Variable plain, sec

.\.venv\Scripts\python.exe -m pytest -rs tests\test_migrations.py::test_postgresql_round_trip
.\.venv\Scripts\python.exe -m pytest -rs tests\test_active_vehicle.py::test_concurrent_activation_postgresql
.\.venv\Scripts\python.exe -m pytest -rs        # toàn bộ backend: không còn dòng "skipped"

Remove-Item Env:AURA_TEST_DATABASE_URL          # xóa biến khi xong
```

Chạy các test PostgreSQL **tuần tự** (không chạy song song): chúng dùng chung một database.

Nếu một test PostgreSQL thất bại giữa chừng, bảng có thể còn lại trong `aura_test` và lần chạy sau
sẽ bị từ chối với `database is not empty`. Đây là hành vi đúng của cơ chế bảo vệ. Hãy xem nguyên nhân
trước, rồi mới dọn **chỉ `aura_test`**, bằng cách cho Alembic dùng URL test trong phiên hiện tại
(biến môi trường được ưu tiên hơn `backend\.env`):

```powershell
# Dừng ngay nếu biến test chưa đặt hoặc không trỏ tới aura_test (nếu không, Alembic sẽ
# quay về backend\.env và downgrade database aura).
if ($env:AURA_TEST_DATABASE_URL -notmatch '/aura_test$') { throw "AURA_TEST_DATABASE_URL khong tro toi aura_test" }
$env:AURA_DATABASE_URL = $env:AURA_TEST_DATABASE_URL   # chỉ trong phiên này
.\.venv\Scripts\python.exe -m alembic downgrade base
Remove-Item Env:AURA_DATABASE_URL                      # trả lại cấu hình từ backend\.env
```

Không dùng `DROP DATABASE`, `TRUNCATE` hay xóa tay để dọn.

Kết quả nghiệm thu PostgreSQL gần nhất: [docs/DATABASE.md](docs/DATABASE.md#postgresql-verification).

## Nguyên tắc dữ liệu xe

- Simulator **không bao giờ** chạm vào phần cứng xe thật.
- Mọi trường trạng thái có `available`, `source`, `is_simulated`, `updated_at`.
- Trường xe không hỗ trợ (ví dụ pin EV trên xe xăng) trả `value: null`, `reason: NOT_SUPPORTED` — không tự tạo số liệu.
- Mất kết nối adapter → toàn bộ giá trị `null` (`ADAPTER_DISCONNECTED` / `ADAPTER_ERROR`).

## Giới hạn đã biết

- Chưa có authentication thật (JWT). `/api/simulator/*` không yêu cầu đăng nhập (dev/demo, không chứa dữ liệu cá nhân).
- Dashboard cập nhật bằng polling 1 giây; WebSocket sẽ dùng khi chốt hợp đồng realtime.
- "Bỏ chọn hoạt động" chỉ bỏ trạng thái active; hồ sơ xe vẫn nằm trong danh sách. Trạng thái lưu trữ/ẩn xe cần migration mới (chưa làm).
- `/api/simulator/*` (simulator demo dùng chung) vẫn còn ở backend nhưng giao diện không dùng nữa.
- Simulator của từng xe lưu trong bộ nhớ: khởi động lại backend thì trạng thái điều hòa/âm lượng về mặc định (lịch sử vẫn còn trong DB).
- Xe đã có lịch sử hành động không xóa được (lịch sử được giữ lại); chính sách lưu trữ (retention) chưa quyết định.
- Nhắc nhở chỉ hiển thị trong ứng dụng khi mở màn hình: chưa có SMS, email, push notification hay cảnh báo khi đến giờ.
- Thẻ "Nhắc nhở sắp tới" tự làm mới mỗi 30 giây và mỗi lần mở Dashboard; thay đổi từ nơi khác có thể trễ tối đa 30 giây.
- Giờ nhắc hiển thị và nhập theo giờ Việt Nam (`Asia/Ho_Chi_Minh`); chưa có cài đặt múi giờ theo người dùng.
- SQLite (chỉ dùng cho dev/test) không bật foreign key trong app; các quan hệ quan trọng được xử lý tường minh trong service.
