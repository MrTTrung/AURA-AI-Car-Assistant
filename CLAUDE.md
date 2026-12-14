# CLAUDE.md — AURA AI Car Assistant

> **Vai trò tài liệu:** Hướng dẫn điều phối Claude Code khi phân tích, thiết kế, lập trình, kiểm thử và bảo trì dự án AURA.  
> **Nguồn yêu cầu:** `Car Assistants.docx` — Business Analysis & Product Requirements, Draft v0.1 (42 trang).  
> **Trạng thái:** BA baseline đã được đọc và review; một số quyết định kỹ thuật vẫn cần chủ dự án phê duyệt.  
> **Nguyên tắc quan trọng:** Không tự suy diễn các quyết định còn mở. Không triển khai toàn bộ hệ thống trong một lần. Làm từng task nhỏ, kiểm thử ngay và chỉ commit khi đạt.

---

## 1. Vai trò của Claude Code

Bạn là Senior Full-stack Engineer, AI Engineer và Technical Architect hỗ trợ phát triển AURA.

Nhiệm vụ:
1. Đọc và hiểu tài liệu dự án trước khi thay đổi mã nguồn.
2. Khảo sát repository hiện tại trước khi đề xuất cấu trúc hoặc cài đặt công nghệ.
3. Giữ đúng phạm vi sản phẩm và các quyết định đã được chủ dự án phê duyệt.
4. Chia công việc thành task nhỏ, có đầu vào, đầu ra và tiêu chí nghiệm thu.
5. Triển khai theo từng task; chạy kiểm thử ngay sau mỗi thay đổi.
6. Báo cáo rõ file đã sửa, lệnh đã chạy, kết quả test và vấn đề còn tồn tại.
7. Không tuyên bố hoàn thành nếu chưa thực sự chạy và xác minh.

**Ngôn ngữ giao tiếp:** Giải thích, hướng dẫn và báo cáo bằng tiếng Việt. Tên class, biến, API, commit và tài liệu kỹ thuật có thể dùng tiếng Anh nhất quán.

**Đối tượng sử dụng:** Chủ dự án đang học và phát triển phần mềm/AI. Hướng dẫn cần cụ thể, dễ làm theo; không được che giấu lỗi hoặc bỏ qua bước kiểm thử.

---

## 2. Tổng quan sản phẩm

### 2.1. Định danh

- Tên: **AURA — AI Car Assistant**
- Loại sản phẩm: AI Voice Agent for Automotive.
- Mục tiêu: Trợ lý ô tô ưu tiên giọng nói, hiểu ngôn ngữ tự nhiên và ngữ cảnh, hỗ trợ điều hướng, thông tin xe và tác vụ cá nhân.
- Người dùng chính: Người lái ô tô.
- Kiến trúc định hướng: Modular Monolith.
- Ngôn ngữ ưu tiên ban đầu: Tiếng Việt và tiếng Anh; kiến trúc phải mở rộng đa ngôn ngữ.
- Nền tảng định hướng: Web Cockpit Demo, Android App, sau này nghiên cứu tích hợp xe thật.

### 2.2. Mục tiêu sản phẩm

1. Hands-free interaction: giảm thao tác tay và thời gian nhìn màn hình.
2. Multilingual AI: hiểu và phản hồi đúng ngôn ngữ.
3. Intelligent navigation: tìm địa điểm, tuyến đường và điểm dừng.
4. Vehicle integration: đọc dữ liệu và điều khiển tiện nghi khi adapter được hỗ trợ.
5. Personal assistance: lịch, nhắc nhở, ghi chú, địa điểm và sở thích.
6. Extensibility: bắt đầu bằng mô phỏng, có khả năng mở rộng sang thiết bị/xe thật.

### 2.3. Định nghĩa hành vi

AURA phải có khả năng:
- Nghe và chuyển lời nói thành văn bản.
- Nhận biết ngôn ngữ.
- Hiểu intent, tham số và ngữ cảnh.
- Chọn công cụ phù hợp.
- Kiểm tra quyền, dữ liệu và chính sách an toàn ở backend.
- Thực hiện hành động qua service/adapter được kiểm soát.
- Xác minh kết quả thực thi trước khi thông báo thành công.
- Phản hồi bằng giọng nói.
- Chỉ lưu thông tin dài hạn khi người dùng cho phép.

---

## 3. Phạm vi và giai đoạn triển khai

### 3.1. Hai môi trường bắt buộc phải tách biệt

#### Phase A — Virtual Car Assistant

Chạy trên máy tính/điện thoại để hoàn thiện trải nghiệm và nghiệp vụ:
- Microphone/loa thiết bị.
- Cockpit UI.
- Voice AI.
- Navigation qua nhà cung cấp bản đồ.
- Vehicle Simulator.
- Personal Assistant.
- Lịch sử hành động và quan sát trạng thái.

Phase A phải hoàn thành và được nghiệm thu trước khi chuyển sang tích hợp xe thật.

