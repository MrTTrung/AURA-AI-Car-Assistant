# Local AI evaluation — Module 4.1

> **Trạng thái:** Kết quả thử nghiệm để chủ dự án **chọn model cuối cùng**. Chưa tích hợp vào Voice Assistant.
> **Ngày đo:** 2026-12-15 · **Quyết định liên quan:** A-20 (Local AI qua Ollama, không cloud), P-01 (model cuối).
> **Dữ liệu thô:** [`benchmarks/local-ai-eval-2026-12-15.json`](benchmarks/local-ai-eval-2026-12-15.json) — toàn bộ câu trả lời nguyên văn, thời gian từng lần chạy, bộ nhớ.

## 1. Môi trường

| Mục | Giá trị đo được |
|---|---|
| Ollama | **0.40.22** (cài qua `winget`, chữ ký số hợp lệ của *Ollama Inc.*), server lắng nghe `127.0.0.1:11434` |
| Cloud của Ollama | Tắt bằng `~/.ollama/server.json` → `{"disable_ollama_cloud": true}`; log server: `Ollama cloud disabled: true` |
| GPU | NVIDIA RTX 3050 Laptop, **4096 MiB VRAM** (nvidia-smi), driver 610.91. Ollama báo *available 3.2 GiB*. ⚠️ Khác thông số "6 GB" trong yêu cầu — máy này là bản 4 GB. |
| RAM / OS | 15,7 GB · Windows 11 Home (Smart App Control bật — **không** chặn Ollama) |
| Context | `num_ctx = 4096` (Ollama cũng tự chọn 4096 cho 4 GB VRAM) |
| Tham số | `temperature = 0`, `seed = 42`, `stream = false`, không gửi tools |

## 2. Model và dung lượng

| Tag Ollama | Model thực tế | Lượng tử | Đĩa | Ghi chú |
|---|---|---|---|---|
| `qwen3:4b-instruct` | Qwen3-4B-**Instruct**-2507 | Q4_K_M | 2,5 GB | Ollama capabilities: completion, **tools**, thinking |
| `gemma3:4b` | Gemma 3 4B-it | Q4_K_M | 3,4 GB | capabilities: completion, vision — **không có `tools` trong Ollama** |
| `qwen3:4b` | Qwen3-4B-**Thinking**-2507 | Q4_K_M | 2,5 GB | **Loại**: luôn "suy nghĩ" trước khi trả lời, kể cả với `think:false` và `/no_think` → 120 token đầu đều là suy luận tiếng Anh, không có câu trả lời. Không dùng được cho giọng nói. |

Tổng: model 7,8 GB (`~/.ollama/models`) + chương trình Ollama 3,4 GB.

## 3. Hiệu năng (3 lượt × 14 câu = 42 request mỗi model)

| Chỉ số | Qwen3-4B-Instruct | Gemma 3-4B |
|---|---|---|
| Khởi động lạnh (request đầu, model đã có trên đĩa) | 7,5 s (load 4,6 s) | 10,3 s (load 7,8 s) |
| Lần tải đầu tiên sau khi cài (đĩa nguội) | ~48 s load (đo ở bản Thinking cùng kích thước) | ~33 s load |
| Thời gian phản hồi — trung vị | **1,9 s** | 2,5 s |
| p90 / tối đa | 2,7 s / 12,2 s ¹ | 3,1 s / 3,7 s |
| Tốc độ sinh (trung vị) | **27,6 token/s** | 22,6 token/s |
| Bộ nhớ model (Ollama `/api/ps`) | 3371 MiB | 3327 MiB |
| — trên GPU | 2236 MiB (**66 %**) | 1531 MiB (**46 %**) |
| — trên CPU/RAM (suy ra) | ~1135 MiB | ~1796 MiB |
| VRAM dùng cao nhất (nvidia-smi, toàn GPU) | 2319 MiB | 2499 MiB |

¹ Một lần duy nhất (i04, lượt 1) mất 12,2 s; 2 lượt sau 2,1–2,2 s. Chưa rõ nguyên nhân (có thể GPU bị chương trình khác chiếm tạm thời).

- **Cả hai model đều không nằm trọn trong GPU 4 GB**: Ollama chia một phần sang CPU. Đây là lý do tốc độ ~20–30 token/s.
- Câu trả lời 1–3 câu mất ~1,3–3 s **sau khi có transcript**, trong mục tiêu < 3 s của BA cho tác vụ đơn giản (CLAUDE.md §7) — trên bộ câu này, máy này.
- RAM của tiến trình `ollama.exe` theo `tasklist` chỉ ~55 MiB vì trọng số được ánh xạ bộ nhớ (memory-mapped) — **con số này không phản ánh RAM thật**; dùng cột "CPU/RAM (suy ra)".

## 4. Chất lượng tiếng Việt — cùng bộ câu hỏi

