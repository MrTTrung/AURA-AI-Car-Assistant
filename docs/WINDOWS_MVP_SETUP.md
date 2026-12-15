# AURA — Chạy Windows Desktop MVP

> Bổ sung cho [README](../README.md): README có hướng dẫn cài đặt lần đầu (`scripts\setup.ps1`) và PostgreSQL. Tài liệu này thêm phần kiểm tra trước khi chạy, Ollama/model, giọng nói, thứ tự khởi động và tắt.
> Tất cả lệnh chạy trong **PowerShell** tại thư mục gốc dự án, ví dụ `C:\Car Assistant`.
> Tài liệu này không cài dịch vụ Windows, không đổi PATH hay registry, và không dừng tiến trình nào.

## 1. Kiểm tra trước khi chạy (chỉ đọc)

```powershell
# Python venv của backend (do scripts\setup.ps1 tạo)
& .\backend\.venv\Scripts\python.exe --version

# Node.js (20+)
node --version

# PostgreSQL đang nghe cổng 5432
(Test-NetConnection -ComputerName 127.0.0.1 -Port 5432 -WarningAction SilentlyContinue).TcpTestSucceeded

# Ollama local và model của AURA (không tải model mới)
Invoke-RestMethod http://127.0.0.1:11434/api/version
(Invoke-RestMethod http://127.0.0.1:11434/api/tags).models.name   # cần có qwen3:4b-instruct

# Cổng 8000 (backend) và 5173 (frontend) còn trống chưa
Get-NetTCPConnection -State Listen -LocalPort 8000,5173 -ErrorAction SilentlyContinue |
  Select-Object LocalPort, OwningProcess

# Database đã ở migration mới nhất (phải in "0003 (head)")
Push-Location .\backend; & .\.venv\Scripts\python.exe -m alembic current; Pop-Location
```

Nếu thiếu thành phần nào:

| Thiếu | Cách xử lý |
|---|---|
| `backend\.venv` | Chạy `.\scripts\setup.ps1` (xem README) |
| PostgreSQL | Xem README mục “Cấu hình PostgreSQL”. Không có DB thì Dashboard vẫn mở nhưng báo “CSDL lỗi”; Xe, Nhắc nhở và Trợ lý trả 503 |
| Ollama không chạy | Mở ứng dụng Ollama từ Start menu. Không có Ollama thì Trợ lý báo “AI cục bộ chưa sẵn sàng”; câu trả lời khẩn cấp và từ chối Level 4 vẫn hoạt động |
| Model `qwen3:4b-instruct` | `ollama pull qwen3:4b-instruct` (khoảng 2,5 GB, **tải thủ công, chỉ khi bạn quyết định**). AURA không tự tải và không tự đổi model |
| Cổng 8000/5173 đã bận | Kiểm tra `OwningProcess` là gì; nếu là phiên AURA cũ thì đóng cửa sổ đó (Ctrl+C). Không có cổng dự phòng tự động: frontend dùng `strictPort` |
| `alembic current` khác `0003 (head)` | `Push-Location .\backend; & .\.venv\Scripts\python.exe -m alembic upgrade head; Pop-Location` |

Cấu hình nằm trong `backend\.env` (không commit). Các khóa liên quan tới MVP: `AURA_DATABASE_URL`, `AURA_DEV_PRINCIPAL_ENABLED=true` (chỉ khi `AURA_ENV=development`), `AURA_LLM_BASE_URL=http://127.0.0.1:11434`, `AURA_LLM_MODEL=qwen3:4b-instruct`, `AURA_LLM_TIMEOUT=60`. Mẫu ở `backend\.env.example`.

## 2. Khởi động (hai cửa sổ PowerShell)

```powershell
# Cửa sổ 1 - backend: http://127.0.0.1:8000 (API docs: /docs)
.\scripts\dev-backend.ps1
```

```powershell
# Cửa sổ 2 - frontend: http://localhost:5173 (gọi backend qua proxy /api)
.\scripts\dev-frontend.ps1
```

Kiểm tra sau khi khởi động:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health | ConvertTo-Json -Depth 3
# Mong đợi: status "ok", checks.database "ok"
```

Mở `http://localhost:5173` bằng **Microsoft Edge** hoặc **Google Chrome**.
- Lần đầu gửi câu cho Trợ lý có thể mất khoảng 15 giây (Ollama nạp model). Các câu sau thường mất 1–3 giây.

## 3. Giọng nói

- **Nhận dạng giọng nói (STT)** dùng Web Speech API của trình duyệt.
  - Ứng dụng hiện hộp đồng ý lần đầu: âm thanh **có thể được trình duyệt gửi tới dịch vụ bên ngoài**.
  - Micro chỉ bật khi bạn bấm nút micro. Nội dung nhận dạng được đưa vào ô nhập để bạn sửa rồi bấm Gửi; ứng dụng không tự gửi.
- **Đọc câu trả lời (TTS)** chỉ dùng giọng **local** tiếng Việt (`localService = true`), ví dụ “Microsoft An”; không dùng giọng “Online (Natural)”.
  - Câu trả lời chỉ được đọc khi bạn bấm “Đọc câu trả lời”.

Kiểm tra giọng Việt local đã cài chưa (chỉ đọc):

```powershell
Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens' |
  Select-Object -ExpandProperty PSChildName      # cần có MSTTS_V110_viVN_An
```

Nếu chưa có: **Settings → Time & language → Speech → Manage voices → Add voices → Tiếng Việt**. Cài xong thì khởi động lại trình duyệt. Thiếu giọng Việt, màn hình Trợ lý sẽ hiện hướng dẫn và không đọc bằng giọng khác.

## 4. Tắt

- Bấm **Ctrl+C** trong từng cửa sổ (frontend trước, backend sau), rồi đóng cửa sổ.
- Không cần tắt PostgreSQL hay Ollama; đây là dịch vụ dùng chung trên máy.

## 5. Kiểm tra chất lượng (tùy chọn)

```powershell
.\scripts\test.ps1   # ruff, pytest, oxlint, tsc, vitest, build
```

Test PostgreSQL thật cần database dùng một lần `aura_test` (README mục “Test trên PostgreSQL thật”). Các test này **upgrade/downgrade migration** trên `aura_test`; không bao giờ trỏ chúng vào `aura`.

## 6. Giới hạn của bản MVP này

- Chưa có đăng nhập thật: dev principal, chỉ dùng trên máy phát triển.
- Trợ lý **chỉ nhận diện** yêu cầu, không thực hiện: không điều khiển xe, không dẫn đường, không tạo nhắc nhở (`executed=false`).
- Màn hình Dẫn đường và Cài đặt chưa có.
- Toàn bộ số liệu xe là dữ liệu **mô phỏng** (`SIMULATOR`).