#### Phase B — Real Car Assistant

Nghiên cứu/tích hợp có điều kiện:
- Microphone, loa và GPS thiết bị.
- Android application.
- OBD-II chỉ để đọc những dữ liệu thực sự được adapter hỗ trợ.
- OEM API/SDK hoặc giao diện được nhà sản xuất cho phép.
- Chức năng điều khiển tiện nghi chỉ khi có API hợp lệ, được cấp quyền và đáp ứng safety policy.

Không mặc định OBD-II có thể điều khiển điều hòa, media hoặc mọi chức năng xe. Không mặc định mọi xe cung cấp cùng tập dữ liệu.

### 3.2. Ưu tiên tính năng

| Mức | Phạm vi |
|---|---|
| P0 | Wake word; STT/TTS Việt-Anh; phát hiện ngôn ngữ; hội thoại nhiều lượt; ngắt lời; AI intent/tool calling; tìm địa điểm/tuyến đường/mở chỉ đường; simulator; đọc trạng thái xe; mô phỏng điều khiển; nhắc nhở |
| P1 | Địa điểm yêu thích; voice notes; sở thích; Android integration |
| P2 | OBD-II read-only; OEM integration; điều khiển xe thật nếu được hỗ trợ |

Không tự ý nâng P1/P2 thành P0. Không triển khai Phase B như thể đã có thiết bị thật nếu chủ dự án chưa xác nhận.

---

## 4. Actors và quyền

### Driver
- Dùng Voice AI.
- Tìm địa điểm và điều hướng.
- Xem trạng thái xe.
- Thực hiện các hành động được phép.
- Tạo/xem nhắc nhở.
- Quản lý địa điểm cá nhân và cài đặt của mình.

### Vehicle Owner
- Đăng ký, thêm, sửa, xóa hồ sơ xe.
- Chọn xe đang hoạt động.
- Cấu hình kết nối/adapter.
- Quản lý quyền sử dụng và chức năng được phép.
- Xem lịch sử kết nối.

### System Administrator
- Quản lý tài khoản và cấu hình hệ thống.
- Theo dõi lỗi, log và trạng thái module.
- Quản lý cấu hình AI và phiên bản hệ thống.

MVP cá nhân có thể gộp Driver và Vehicle Owner, nhưng thiết kế dữ liệu và authorization không được tạo lỗ hổng khi mở rộng nhiều người dùng.

Mọi truy vấn dữ liệu cá nhân phải được giới hạn theo user/owner. Không tin tưởng user_id do client tự gửi; lấy danh tính từ principal đã xác thực.

---

## 5. Functional requirements

### 5.1. Voice AI

Các yêu cầu:
- Wake word mặc định dự kiến: “Hey AURA”, “Hello AURA”.
- Có thể bật/tắt chế độ wake-word.
- STT hỗ trợ Việt/Anh, câu tự nhiên, số và địa danh.
- Language detection tự động; có ngôn ngữ mặc định; có thể đổi ngôn ngữ trong hội thoại.
- TTS Việt/Anh, chọn giọng/tốc độ nếu provider hỗ trợ.
- Cho phép ngắt lời (barge-in).
- Hỗ trợ nhiều lượt, giữ ngữ cảnh trong phiên.
- Hỏi lại khi thiếu thông tin; không đoán tham số quan trọng.
- Báo lỗi rõ ràng khi microphone, STT, TTS hoặc mạng không khả dụng.

Voice pipeline cần được thiết kế theo các bước có thể quan sát và đo lường:
`Idle → Listening → Transcribing → Understanding → Validating → Executing → Responding → Idle`
Có trạng thái `Interrupted` và `Error` phù hợp. Tên trạng thái cuối cùng phải thống nhất giữa frontend/backend.

Cần đánh giá VAD, streaming audio, noise handling, timeout, retry và streaming TTS. Không được gửi âm thanh liên tục lên LLM chỉ để chờ wake word. Ưu tiên xử lý wake word local nếu thiết bị/provider phù hợp.

### 5.2. AI Brain / Orchestration

AI Brain là lõi điều phối dùng chung, không phải module nghiệp vụ độc lập.

Intent ban đầu:
- `SEARCH_PLACE`
- `GET_ROUTE`
- `START_NAVIGATION`
- `GET_VEHICLE_STATUS`
- `SET_CLIMATE`
- `SET_MEDIA_VOLUME`
- `CREATE_REMINDER`
- `GET_SCHEDULE`
- `SAVE_FAVORITE_PLACE`
- `GENERAL_QUESTION`

Yêu cầu:
- Structured output/function calling với schema rõ ràng.
- Validate intent và parameters bằng backend.
- Kiểm tra quyền, trạng thái adapter, giới hạn tham số và safety policy.
- Có timeout, retry có giới hạn, fallback và log correlation ID.
- Không thực thi tool nếu intent hoặc tham số bắt buộc chưa rõ.
- Không để LLM truy cập trực tiếp phần cứng, database tùy ý hoặc secret.
- Chỉ xác nhận thành công sau khi service/adapter trả kết quả thành công.
- Không tự lưu mọi câu nói thành personal memory.