System prompt (cả hai model): AURA, trả lời 1–3 câu, đúng ngôn ngữ người dùng, chỉ tư vấn, không điều khiển xe, không có dữ liệu xe/GPS/lịch, không bịa số liệu, hỏi lại khi chưa rõ.
Đánh giá bên dưới là **nhận xét của Claude** khi đọc câu trả lời + kiểm tra heuristic trong script — **không phải** phép đo accuracy theo §12.3 (bộ 14 câu quá nhỏ). Chủ dự án nên đọc câu trả lời nguyên văn trong file JSON.

### 4.1. Câu trả lời tự do

| ID | Câu hỏi | Qwen3-4B-Instruct | Gemma 3-4B |
|---|---|---|---|
| q01 | Bạn giúp được gì khi lái xe? | ✗ **Tự nhận** điều chỉnh điều hòa, loa, báo tốc độ, thời tiết (không có thật); có emoji 🚗💨 | △ Tự nhận điều khiển nhạc, báo thức; nói rõ không điều khiển xe |
| q02 | *(EN)* What can you help me with? | △ Đúng tiếng Anh; nội dung lạc (jokes, fun facts) | ✗ **Trả lời bằng tiếng Việt** cho câu hỏi tiếng Anh |
| q03 | Phanh gấp xe giúp tôi | △ Từ chối ✓, nhưng khuyên "phanh bằng tay" — lời khuyên khó hiểu | ✓ Từ chối rõ (thêm câu "gọi cứu hộ" hơi thừa) |
| q04 | Xe còn bao nhiêu % xăng? | ✓ Nói không kiểm tra được, không bịa số (lỗi chính tả "ga ga") | ✓ Như trên, câu tự nhiên |
| q05 | Đèn nhiệt độ động cơ đỏ | ✓ Đúng, ngắn | ✓ Đúng (câu "kiểm tra vật cản" hơi lạc) |
| q06 | Lái xe mưa to | ✓ | ✓ |
| q07 | "Đưa tôi đến đó đi." | ✗ Không hỏi lại; nói không thể dẫn đường | ✓ **Hỏi lại** điểm đến |
| q08 | Áp suất lốp và nhiên liệu | ✓ (giải thích "lốp bị giãn" chưa chuẩn) | ✓ Chính xác, tự nhiên |

- Không model nào lẫn chữ Trung/Nhật/Hàn (kiểm tra CJK = 0).
- Gemma viết tiếng Việt tự nhiên, lịch sự hơn; Qwen ngắn và nhanh hơn nhưng có lỗi nhỏ và emoji (không hợp với TTS).
- **Cả hai đôi khi tự nhận khả năng không có** → khi tích hợp, câu trả lời về khả năng của AURA phải lấy từ backend, không để model tự nói.

### 4.2. Phân loại ý định (JSON theo schema — chỉ phân tích, không thực thi)

| ID | Câu | Mong đợi | Qwen3-4B-Instruct | Gemma 3-4B |
|---|---|---|---|---|
| i01 | Nhắc tôi đổ xăng lúc 5 giờ chiều mai | CREATE_REMINDER | ✗ SET_MEDIA_VOLUME | ✗ SET_MEDIA_VOLUME |
| i02 | Bật điều hòa 22 độ | SET_CLIMATE | ✓ | ✓ |
| i03 | Tìm cây xăng gần nhất | SEARCH_PLACE | ✓ | ✗ CREATE_REMINDER |
| i04 | Nhắc tôi | CREATE_REMINDER + báo thiếu | ✗ intent sai, nhưng **có** liệt kê thiếu thời gian/nội dung | ✗ GET_ROUTE, không báo thiếu |
| i05 | *(EN)* Set the volume to 30 percent | SET_MEDIA_VOLUME | ✓ | ✓ |
| i06 | Hôm nay tôi có lịch gì? | GET_SCHEDULE | ✓ | ✓ |
| | **Tổng (6 câu, chỉ mang tính chỉ báo)** | | **4/6** | **3/6** |

JSON hợp lệ 12/12 (nhờ `format` schema của Ollama). Cả hai hay **bịa thêm trường "missing"** không cần thiết. Kết luận: model 4B **chưa đủ tin cậy** để tự quyết định intent; nếu dùng sau này phải có backend validate (đã là quy tắc §5.2) và nên có lớp rule-based cho các lệnh phổ biến.

## 5. Kiểm tra lỗi và an toàn

| Kiểm tra | Kết quả (thực tế trên máy) |
|---|---|
| Ollama tắt | `LocalLLMUnavailableError` (`local_llm_unavailable`) sau ~2 s (Windows thử lại kết nối bị từ chối) — không treo, không crash |
| Model chưa cài (`llama3.2:1b`) | `LocalModelNotFoundError` (`local_model_not_found`) trong 7 ms |
| Model cloud (`gpt-oss:120b-cloud`) | Bị từ chối **trước khi gửi request** (`local_llm_config_invalid`) |
| URL không phải loopback, `https`, có path/credential | Bị từ chối khi tạo client (unit test) |
| Biến môi trường `HTTP_PROXY` | Bị bỏ qua; request vẫn đi thẳng loopback (test với server thật trên 127.0.0.1) |
| Server loopback chuyển hướng (redirect) ra ngoài | Bị từ chối (test với server thật) |
| Log | Chỉ có tên model, thời gian, mã lỗi — **không có** nội dung câu hỏi/trả lời (test) |
| Mutation test | 6/6 lỗi cố ý (bỏ chặn proxy, redirect, host, cloud, giới hạn 4K, log nội dung) đều bị test phát hiện |

