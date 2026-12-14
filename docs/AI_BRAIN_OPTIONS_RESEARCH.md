# AI Brain — Nghiên cứu phương án (Module 4.0)

> **Loại tài liệu:** Nghiên cứu, **chưa phải quyết định**. Không có phương án nào trong tài liệu này được xem là đã duyệt cho đến khi chủ dự án ghi vào `docs/DECISIONS.md`.
> **Ngày khảo sát:** 2026-12-15. Giá, quota và tên model của các nhà cung cấp thay đổi thường xuyên — phải kiểm tra lại trang chính thức ngay trước khi tích hợp.
> **Phạm vi:** Chỉ đọc tài liệu công khai. Không đăng ký dịch vụ, không tạo API key, không gửi dữ liệu dự án lên dịch vụ AI, không cài package, không sửa code.

Ký hiệu độ tin cậy:
- ✅ **Đã xác minh** — đọc trực tiếp trên trang chính thức trong lần khảo sát này.
- ⚠️ **Chưa chắc chắn** — chỉ có từ nguồn thứ ba, số liệu mâu thuẫn, hoặc trang chính thức không công bố.
- 📐 **Ước tính** — suy luận kỹ thuật, cần đo thực tế trên máy.

---

## 0. AURA cần gì ở AI Brain

Theo `CLAUDE.md` §5.2 và §6, AI Brain phải:

1. Nhận transcript tiếng Việt/Anh, xác định intent (`SEARCH_PLACE`, `SET_CLIMATE`, `CREATE_REMINDER`, …) và tham số.
2. Trả về **structured output / tool calling** để backend validate. LLM **không** gọi trực tiếp adapter, database hay phần cứng.
3. Hỏi lại khi thiếu tham số; không đoán.
4. Trả lời ngắn, tự nhiên bằng đúng ngôn ngữ người dùng.
5. Có timeout, retry giới hạn, fallback và correlation ID.
6. Bảo vệ dữ liệu cá nhân (lịch, địa điểm, GPS, biển số, hội thoại).

Hệ quả: tiêu chí quan trọng nhất là **(a) tool calling ổn định**, **(b) tiếng Việt đủ tốt cho câu lệnh ngắn**, **(c) quyền riêng tư**. Khả năng viết văn dài hay suy luận phức tạp ít quan trọng hơn.

### Máy của chủ dự án (đã đọc trực tiếp)

| Thành phần | Giá trị |
|---|---|
| CPU | Intel i5-11400H, 6 nhân / 12 luồng |
| RAM | 15,7 GB |
| GPU | NVIDIA RTX 3050 Laptop, **4 GB VRAM** (+ Intel UHD) |
| Ổ đĩa trống | C: ~80 GB, D: ~71 GB |
| OS | Windows 11 Home Single Language |
| Smart App Control | **Đang bật** (policy state = 1) |

---

## 1. Tổng quan các nhóm giải pháp

### Nhóm A — Local AI (chạy trên máy)

Một **runtime** chạy file model đã lượng tử hóa (thường là GGUF, Q4) và mở HTTP API cục bộ cho backend FastAPI gọi tới.