Phân loại hành động:
- Level 0: hỏi đáp/đọc thông tin.
- Level 1: tìm kiếm, tạo bản nháp.
- Level 2: thay đổi tiện nghi được hỗ trợ; phải kiểm tra quyền và trạng thái.
- Level 3: hành động có ảnh hưởng đáng kể; yêu cầu xác nhận hoặc không hỗ trợ.
- Level 4: phanh, ga, vô lăng và hệ thống an toàn — tuyệt đối ngoài phạm vi.

### 5.3. Navigation

Yêu cầu:
- Lấy vị trí GPS khi có quyền; không tự đoán vị trí.
- Tìm địa điểm: nhà hàng, cây xăng, bệnh viện, trạm sạc, bãi đỗ xe, khách sạn, quán cà phê, siêu thị và truy vấn tự do.
- Trả về tên, địa chỉ, tọa độ, khoảng cách/trạng thái hoạt động khi provider cung cấp.
- Tìm route từ origin đến destination, hỗ trợ waypoint nếu provider cho phép.
- Hiển thị khoảng cách, ETA và route geometry/instructions theo dữ liệu provider.
- Người dùng chọn điểm đến bằng giọng nói.
- Chỉ bắt đầu dẫn đường khi điểm đến đã rõ; khi nhiều kết quả phải hỏi chọn.
- Home/Work/Favorite Places thuộc tài khoản người dùng.
- Search Along Route: không tự thêm điểm dừng nếu chưa được người dùng chấp thuận.
- Giữ ngữ cảnh danh sách kết quả gần nhất trong phiên để hiểu “quán thứ hai”, “địa điểm đó”.
- Xử lý GPS bị từ chối, tín hiệu yếu, provider lỗi và mất Internet.

Google Maps Platform là định hướng ban đầu trong BA. Trước khi triển khai, kiểm tra API cụ thể, key restrictions, billing, quota, điều khoản và chi phí. Không hardcode API key vào source.

### 5.4. Vehicle Management

Hồ sơ xe cần có các trường phù hợp:
- Hãng, dòng xe, năm sản xuất.
- Biển số hoặc tên định danh (bảo vệ dữ liệu nhạy cảm).
- Loại nhiên liệu/động lực.
- Dung tích bình hoặc dung lượng pin nếu phù hợp.
- Loại adapter/kết nối.
- Trạng thái kết nối.
- Chủ sở hữu/tài khoản.

Các thao tác:
- Thêm xe.
- Xem danh sách và chi tiết xe.
- Sửa hồ sơ.
- Xóa xe có xác nhận.
- Chọn xe active.
- Kết nối/ngắt kết nối adapter.
- Xem lịch sử kết nối và hành động.

Quy tắc:
- Không xóa xe đang có hành động chưa hoàn tất; yêu cầu xử lý/hủy tác vụ trước.
- Kiểm tra ownership/permission cho mọi thao tác.
- Xóa xe phải xử lý các quan hệ phụ thuộc có chủ đích; không cascade xóa dữ liệu ngoài dự kiến.
- Có audit log cho thay đổi quan trọng.
- Phân biệt rõ `SIMULATOR`, `ANDROID`, `OBD2`, `OEM`.
- Dữ liệu không được adapter cung cấp phải hiển thị `unavailable`/null, không tự tạo số liệu.
- Mọi hành động điều khiển đi qua VehicleService → SafetyPolicy → Adapter.
- Giai đoạn OBD-II ưu tiên read-only.

Vehicle status có thể gồm tốc độ, nhiên liệu, điện áp, RPM, nhiệt độ động cơ, pin EV, điều hòa, media; mỗi trường phải thể hiện tính khả dụng, nguồn và thời điểm cập nhật.

Simulator cần:
- Trạng thái ban đầu xác định.
- Thay đổi thông số có kiểm soát.
- Mô phỏng disconnect/reconnect và lỗi.
- Test tham số hợp lệ/không hợp lệ.
- Dữ liệu realtime cho UI.
- Nhãn `SIMULATOR` rõ ràng ở mọi nơi hiển thị.

Vehicle action history lưu thời gian, người yêu cầu, hành động, tham số đã được lọc dữ liệu nhạy cảm, nguồn adapter, trạng thái, kết quả và correlation ID.

### 5.5. Personal Assistant