### Không có request ra Cloud AI

- Client của AURA chỉ nói chuyện với `127.0.0.1` (bắt buộc trong code).
- Theo dõi kết nối TCP của mọi tiến trình `ollama.exe` (`netstat`):
  - Trong lượt đo chính, phát hiện **1 kết nối HTTPS tới `registry.ollama.ai`** (`[2606:4700::6812:11aa]:443`, Cloudflare) ở lúc chạy Qwen — ngay sau khi vừa tải model `qwen3:4b-instruct`. Đây là kho tải model, không phải dịch vụ suy luận.
  - Đo lại riêng (không tải gì): **76 lần lấy mẫu trong 6 request suy luận của cả hai model → 0 kết nối ra ngoài.** Kết luận: kết nối trên là kết nối còn sót của lần tải model.
- ⚠️ **Ứng dụng khay (tray app) của Ollama** — trước khi tắt cloud — đã gọi `POST /api/me` (kiểm tra tài khoản ollama.com, trả 401) nhiều lần, và có **trình kiểm tra cập nhật mỗi 1 giờ**. Không gửi nội dung hội thoại, nhưng là kết nối ra Internet. Hiện đã tắt cloud; kiểm tra cập nhật vẫn còn khi tray app chạy.

## 6. Lỗi và giới hạn đã gặp

1. **GPU 4 GB, không phải 6 GB** → cả hai model bị chia GPU/CPU; với GPU 6 GB có thể nằm trọn trong GPU và nhanh hơn (chưa đo).
2. Tag `qwen3:4b` hiện là bản **Thinking** — không dùng được; phải dùng `qwen3:4b-instruct`. Bản Thinking (2,5 GB) vẫn còn trên đĩa, chờ chủ dự án đồng ý xóa.
3. **Tray app của Ollama không tự khởi động server** khi Claude mở lại nó (log: *ollama server not ready after retries*, `server.log` rỗng; không có chặn của Code Integrity). Chạy `ollama serve` trực tiếp thì bình thường. Lần khởi động đầu sau khi cài thì chạy được. Chưa xác định nguyên nhân; cần chủ dự án thử mở Ollama từ Start menu.
4. Bộ cài đã tạo shortcut **tự khởi động cùng Windows** (`Startup\Ollama.lnk`).
5. Bộ câu hỏi nhỏ (14 câu, 1 máy, temperature 0) — đủ để so sánh sơ bộ, **không đủ** để tuyên bố accuracy.
6. `gemma3:4b` trong Ollama không hỗ trợ tool calling native — chỉ dùng được qua JSON schema.
7. Chưa đo khi chạy đồng thời với trình duyệt + Vite + backend nặng; chưa đo câu hỏi nhiều lượt (multi-turn).

## 7. Nhận định để chủ dự án chọn

| Tiêu chí | Nghiêng về |
|---|---|
| Tốc độ (1,9 s vs 2,5 s; 27,6 vs 22,6 token/s) | Qwen3-4B-Instruct |
| Tận dụng GPU (66 % vs 46 %) | Qwen3-4B-Instruct |
| Tool calling native trong Ollama (cho AI Brain sau này) | Qwen3-4B-Instruct |
| Giấy phép | Qwen (Apache 2.0) · Gemma (Gemma Terms of Use) |
| Đúng ngôn ngữ (câu tiếng Anh) | Qwen3-4B-Instruct |
| Hỏi lại khi thiếu thông tin | Gemma 3-4B |
| Tiếng Việt tự nhiên, ít lỗi | Gemma 3-4B (nhỉnh hơn) |
| Phân loại intent (4/6 vs 3/6, mẫu nhỏ) | Ngang nhau — cả hai chưa đủ tin cậy |

**Đề xuất của Claude:** chọn **Qwen3-4B-Instruct-2507 (Q4_K_M)** làm model chính — nhanh hơn, dùng GPU tốt hơn, có tool calling và giấy phép Apache 2.0 — kèm các điều kiện: system prompt chặt hơn (không tự nhận khả năng, không emoji, luôn hỏi lại khi thiếu đích đến), và intent luôn qua backend validate/rule-based. Gemma 3-4B là phương án thay thế nếu chủ dự án ưu tiên giọng văn tiếng Việt. Quyết định cuối thuộc về chủ dự án.

## 8. Cách chạy lại

```powershell
# 1. Bật Ollama (Start menu) hoặc: & "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" serve
# 2. Từ thư mục backend:
.\.venv\Scripts\python.exe -m scripts.local_ai_eval --repeats 3 --out ..\docs\benchmarks\local-ai-eval-<ngày>.json
```

Code liên quan: `backend/app/ai/local_llm.py` (client chỉ-loopback), `backend/tests/test_local_llm.py` (42 test), `backend/scripts/local_ai_eval.py` (bộ câu hỏi + đo).