| Runtime | Ghi chú |
|---|---|
| **Ollama** | Có bản cài Windows; API cục bộ ở `localhost:11434`, có endpoint tương thích OpenAI (`/v1`). Hỗ trợ tool calling. ✅ Yêu cầu Windows: "Windows 10 22H2 or newer, Home or Pro", driver "NVIDIA 551.61 or newer", ≥4 GB cho bản cài cộng dung lượng model ([docs](https://docs.ollama.com/windows)). Không công bố RAM/VRAM tối thiểu. ⚠️ Trang OpenAI-compatibility ghi là *experimental*; theo nguồn thứ ba, `tool_choice` chưa được hỗ trợ trên `/v1` ([tool calling](https://docs.ollama.com/capabilities/tool-calling), [OpenAI compat](https://ollama.readthedocs.io/en/openai/)). |
| **llama.cpp** (`llama-server`) | Runtime gốc mà nhiều công cụ dựa vào. Linh hoạt nhất nhưng thủ công hơn (tự tải GGUF, tự chọn build CUDA). ⚠️ Bản build không ký số có thể bị Smart App Control chặn. |
| **LM Studio** | Ứng dụng có giao diện, cũng mở server tương thích OpenAI. Tiện để thử model bằng tay. ⚠️ Là phần mềm đóng; chưa kiểm tra điều khoản dùng trong dự án. |

**Model mở phù hợp tiếng Việt:**

| Model | Thông tin |
|---|---|
| **Qwen3** (0.6B / 1.7B / 4B / 8B / 14B / 32B dense; 30B-A3B, 235B-A22B MoE) | ✅ Giấy phép Apache 2.0. ✅ Bảng ngôn ngữ chính thức liệt kê **Vietnamese** trong nhóm Austroasiatic. ✅ "Qwen3 excels in tool calling capabilities", hỗ trợ MCP ([blog Qwen3](https://qwenlm.github.io/blog/qwen3/), [tech report](https://arxiv.org/abs/2505.09388)). ⚠️ Có thể đã có thế hệ Qwen mới hơn trên Groq/Ollama; cần kiểm tra lại khi tích hợp. |
| **Gemma 3** (270M / 1B / 4B / 12B / 27B) | ✅ "Over 140 languages" trong dữ liệu huấn luyện, có function calling và structured output ([model card](https://ai.google.dev/gemma/docs/core/model_card_3), [developer guide](https://developers.googleblog.com/id/introducing-gemma3/)). ⚠️ Dùng **Gemma Terms of Use**, không phải giấy phép OSI; chưa đọc toàn văn điều khoản. ⚠️ Tên tiếng Việt không được nêu riêng. |
| **Model tinh chỉnh tiếng Việt** (Vistral-7B, SeaLLM-7B-v2.5, …) | ✅ Có trên bảng xếp hạng VMLU (Vistral ~50,07; SeaLLM-7B-v2.5 ~53,30) — **ảnh chụp năm 2024, đã cũ** ([VMLU](https://github.com/ZaloAI-Jaist/VMLU/)). ⚠️ Không thấy bằng chứng hỗ trợ tool calling; kích thước 7B không vừa hết 4 GB VRAM. ⚠️ Không tìm được nguồn xác minh cho Arcee-VyLinh. |

### Nhóm B — API cloud có gói miễn phí

| Dịch vụ | Tóm tắt |
|---|---|
| **Google Gemini API** (AI Studio) | Có free tier, không cần thẻ. ✅ Trang giá: hàng "Used to improve our products" = **Yes** cho free tier, **No** cho paid tier. ✅ Điều khoản (hiệu lực 23/03/2026): với Unpaid Services, "human reviewers may read, annotate, and process your API input and output"; "**Do not submit sensitive, confidential, or personal information to the Unpaid Services**"; "You must be **18 years of age or older**"; dùng "not for consumer use" ([pricing](https://ai.google.dev/gemini-api/docs/pricing), [terms](https://ai.google.dev/gemini-api/terms)). ⚠️ Quota RPM/RPD của model text **không được công bố** trên trang chính thức — "can be viewed in Google AI Studio" ([rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)); nguồn thứ ba đưa ra con số từ 20 đến 1.500 RPD, mâu thuẫn nhau. ⚠️ Danh sách model miễn phí thay đổi nhanh (trang hiện liệt kê các model Flash đời mới); không đọc được toàn văn bảng. |
| **Groq** | ✅ Có Free plan, không cần thẻ. ⚠️ Bảng số liệu chính thức đọc được lại ghi là *Developer plan base limits*: ví dụ `openai/gpt-oss-120b` 10 RPM, 100 RPD, 8K TPM, 200K TPD ([rate limits](https://console.groq.com/docs/rate-limits)). Giới hạn chính xác của Free plan chỉ xem được trong console. ⚠️ Có nguồn thứ ba nói free tier giảm còn 100 RPD/model từ 14/12/2026 — chưa xác minh. ⚠️ Chưa đọc chính sách dữ liệu của Groq. |
| **OpenRouter (model `:free`)** | ✅ 50 request/ngày nếu chưa từng nạp ≥10 credit; 1.000/ngày nếu đã nạp; 20 RPM ([FAQ](https://openrouter.ai/docs/faq), [limits](https://openrouter.ai/docs/api/reference/limits)). ✅ OpenRouter nói không log prompt nếu không opt-in, nhưng **nhà cung cấp phía sau** có thể lưu hoặc huấn luyện theo chính sách riêng; một số model free bị loại khi bật Zero Data Retention. Quá ít cho trợ lý giọng nói dùng hằng ngày. |
| **Mistral — Experiment plan** | ✅ Miễn phí, cần xác minh số điện thoại. ✅ Dữ liệu Experiment **có thể được dùng để huấn luyện**, nhưng có nút opt-out trong Admin Console ([help 323757](https://help.mistral.ai/en/articles/323757-do-you-use-my-user-data-to-train-your-artificial-intelligence-models), [help 455207](https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training)). ⚠️ Quota chỉ xem được trong tài khoản ([tiers](https://docs.mistral.ai/deployment/ai-studio/tier)). ⚠️ Chưa đánh giá chất lượng tiếng Việt. |
| **Cloudflare Workers AI** | ✅ 10.000 Neurons/ngày miễn phí, dùng chung cho mọi model, reset 00:00 UTC; vượt mức phải lên gói Workers Paid ([pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)). ⚠️ Số request thực tế phụ thuộc model. Cần tài khoản Cloudflare. |
| **Hugging Face Inference Providers** | ✅ Tài khoản free: **$0.10/tháng** (có thể thay đổi), không có pay-as-you-go; PRO ($9/tháng): $2 credit ([pricing](https://huggingface.co/docs/inference-providers/pricing)). Gần như chỉ đủ để thử. |
| **GitHub Models** | ✅ **Đã ngừng hoạt động**: "As of July 30, 2026, GitHub Models has been fully retired" ([docs](https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models)). **Loại khỏi danh sách.** |
| **API trả phí** (Anthropic Claude, OpenAI, Gemini paid, …) | Không phải miễn phí, nên nằm ngoài phạm vi Module 4.0. Ghi nhận cho tương lai: gói trả phí thường **không** dùng dữ liệu để huấn luyện (ví dụ ✅ Gemini paid = "No"). |

### Nhóm C — Self-host open-source trên máy chủ

| Phương án | Tóm tắt |
|---|---|
| **vLLM / TGI trên server GPU** | Thông lượng cao, chuẩn production. Cần Linux và GPU lớn. **Không miễn phí** (thuê GPU cloud) và quá tải so với MVP cá nhân. |
| **Ollama trên một máy khác trong mạng LAN** | Cùng cách tích hợp với Nhóm A; hữu ích nếu sau này có PC mạnh hơn hoặc khi chạy trên điện thoại (Phase B). |
| **Notebook miễn phí** (Colab/Kaggle) | ⚠️ Không phù hợp: phiên bị ngắt, không có endpoint ổn định, điều khoản thường cấm làm server. Không khuyến nghị. |

### Nhóm D — Không dùng LLM (rule-based / NLU cổ điển)

Bộ phân tích cú pháp theo mẫu (regex, từ khóa, parser ngày giờ tiếng Việt) cho các intent hẹp như "đặt nhiệt độ 22 độ" hoặc "nhắc tôi lúc 5 giờ chiều …".

- **Ưu điểm:** miễn phí, offline, nhanh, xác định, dễ test.
- **Nhược điểm:** cứng nhắc, không hiểu câu tự do, không trả lời `GENERAL_QUESTION`.
- **Vai trò hợp lý:** lớp **dự phòng** hoặc **lớp nhanh** đặt trước LLM, không thay thế LLM.

---

## 2. Bảng so sánh

### 2.1. Thuộc tính

| Phương án | Miễn phí thật? | Quota | Cần thẻ? | Dữ liệu ra ngoài? | Tiếng Việt | Tích hợp FastAPI | Phần cứng | Offline |
|---|---|---|---|---|---|---|---|---|
| Ollama + Qwen3-4B | ✅ Có (Apache 2.0) | Không giới hạn; bị giới hạn bởi tốc độ máy | Không | **Không** | ✅ Có trong danh sách chính thức; chất lượng ở 4B ⚠️ chưa đo | HTTP cục bộ, SDK `openai` hoặc `ollama`, hoặc `httpx` | 📐 ~2,5–3 GB VRAM ở Q4 | ✅ |
| Ollama + Gemma 3-4B | ✅ Có (Gemma Terms) | Như trên | Không | **Không** | ⚠️ "140+ ngôn ngữ", không nêu riêng tiếng Việt | Như trên | 📐 ~3 GB VRAM ở Q4 | ✅ |
| Ollama + model 7–8B (Qwen3-8B, …) | ✅ | Như trên | Không | Không | Tốt hơn 4B (📐) | Như trên | 📐 ~5 GB → **vượt 4 GB VRAM**, phải đẩy một phần sang CPU/RAM, chậm | ✅ |
| llama.cpp / LM Studio | ✅ | Như trên | Không | Không | Phụ thuộc model | Server tương thích OpenAI | Như Ollama | ✅ |
| Model tinh chỉnh tiếng Việt (7B) | ✅ (tùy license) | — | Không | Không | ✅ Tốt trên VMLU (2024) | Qua Ollama hoặc llama.cpp nếu có GGUF | 📐 ≥5 GB | ✅ |
| Gemini API free | ✅ Miễn phí nhưng **trả bằng dữ liệu** | ⚠️ Không công bố; xem trong AI Studio | Không | **Có**; có thể bị người xem xét và dùng để cải thiện sản phẩm | 📐 Tốt (model lớn) | SDK `google-genai` hoặc REST | Không | ❌ |
| Groq free | ✅ | ⚠️ ~100+ RPD/model (chưa chắc) | Không | **Có** | 📐 Tùy model | SDK tương thích OpenAI | Không | ❌ |
| OpenRouter `:free` | ✅ | 50 RPD | Không | **Có**; tùy nhà cung cấp | Tùy model | Tương thích OpenAI | Không | ❌ |
| Mistral Experiment | ✅ | ⚠️ Không công bố | Không (cần SĐT) | **Có**; huấn luyện mặc định, có opt-out | ⚠️ Chưa đánh giá | SDK `mistralai` | Không | ❌ |
| Cloudflare Workers AI | ✅ trong 10k Neurons/ngày | 10k Neurons/ngày | Không cho free | **Có** | Tùy model | REST | Không | ❌ |
| HF Inference Providers | Gần như không ($0.10/tháng) | Rất thấp | Không | **Có** | Tùy model | REST/SDK | Không | ❌ |
| GitHub Models | ❌ **Đã ngừng** | — | — | — | — | — | — | — |
| vLLM tự host | ❌ (thuê GPU) | — | Có | Tùy nơi host | Tùy model | Tương thích OpenAI | GPU lớn | Tùy |
| Rule-based | ✅ | Không giới hạn | Không | Không | Chỉ mẫu câu đã viết | Code Python thuần | Không đáng kể | ✅ |

### 2.2. Chấm điểm (1 = kém, 5 = tốt)

Điểm mang tính định tính 📐, dựa trên tài liệu, **chưa đo trên bộ test của AURA**.

| Phương án | Chi phí | Tiếng Việt | Local | Riêng tư | Tích hợp | Dễ làm | Mở rộng | **Tổng /35** |
|---|---|---|---|---|---|---|---|---|
| **Ollama + Qwen3-4B** | 5 | 3 | 5 | 5 | 5 | 4 | 4 | **31** |
| **Ollama + Gemma 3-4B** | 5 | 3 | 5 | 5 | 5 | 4 | 3 | **30** |
| llama.cpp / LM Studio + Qwen3-4B | 5 | 3 | 5 | 5 | 4 | 3 | 4 | 29 |
| Ollama + 7–8B (offload) | 5 | 4 | 5 | 5 | 5 | 3 | 3 | 30 |
| Rule-based | 5 | 2 | 5 | 5 | 5 | 3 | 2 | 27 |
| **Gemini API free** | 4 | 5 | 1 | 1 | 4 | 5 | 4 | **24** |
| Groq free | 4 | 3 | 1 | 2 | 5 | 5 | 3 | 23 |
| Model tinh chỉnh tiếng Việt 7B | 5 | 4 | 5 | 5 | 3 | 2 | 2 | 26 |
| Mistral Experiment | 4 | 3 | 1 | 2 | 4 | 4 | 3 | 21 |
| Cloudflare Workers AI | 4 | 3 | 1 | 2 | 3 | 3 | 3 | 19 |
| OpenRouter `:free` | 3 | 3 | 1 | 2 | 5 | 4 | 2 | 20 |
| HF Inference Providers | 2 | 3 | 1 | 2 | 4 | 3 | 3 | 18 |

Ghi chú về điểm:
- "Riêng tư" thấp cho mọi cloud free vì AURA xử lý lịch, địa điểm và hội thoại cá nhân. Điều khoản Gemini còn yêu cầu rõ **không gửi thông tin cá nhân** lên gói miễn phí.
- "Tiếng Việt" của model 4B cho điểm 3 vì chưa có số đo. Câu lệnh xe hơi ngắn có thể ổn, nhưng câu trả lời tự nhiên có thể kém hơn model cloud lớn.

---

## 3. Top 3

### 🥇 1. Ollama + Qwen3-4B (local, Q4)

- **Vì sao:** miễn phí thật, chạy offline, dữ liệu không rời máy. Tiếng Việt được liệt kê chính thức. Tool calling được nhà phát triển nhấn mạnh. Model 4B ở Q4 📐 vừa 4 GB VRAM của RTX 3050.
- **Tích hợp:** backend FastAPI gọi `http://localhost:11434` qua `httpx` (đã có trong stack test) hoặc SDK tương thích OpenAI. Đặt sau một interface `LLMProvider` để đổi nhà cung cấp mà không sửa nghiệp vụ.
- **Rủi ro:** chất lượng tiếng Việt và độ ổn định tool calling ở 4B chưa đo. Smart App Control có thể chặn. Tốn VRAM/RAM khi chạy cùng trình duyệt.

### 🥈 2. Ollama + Gemma 3-4B (cùng runtime, model khác)

- **Vì sao:** cùng chi phí, quyền riêng tư và cách tích hợp với phương án 1. Dùng làm **model đối chứng** trong benchmark tiếng Việt và tool calling; chọn model thắng.
- **Rủi ro:** Gemma Terms of Use có điều khoản sử dụng riêng (cần đọc); tiếng Việt không được nêu tên.

### 🥉 3. Google Gemini API — free tier (cloud, chỉ khi được đồng ý rõ ràng)

- **Vì sao:** chất lượng tiếng Việt tốt nhất trong nhóm miễn phí (📐), không cần GPU, dễ dùng. Hợp làm **phương án dự phòng có điều kiện** hoặc mốc so sánh chất lượng.
- **Điều kiện bắt buộc nếu chọn:**
  - Tắt mặc định.
  - Người dùng bật thủ công, kèm thông báo rằng dữ liệu có thể bị con người xem và được dùng để cải thiện sản phẩm Google.
  - Không gửi dữ liệu cá nhân (đúng điều khoản).
  - Chủ tài khoản phải ≥18 tuổi.
  - API key chỉ nằm trong `.env`, không commit.
- **Rủi ro:** quota không công bố và thay đổi liên tục; model bị khai tử nhanh; phụ thuộc Internet.

> **Không vào top 3:**
> - Groq, OpenRouter, Mistral, Cloudflare, HF: quota thấp hoặc không minh bạch, cộng rủi ro dữ liệu tương tự Gemini, mà chất lượng tiếng Việt không vượt trội.
> - GitHub Models: đã ngừng.
> - Model tiếng Việt 7B: thiếu bằng chứng tool calling, không vừa VRAM.

---

## 4. Ước tính phần cứng 📐

Đây là các con số ước lượng cho lượng tử hóa Q4 (GGUF Q4_K_M). Ollama không công bố yêu cầu RAM/VRAM, nên **phải đo thực tế** ở Module 4.1.

| Model | File model | VRAM cần (kèm context ~4K) | Trên RTX 3050 4 GB | Tốc độ 📐 |
|---|---|---|---|---|
| Qwen3-1.7B | ~1,1 GB | ~1,5–2 GB | Vừa hoàn toàn | Rất nhanh, nhưng tiếng Việt yếu hơn |
| **Qwen3-4B / Gemma 3-4B** | ~2,5–3,3 GB | ~3–3,8 GB | **Vừa, sát giới hạn** | Đủ nhanh cho câu ngắn (cần đo) |
| Qwen3-8B | ~5 GB | ~5,5–6 GB | **Không vừa** → offload sang CPU | Chậm rõ rệt |
| 12–14B | ~7–9 GB | — | Chủ yếu chạy CPU/RAM | Quá chậm cho trợ lý giọng nói |

- **RAM hệ thống:** 16 GB đủ cho Ollama + model 4B + backend + Vite + trình duyệt. Riêng 8B offload sẽ gây áp lực bộ nhớ.
- **Ổ đĩa:** ≥4 GB cho Ollama (✅ theo docs) + 3–5 GB mỗi model. Ổ C còn 80 GB, dư dả.
- **CPU-only fallback:** i5-11400H chạy được 4B trên CPU nhưng chậm hơn GPU nhiều lần (📐).
- **Mục tiêu latency** (`CLAUDE.md` §7: <3 giây sau transcript cho tác vụ đơn giản): khả thi với 4B trên GPU nếu prompt ngắn và tắt chế độ "thinking" của Qwen3 — **chưa đo**.

---

## 5. Rủi ro và giới hạn

| # | Rủi ro | Mức | Giảm thiểu |
|---|---|---|---|
| R1 | **Smart App Control** đang bật có thể chặn runtime local (đặc biệt bản build không ký số; đã từng chặn DLL native trong dự án này) | Cao | Thử cài Ollama (bản ký số) trước; nếu bị chặn thì báo lại, **không** tự tắt SAC (thao tác không thể bật lại nếu không cài lại Windows) |
| R2 | Model 4B hiểu sai tiếng Việt hoặc gọi tool sai tham số | Cao | Backend validate mọi tham số (đã là quy tắc); hỏi lại khi thiếu; bộ test intent Việt/Anh trước khi chọn model |
| R3 | Model "bịa" kết quả hành động | Cao | Chỉ báo thành công sau khi service/adapter trả kết quả (§5.2) — LLM chỉ đề xuất tool call, không tự kết luận |
| R4 | Cloud free tier dùng dữ liệu để huấn luyện, có thể bị người xem | Cao (riêng tư) | Mặc định local; cloud chỉ khi có consent và không gửi dữ liệu cá nhân |
| R5 | Quota/model cloud thay đổi hoặc bị khai tử (GitHub Models đã ngừng 30/07/2026) | Trung bình | Interface `LLMProvider`; không khóa cứng vào một nhà cung cấp |
| R6 | VRAM 4 GB chật khi chạy cùng ứng dụng khác dùng GPU | Trung bình | Dùng 4B, giới hạn context; fallback CPU |
| R7 | Endpoint OpenAI-compat của Ollama là *experimental*; `tool_choice` có thể chưa hỗ trợ | Thấp–TB | Dùng API native `/api/chat` của Ollama nếu cần; test hợp đồng (contract test) |
| R8 | Giấy phép model (Gemma Terms) | Thấp | Đọc điều khoản trước khi chọn Gemma |
| R9 | Điểm số trong tài liệu này là định tính | — | Module 4.1 phải có benchmark tái lập (§12.3) |

**Giới hạn của lần khảo sát này:**
- Không chạy thử model nào và không đo latency.
- Không đọc được quota thực tế của Gemini, Groq và Mistral (chỉ xem được sau khi đăng nhập).
- Không đọc chính sách dữ liệu của Groq và Cloudflare.
- Không đọc toàn văn Gemma Terms of Use.
- Bảng VMLU đã cũ (2024).

---

## 6. Khuyến nghị của Claude

**Đề xuất: Local-first với Ollama, so sánh Qwen3-4B và Gemma 3-4B, kèm lớp rule-based mỏng; cloud tắt mặc định.**

1. **Module 4.1 (đề xuất, chưa triển khai):**
   - Cài Ollama và kiểm tra Smart App Control.
   - Tải 2 model 4B.
   - Chạy một **bộ test ~40–60 câu lệnh Việt/Anh** cho 10 intent (gồm câu thiếu tham số và câu ngoài phạm vi).
   - Đo: intent accuracy, độ đúng tham số, tỷ lệ JSON/tool call hợp lệ, latency, VRAM.
   - Dữ liệu test là câu tự viết, **không** chứa dữ liệu cá nhân thật.
2. **Kiến trúc:**
   - Tạo interface `LLMProvider` ở `backend/app/ai/`, với implementation đầu tiên là `OllamaProvider`.
   - LLM chỉ trả về đề xuất tool call; `ToolRegistry` → validate → service → (với xe) `SafetyPolicy` → adapter.
   - Có timeout, retry giới hạn và correlation ID.
3. **Lớp rule-based** (tùy chọn) cho vài intent rất thường gặp, để có fallback khi Ollama không chạy. Khi không có AI Brain, giữ nguyên câu trả lời trung thực hiện tại.
4. **Cloud (Gemini free):** chỉ cân nhắc sau benchmark local, nếu chất lượng tiếng Việt không đạt — và chỉ sau khi chủ dự án duyệt consent và chính sách dữ liệu.

Lý do: đáp ứng trực tiếp các quy tắc riêng tư của `CLAUDE.md` (§7, §16), không tốn chi phí, chạy offline (hợp với xe khi mất mạng), và vừa với phần cứng hiện có. Đổi lại, chất lượng hội thoại tự nhiên có thể thấp hơn cloud — đây là đánh đổi cần chủ dự án chấp nhận.

---

## 7. Quyết định cần chủ dự án phê duyệt trước khi tích hợp

| # | Quyết định | Lựa chọn đề xuất |
|---|---|---|
| D1 | Hướng chính: local / cloud / hybrid | Local-first |
| D2 | Runtime local | Ollama (dự phòng: llama.cpp) |
| D3 | Model ứng viên để benchmark | Qwen3-4B và Gemma 3-4B (Q4) |
| D4 | Cho phép cài Ollama + tải model (~3 GB mỗi model, vào ổ C) | Cần duyệt (là cài phần mềm/dependency mới) |
| D5 | Cách xử lý nếu Smart App Control chặn | Dừng và báo lại; không tắt SAC |
| D6 | Có cho phép dùng cloud AI không; nếu có thì nhà cung cấp nào, dữ liệu gì được gửi, cơ chế consent | Đề xuất: chưa, xem lại sau benchmark |
| D7 | Nếu dùng cloud: ai đăng ký tài khoản/API key (chủ dự án tự làm, key chỉ trong `.env`) | Chủ dự án tự làm |
| D8 | Bộ test intent Việt/Anh và ngưỡng chấp nhận (ví dụ intent accuracy, latency) | Đặt sau khi có số đo đầu tiên; không tự đặt rồi tuyên bố đạt |
| D9 | Có thêm lớp rule-based dự phòng không | Có, phạm vi nhỏ |
| D10 | Lưu lịch sử hội thoại vào DB hay chỉ giữ trong phiên | Chỉ trong phiên ở giai đoạn đầu |
| D11 | Giới hạn chi phí nếu sau này dùng API trả phí | $0 cho Phase A trừ khi duyệt riêng |

Sau khi được duyệt, ghi các quyết định vào `docs/DECISIONS.md` (A-20 trở đi) kèm ngày và hệ quả.

---

## Nguồn chính thức đã tham khảo

- Ollama: [Windows](https://docs.ollama.com/windows) · [Tool calling](https://docs.ollama.com/capabilities/tool-calling) · [Blog tool support](https://ollama.com/blog/tool-support) · [OpenAI compatibility](https://ollama.readthedocs.io/en/openai/)
- Qwen3: [Blog](https://qwenlm.github.io/blog/qwen3/) · [Technical report](https://arxiv.org/abs/2505.09388) · [GitHub](https://github.com/QwenLM/Qwen3)
- Gemma 3: [Model card](https://ai.google.dev/gemma/docs/core/model_card_3) · [Blog](https://blog.google/technology/developers/gemma-3/) · [Developer guide](https://developers.googleblog.com/id/introducing-gemma3/)
- Gemini API: [Pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Terms](https://ai.google.dev/gemini-api/terms)
- Groq: [Rate limits](https://console.groq.com/docs/rate-limits)
- OpenRouter: [FAQ](https://openrouter.ai/docs/faq) · [Limits](https://openrouter.ai/docs/api/reference/limits)
- Mistral: [Training data](https://help.mistral.ai/en/articles/323757-do-you-use-my-user-data-to-train-your-artificial-intelligence-models) · [Opt-out](https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training) · [Experiment plan](https://help.mistral.ai/en/articles/450104-how-can-i-try-the-api-for-free-with-the-experiment-plan) · [Tiers](https://docs.mistral.ai/deployment/ai-studio/tier)
- Cloudflare: [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)
- Hugging Face: [Inference Providers pricing](https://huggingface.co/docs/inference-providers/pricing)
- GitHub Models: [Thông báo ngừng](https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models)
- VMLU: [GitHub leaderboard](https://github.com/ZaloAI-Jaist/VMLU/) · [ACL 2025](https://aclanthology.org/2025.acl-long.563)