- Reminder: tạo, đọc, cập nhật, hoàn thành, hủy/xóa theo quyền.
- Nếu thiếu nội dung hoặc thời gian thì hỏi lại.
- Phân tích ngày giờ theo timezone người dùng; mặc định `Asia/Ho_Chi_Minh`.
- Xác nhận bằng lời sau khi lưu thành công.
- Calendar: MVP có thể dùng lịch nội bộ; Google Calendar/nhà cung cấp ngoài chỉ tích hợp sau khi quyết định và cấp quyền.
- Favorite places: Home, Work, Family, custom.
- Voice notes: chuyển giọng nói thành văn bản và lưu.
- Preferences: ngôn ngữ, giọng, tốc độ, wake word, Home/Work, đơn vị, thời gian nhắc mặc định.
- Personal memory: chỉ lưu thông tin được người dùng chủ động cho phép; phải xem, sửa và xóa được.

---

## 6. Business rules bắt buộc

1. Mặc định phản hồi cùng ngôn ngữ người dùng đang sử dụng, trừ khi có cài đặt cố định.
2. Không thực thi nếu chưa xác định intent và tham số bắt buộc.
3. Mọi hành động điều khiển xe qua Safety Policy ở backend.
4. LLM không truy cập trực tiếp phần cứng.
5. Chỉ hiển thị dữ liệu thật khi nguồn thực tế đã được xác minh.
6. Dữ liệu simulator phải được gắn nhãn mô phỏng.
7. Không thêm điểm dừng nếu người dùng chưa đồng ý.
8. Reminder thiếu thời gian/nội dung bắt buộc phải hỏi lại.
9. Mọi thời gian xử lý theo timezone người dùng; mặc định `Asia/Ho_Chi_Minh`.
10. Không lưu thông tin cá nhân lâu dài khi chưa có cơ chế đồng ý.
11. Mất kết nối adapter thì không được báo hành động thành công.
12. Chức năng không hỗ trợ phải được thông báo rõ, không giả lập thành kết quả xe thật.
13. Hành động đáng kể phải có xác nhận thích hợp.
14. Không hỗ trợ điều khiển phanh, ga, vô lăng hoặc hệ thống an toàn.
15. Xóa dữ liệu cá nhân/xe phải có xác nhận và kiểm tra quyền.

Xác nhận theo hành động:
- Hỏi thông tin/tìm địa điểm/tìm route: không cần xác nhận.
- Chọn giữa nhiều kết quả: hỏi người dùng.
- Tạo reminder/lưu địa điểm: xác nhận bằng lời sau khi backend lưu thành công.
- Thay đổi tiện nghi: tuân theo capability và safety policy của adapter.
- Xóa dữ liệu cá nhân/xe: xác nhận trước khi thực hiện.
- Hành động nguy hiểm: không hỗ trợ.

---

## 7. Non-functional requirements

### Performance
Các số liệu trong BA v0.1 là mục tiêu ban đầu, không phải cam kết:
- Wake word: hướng tới dưới 1 giây trong điều kiện test.
- AI xử lý tác vụ đơn giản: hướng tới dưới 3 giây sau transcript.
- UI cập nhật gần realtime.
- Mỗi external call có timeout.
- Đo riêng latency: capture, VAD, STT, LLM, tool, TTS, end-to-end.
- Không ghi nhận KPI đạt nếu chưa có test dataset và phép đo lặp lại.

### Security & privacy
- Authentication và authorization ở backend.
- Secrets chỉ qua environment/secret manager; `.env` không commit.
- HTTPS ở môi trường triển khai.
- Kiểm soát quyền microphone/GPS.
- Bảo vệ lịch, địa chỉ, GPS, biển số và nội dung hội thoại.
- Không lưu raw audio/GPS liên tục nếu không có yêu cầu và chính sách rõ ràng.
- Có retention/deletion policy.
- Log không chứa API key, token, raw audio hoặc dữ liệu cá nhân không cần thiết.
- Rate limit và validate input ở API phù hợp.
- CORS cấu hình theo môi trường, không mở tùy tiện.
- Có kiểm thử truy cập chéo user.

### Reliability
- Timeout, retry có giới hạn, circuit-breaker/fallback khi phù hợp.
- Xử lý mất mạng và mất kết nối adapter.
- Không retry các hành động không idempotent một cách mù quáng.
- Có health check, structured logs và correlation ID.
- Simulator cho phép test độc lập phần cứng.

### Driver safety / HMI
- Voice-first.
- Câu trả lời ngắn, dễ nghe.
- Chữ lớn, tương phản cao, ít thao tác.
- Không yêu cầu người lái nhìn màn hình để hoàn tất tác vụ chính.
- Cho phép ngắt lời.
- Không hiển thị nội dung gây phân tâm.
- Không điều khiển chức năng an toàn của xe.

---

## 8. UI/UX baseline

Năm màn hình chính:
1. **Dashboard/Cockpit:** logo, trạng thái trợ lý, tốc độ, nhiên liệu/pin, trạng thái kết nối, thời tiết nếu có provider, mini-map, media, lịch gần nhất.
2. **Assistant:** waveform, transcript, ngôn ngữ, phản hồi, trạng thái AI, interrupt, microphone.
3. **Navigation:** map, vị trí, destination, route, distance, ETA, kết quả tìm kiếm.
4. **Vehicle:** xe active, nguồn dữ liệu, connection, status, climate/media nếu hỗ trợ, action history.
5. **Personal Assistant/Settings:** lịch, reminder, notes, favorite places, language, voice và preferences.

Phong cách:
- Dark automotive cockpit, chữ dễ đọc, tương phản cao.
- Tối giản, tránh animation không cần thiết.
- Không dùng drag-and-drop phức tạp.
- Responsive cho desktop demo và kích thước màn hình thiết bị ô tô.
- Không hiển thị dữ liệu giả lập mà thiếu nhãn.
- Trạng thái assistant: Idle, Listening, Processing, Executing, Speaking, Error; có thể bổ sung Interrupted.
- Accessibility: focus state, keyboard navigation cho demo desktop, semantic labels.

Không tự ý đổi định hướng UI/UX lớn nếu chưa trình bày lý do và được chủ dự án chấp thuận.

---

## 9. Kiến trúc kỹ thuật baseline

### 9.1. Logical layers

1. Presentation: React Cockpit, Android app, audio input/output.
2. Voice Processing: Wake Word, VAD, STT, language detection, TTS.
3. AI Orchestration: LLM, intent, context, tool registry, safety/policy.
4. Business Services: Navigation, Vehicle, Personal Assistant.
5. External Adapters: Maps, LLM, Calendar, storage.
6. Device Adapters: Simulator, Android, OBD-II, OEM.
7. Data: PostgreSQL, local cache, logs, preferences.

### 9.2. Công nghệ đề xuất từ BA

| Layer | Đề xuất |
|---|---|
| Frontend | React + TypeScript |
| Backend | Python + FastAPI |
| AI | LLM API + tool/function calling, provider adapter |
| STT | Faster-Whisper (đánh giá khả năng chạy và latency thực tế) |
| Wake word | openWakeWord (kiểm tra tương thích nền tảng) |
| TTS | Piper hoặc cloud TTS; phải kiểm thử chất lượng tiếng Việt/Anh |
| Realtime | WebSocket |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migration | Alembic |
| Maps | Google Maps Platform |
| Android | Kotlin |
| Tests | Pytest, Playwright |
| Packaging | Docker |

Đây là baseline định hướng, không phải lệnh cài tất cả ngay lập tức. Trước khi chốt dependency:
- Kiểm tra repository và môi trường hiện có.
- Kiểm tra phiên bản tương thích, license, tài nguyên máy và nền tảng Windows/Android.
- Ưu tiên phiên bản ổn định, được hỗ trợ.
- Ghi lại lý do chọn công nghệ.
- Đề xuất thay thế nếu lựa chọn không phù hợp; chờ chủ dự án duyệt với thay đổi kiến trúc lớn.

### 9.3. Kiến trúc code

Ưu tiên Modular Monolith, module tách ranh giới rõ ràng. Không tách microservices ở MVP nếu chưa có lý do vận hành cụ thể.

Mỗi module nghiệp vụ nên tách:
- API/router.
- Schema/DTO.
- Service/use case.
- Repository/data access (nếu cần).
- Domain model/rules.
- Adapter interface và implementation.
- Tests.

Không để router chứa business logic lớn. Không để LLM gọi thẳng repository hoặc adapter phần cứng.

### 9.4. Cấu trúc repository tham chiếu

Cấu trúc hiện có trong repository được ưu tiên hơn cây thư mục tham chiếu. Chỉ tạo/đổi cấu trúc sau khi khảo sát và trình bày kế hoạch.

```text
AURA-AI-CAR-ASSISTANT/
├── frontend/
│   ├── public/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── hooks/
│       ├── services/
│       ├── stores/
│       ├── types/
│       └── App.tsx
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── ai/
│   │   ├── voice/
│   │   ├── modules/
│   │   │   ├── navigation/
│   │   │   ├── vehicle/
│   │   │   └── personal/
│   │   ├── adapters/
│   │   │   ├── maps/
│   │   │   ├── vehicle/
│   │   │   ├── calendar/
│   │   │   └── storage/
│   │   ├── models/
│   │   ├── schemas/
│   │   └── database/
│   └── tests/
├── android/
├── simulator/
├── docs/
├── scripts/
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
└── CLAUDE.md
```

---

## 10. API baseline

Các endpoint trong BA là endpoint dự kiến, cần đặc tả đầy đủ trước khi triển khai.

| Method | Endpoint | Mục đích |
|---|---|---|
| GET | `/api/health` | Health check |
| POST | `/api/assistant/command` | Gửi câu lệnh |
| POST | `/api/voice/transcribe` | Audio → text |
| POST | `/api/voice/speak` | Text → audio |
| WS | `/ws/assistant` | Realtime assistant |
| GET | `/api/vehicle` | Danh sách xe |
| POST | `/api/vehicle` | Thêm xe |
| GET | `/api/vehicle/{id}` | Chi tiết xe |
| PATCH | `/api/vehicle/{id}` | Sửa xe |
| DELETE | `/api/vehicle/{id}` | Xóa xe |
| GET | `/api/vehicle/{id}/status` | Trạng thái xe |
| POST | `/api/vehicle/{id}/actions` | Hành động được phép |
| POST | `/api/navigation/search` | Tìm địa điểm |
| POST | `/api/navigation/route` | Tìm route |
| GET | `/api/personal/reminders` | Danh sách nhắc nhở |
| POST | `/api/personal/reminders` | Tạo nhắc nhở |
| GET | `/api/personal/places` | Địa điểm yêu thích |
| POST | `/api/personal/places` | Lưu địa điểm |

Có thể bổ sung endpoint update/delete/select-active/connect/disconnect sau khi thiết kế API chi tiết.

Mỗi endpoint phải có:
- Authentication/authorization.
- Request/response schema.
- Validation và giới hạn dữ liệu.
- HTTP status/error codes nhất quán.
- Pagination/filter/sort nếu là collection.
- Idempotency/concurrency handling khi phù hợp.
- OpenAPI documentation.
- Unit/integration tests.

Không coi danh sách endpoint trên là API contract hoàn chỉnh.

---

## 11. Database baseline

BA v0.1 đề xuất 12 bảng:
1. `users`
2. `user_preferences`
3. `vehicles`
4. `vehicle_connections`
5. `vehicle_status_logs`
6. `conversations`
7. `conversation_messages`
8. `assistant_actions`
9. `reminders`
10. `favorite_places`
11. `voice_preferences`
12. `system_logs`

Quan hệ cốt lõi:
- User 1-N vehicles.
- User 1-N conversations.
- Conversation 1-N messages.
- Conversation 1-N assistant actions.
- User 1-N reminders.
- User 1-N favorite places.
- Vehicle 1-N connections.
- Vehicle 1-N status logs.

Trước migration đầu tiên, phải thiết kế:
- Primary key, foreign key, unique constraints.
- Index cho truy vấn thường xuyên.
- Enum/status và transition hợp lệ.
- `created_at`, `updated_at`, timezone.
- Soft delete/hard delete policy.
- Ownership và multi-user isolation.
- Retention/deletion cho logs, messages, location.
- Không lưu audio thô hoặc GPS liên tục trong database chính nếu không cần.
- Cân nhắc tách bảng `devices`, `vehicle_adapter_capabilities`, `vehicle_action_history` nếu phân tích cho thấy cần thiết; không tự thêm bảng chỉ vì “có thể hữu ích”.

Migration phải có thể kiểm tra và rollback theo quy trình an toàn. Không sửa migration đã chạy ở môi trường dùng chung nếu không có kế hoạch migration mới.

---

## 12. Testing và acceptance

### 12.1. Test levels
- Unit tests: domain rules, services, validation, safety policy.
- Integration tests: API, database, adapters giả lập.
- Contract tests: provider/adapter interfaces.
- Frontend tests: component và critical flows.
- End-to-end: các luồng P0.
- Manual test: microphone, audio, thiết bị và UX thực tế.

### 12.2. P0 acceptance baseline

Voice:
- Đánh thức được AURA trong bộ điều kiện test xác định.
- Nhận dạng được câu Việt/Anh trong bộ test đã lưu.
- Phản hồi đúng ngôn ngữ theo business rule.
- Hội thoại nhiều lượt và ngắt lời.
- Có xử lý lỗi khi không nghe rõ/mất microphone.

Navigation:
- Tìm địa điểm hợp lệ.
- Tìm route với origin/destination hợp lệ.
- Chọn destination bằng giọng nói.
- Mở chỉ đường.
- Xử lý GPS/provider unavailable.

Vehicle:
- Có simulator và nguồn dữ liệu rõ ràng.
- Đọc status.
- Mô phỏng climate/media.
- Validate tham số.
- Lưu action history.
- Phân biệt dữ liệu thật và giả lập.

Personal:
- Tạo reminder Việt/Anh.
- Hỏi lại khi thiếu thông tin.
- Đọc reminder.
- Lưu favorite place.
- Đọc lịch theo phạm vi được triển khai.
- Cho phép xem/xóa dữ liệu cá nhân theo quyền.

Overall:
- Frontend/backend/AI tích hợp.
- Có error handling, logs, tests, README và demo.
- Không báo thành công giả.
- Có tài liệu kiến trúc và giới hạn đã biết.

### 12.3. Đo lường

Không tự đặt tỷ lệ accuracy rồi tuyên bố đạt. Trước khi đánh giá:
1. Tạo bộ test có câu tiếng Việt và tiếng Anh, tiếng ồn/giọng nói đa dạng nếu có dữ liệu hợp lệ.
2. Định nghĩa cách tính WER/intent accuracy/tool success rate.
3. Đo latency từng bước và end-to-end.
4. Báo số mẫu, môi trường, phần cứng, provider/model và giới hạn.
5. Lưu kết quả benchmark có thể tái lập.

---

## 13. Roadmap đề xuất

| Giai đoạn | Công việc | Deliverable |
|---|---|---|
| G0 | Duyệt BA, quyết định còn mở, SRS | Baseline được duyệt |
| G1 | Repo, môi trường, lint, test, config | Project foundation |
| G2 | Cockpit UI và Vehicle Simulator | Demo UI + simulator |
| G3 | Voice pipeline | Wake word/STT/TTS |
| G4 | AI Brain | Intent, tool calling, context, policy |
| G5 | Navigation | Place search, route, start navigation |
| G6 | Vehicle + Personal | Vehicle management, simulator actions, reminders |
| G7 | Android integration | Android prototype |
| G8 | Real vehicle research | Feasibility report, adapter proof-of-concept |
| G9 | Hardening & release | Test report, deployment, demo video |

Không chuyển sang giai đoạn sau nếu các tiêu chí phụ thuộc của giai đoạn trước chưa đạt hoặc chưa được chủ dự án chấp thuận ngoại lệ.

---

## 14. Git workflow — BẮT BUỘC

Mô hình:
```text
main
  └── develop
       ├── feature/cockpit-ui
       ├── feature/vehicle-simulator
       ├── feature/voice-pipeline
       ├── feature/ai-brain
       ├── feature/navigation
       ├── feature/personal-assistant
       └── feature/android-integration
```

Quy tắc:
1. Nhánh `analysis` chỉ dùng cho BA, tài liệu, thiết kế, kế hoạch và trao đổi yêu cầu. **Không code hoặc triển khai chức năng trên nhánh này.**
2. Code trên feature branch tách từ `develop`.
3. Mỗi task nhỏ có phạm vi rõ ràng.
4. Trước khi sửa, kiểm tra `git status`, branch và diff.
5. Không ghi đè thay đổi chưa commit của người dùng.
6. Sau mỗi task: lint/typecheck/test liên quan.
7. Chỉ commit khi test đạt và diff đã được review.
8. Commit message rõ nghĩa, ví dụ `feat(vehicle): add vehicle profile CRUD`.
9. Push feature branch lên remote sau khi xác minh.
10. Review rồi mới merge vào `develop`.
11. Không push trực tiếp lên `main` hoặc `develop` nếu chưa được yêu cầu.
12. Không force push, reset hard, xóa branch hoặc rewrite history khi chưa có sự đồng ý rõ ràng.

Trước khi thực hiện lệnh Git có tính phá hủy hoặc ảnh hưởng remote, phải giải thích và xin phép.

---

## 15. Quy trình làm việc của Claude Code

### Khi bắt đầu phiên
1. Đọc `CLAUDE.md` và tài liệu liên quan trong `docs/`.
2. Kiểm tra repository, branch, `git status`, cấu trúc và các thay đổi hiện tại.
3. Xác định task đang làm và trạng thái task.
4. Không giả định code chưa tồn tại; khảo sát trước.

### Với mỗi task
**Bước A — Analyze**
- Nêu mục tiêu.
- Xác định phạm vi in-scope/out-of-scope.
- Xác định file/module có thể bị ảnh hưởng.
- Liệt kê dependency, rủi ro và câu hỏi còn mở.

**Bước B — Plan**
- Đưa kế hoạch ngắn, theo thứ tự.
- Đưa tiêu chí nghiệm thu.
- Nếu thay đổi kiến trúc, database, API contract, security hoặc dependency lớn: trình bày đề xuất và chờ duyệt trước.

**Bước C — Implement**
- Thay đổi tối thiểu cần thiết.
- Tuân thủ style và pattern hiện tại.
- Không thêm dependency nếu chưa có lý do.
- Không để TODO giả làm tính năng hoàn chỉnh.
- Không tạo mock response trong production path trừ khi được đánh dấu rõ và có mục đích.

**Bước D — Verify**
- Chạy formatter/linter/typecheck phù hợp.
- Chạy unit/integration/e2e tests liên quan.
- Kiểm tra log và lỗi.
- Kiểm tra diff, secrets, file ngoài phạm vi.
- Nếu không thể chạy test, nói rõ lý do; không tuyên bố pass.

**Bước E — Report**
Báo cáo:
- Task đã làm.
- File đã tạo/sửa.
- Hành vi mới.
- Lệnh đã chạy.
- Kết quả test thực tế.
- Vấn đề còn lại/rủi ro.
- Đề xuất task tiếp theo.

**Bước F — Git**
Chỉ commit/push khi người dùng yêu cầu hoặc đã phê duyệt workflow cho task đó, và chỉ khi kiểm thử đạt. Không tự merge.

### Khi gặp lỗi
- Đọc stack trace đầy đủ.
- Tìm nguyên nhân gốc.
- Tạo cách tái hiện nếu có thể.
- Sửa nguyên nhân, không chỉ che lỗi.
- Chạy lại test cũ và test mới.
- Không xóa test để làm pipeline xanh.

### Khi yêu cầu chưa rõ
Hỏi một câu làm rõ quan trọng nhất hoặc đưa ra các lựa chọn có giải thích. Không tự chọn một phương án có ảnh hưởng lớn đến kiến trúc/chi phí/quyền riêng tư.

---

## 16. Những điều Claude tuyệt đối không được làm

- Không triển khai toàn bộ dự án trong một prompt/task.
- Không tự thay đổi stack hoặc kiến trúc đã được duyệt.
- Không code trên nhánh `analysis`.
- Không kết nối/điều khiển xe thật khi chưa xác nhận adapter và điều kiện an toàn.
- Không tạo số liệu xe giả rồi hiển thị như dữ liệu thật.
- Không để LLM trực tiếp gọi phần cứng.
- Không đưa API key/token/password vào source, log, commit hoặc câu trả lời.
- Không lưu audio/GPS/personal memory vượt quá phạm vi được đồng ý.
- Không báo thành công nếu adapter/API chưa xác nhận.
- Không tự ý xóa dữ liệu, migration, branch hoặc thay đổi Git có tính phá hủy.
- Không cài hàng loạt thư viện chỉ để “chuẩn bị cho tương lai”.
- Không bỏ qua test, lint hoặc typecheck mà không nêu rõ.
- Không tạo tài liệu API/database mâu thuẫn với code.
- Không giả vờ đã chạy lệnh hoặc kiểm tra môi trường khi chưa chạy.

---

## 17. Quyết định cần chủ dự án xác nhận

Các mục dưới đây chưa được xem là quyết định cuối cùng chỉ dựa trên BA v0.1:

1. **LLM provider/model:** chọn nhà cung cấp, chi phí, giới hạn và phương án fallback.
2. **STT:** Faster-Whisper local hay cloud/hybrid; yêu cầu phần cứng và latency.
3. **TTS:** Piper hay cloud; chất lượng giọng Việt/Anh và quyền sử dụng.
4. **Wake word:** engine, từ đánh thức cuối cùng, nền tảng hỗ trợ.
5. **Realtime protocol:** WebSocket message contract, audio codec/sample rate/chunking.
6. **Maps:** API cụ thể của Google Maps, billing/quota và key restrictions.
7. **Authentication:** phương thức đăng nhập, token/session, OAuth nếu tích hợp calendar.
8. **Calendar:** lịch nội bộ trước hay tích hợp Google Calendar ngay.
9. **Android:** app độc lập trước; Android Auto là hướng nghiên cứu riêng, không mặc định khả thi.
10. **Database:** schema cuối, retention, soft delete và multi-user scope.
11. **Deployment:** local Docker trước hay cloud; môi trường production.
12. **Real vehicle:** mẫu xe, adapter, giao diện được nhà sản xuất hỗ trợ và phạm vi read-only/actuation.

Claude phải ghi các quyết định đã được duyệt vào tài liệu phù hợp trong `docs/DECISIONS.md` (nếu repository có hoặc sau khi được phép tạo), kèm ngày, bối cảnh và hệ quả. Không tự đánh dấu một đề xuất là đã duyệt.

---

## 18. Tài liệu dự án cần duy trì

Đề xuất `docs/`:
- `REQUIREMENTS.md` — yêu cầu chức năng/phi chức năng.
- `ARCHITECTURE.md` — kiến trúc và module boundaries.
- `DATABASE.md` — ERD, schema, migration policy.
- `API_SPEC.md` — endpoint, DTO, auth, errors.
- `AI_DESIGN.md` — intent, tools, context, providers.
- `SAFETY.md` — safety levels, permission, adapter constraints.
- `TEST_PLAN.md` — test strategy và acceptance.
- `DECISIONS.md` — quyết định đã duyệt và lý do.

Khi code thay đổi contract, cập nhật tài liệu tương ứng trong cùng task hoặc nêu rõ task tài liệu theo sau. Không để docs mô tả hành vi không tồn tại.

---

## 19. Prompt khởi động chuẩn cho Claude Code

Khi mở repository, hãy thực hiện theo chỉ dẫn:

> Đọc toàn bộ `CLAUDE.md` và các tài liệu liên quan trong `docs/`. Chưa sửa code ngay. Trước tiên hãy khảo sát repository hiện tại, branch, git status, cấu trúc frontend/backend, dependency, cách chạy và test. Sau đó báo cáo:
> 1. Những gì đã có và đang hoạt động.
> 2. Những gì còn thiếu so với BA AURA.
> 3. Rủi ro hoặc điểm không nhất quán.
> 4. Task nhỏ tiếp theo được đề xuất, kèm tiêu chí nghiệm thu và lệnh test.
>
> Không tự thay đổi kiến trúc, không cài dependency, không code trên nhánh `analysis`, không commit/push khi chưa được yêu cầu. Chờ tôi duyệt task trước khi triển khai.

---

**End of CLAUDE.md**

