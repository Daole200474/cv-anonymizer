# Quy định che và giữ thông tin trên CV (CV Redaction Policy)

> [!IMPORTANT]
> **Phân định vai trò:** Đây là tài liệu **Thiết kế kiến trúc và Đặc tả quy tắc (Design & Specification)** cho module Anonymize.
> Để xem hướng dẫn cài đặt, thiết lập môi trường và lệnh chạy thực tế (**How-to-run / Operational Guide**), vui lòng xem tại [`src/anonymize/README.md`](../../src/anonymize/README.md).


## Các bước làm / Processing steps

1. Nhận CV dạng PDF/DOCX từ `data/private/cv/raw/`; ảnh rời (PNG/JPG/JPEG) không được chấp nhận.
2. Phát hiện PII bằng detector và semantic tags.
3. Thay PII bằng placeholder hoặc blackout theo policy.
4. Ghi PDF đã che vào `data/private/cv/anonymized/` và mapping hạn chế vào `data/private/cv/audit/`.
5. Chạy test rò rỉ trước khi chuyển output cho extraction.

Lệnh chạy và test chi tiết: [`src/anonymize/README.md`](../../src/anonymize/README.md).

Tài liệu quy định các trường thông tin cần che (ẩn danh) và các trường thông tin cần giữ lại nhằm đảm bảo tuân thủ **Nghị định 13/2023/NĐ-CP** và tiêu chuẩn **Tuyển dụng ẩn danh (Blind Hiring)**, trong khi vẫn bảo toàn đầy đủ dữ liệu chuyên môn để chấm điểm ứng viên.

---

## 1. Thông tin BẮT BUỘC CHE (Redact)

`Trường` là field ngữ nghĩa trong bảy field trích xuất đã chốt. PII thuộc `candidate_profile` vẫn bị che và không được ghi thành giá trị JSON. `other` chỉ dùng cho nội dung không thuộc field chuẩn hoặc không cần trích xuất. Cột `Link` dẫn đến rule detector xử lý thông tin đó.

| Thông tin | Nhãn | Trường | Link |
| :--- | :--- | :--- | :--- |
| Họ và tên ứng viên | `[FULL_NAME]` | `candidate_profile` | [Name detectors](../../src/anonymize/src/detectors/vietnamese_name_rules.py) |
| Số điện thoại Việt Nam | `[+84_PHONE]` | `candidate_profile` | [Phone rules](../../src/anonymize/src/detectors/regex_rules.py) |
| Số điện thoại quốc tế | `[PHONE]` | `candidate_profile` | [Phone rules](../../src/anonymize/src/detectors/regex_rules.py) |
| Email | `[EMAIL]` | `candidate_profile` | [Email rules](../../src/anonymize/src/detectors/regex_rules.py) |
| Địa chỉ chính xác: số nhà, tên đường, thôn xóm | `[ADDRESS]` | `candidate_profile` | [Address rules](../../src/anonymize/src/detectors/context_rules.py) |
| Quê quán, nơi sinh hoặc thành phố làm việc/học tập | `[ADDRESS]` | `candidate_profile` | [Location rules](../../src/anonymize/src/detectors/context_rules.py) |
| Ảnh chân dung trên CV | Xóa ảnh gốc vĩnh viễn; chèn vùng che (mask/blackout) theo khung ảnh | `candidate_profile` | [PDF portrait redaction](../../src/anonymize/src/redaction/pdf.py) |
| Facebook cá nhân | `[PROFILE_URL]` | `candidate_profile` | [Personal-link rules](../../src/anonymize/src/detectors/regex_rules.py) |
| LinkedIn cá nhân | `[PROFILE_URL]` | `candidate_profile` | [Personal-link rules](../../src/anonymize/src/detectors/regex_rules.py) |
| GitHub cá nhân | `[PROFILE_URL]` | `candidate_profile` | [Personal-link rules](../../src/anonymize/src/detectors/regex_rules.py) |
| Portfolio cá nhân | `[PROFILE_URL]` | `candidate_profile` | [Personal-link rules](../../src/anonymize/src/detectors/regex_rules.py) |
| Tài khoản mạng xã hội cá nhân | `[PROFILE_URL]` | `candidate_profile` | [Personal-link rules](../../src/anonymize/src/detectors/regex_rules.py) |
| Ngày sinh | `[DOB]` | `candidate_profile` | [Demographic context rules](../../src/anonymize/src/detectors/context_rules.py) |
| Tuổi | `[DOB]` | `candidate_profile` | [Demographic context rules](../../src/anonymize/src/detectors/context_rules.py) |
| Giới tính | `[GEN]` | `candidate_profile` | [Demographic context rules](../../src/anonymize/src/detectors/context_rules.py) |
| Tình trạng hôn nhân | `[MARITAL_STATUS]` | `candidate_profile` | [Demographic context rules](../../src/anonymize/src/detectors/context_rules.py) |
| Số CCCD hoặc CMND | `[NATIONAL_ID]` | `candidate_profile` | [Legal-ID rules](../../src/anonymize/src/detectors/regex_rules.py) |
| Số hộ chiếu | `[NATIONAL_ID]` | `candidate_profile` | [Legal-ID rules](../../src/anonymize/src/detectors/regex_rules.py) |
| Tên trường đại học, cao đẳng hoặc học viện | `[SCHOOL]` | `education` | [Education rules](../../src/anonymize/src/detectors/education_rules.py) |
| Công ty hoặc doanh nghiệp từng làm việc | `[ORGANIZATION]` | `work_experience` | [Organization rules](../../src/anonymize/src/detectors/organization_rules.py) |
| Website công ty | `[ORGANIZATION]` | `work_experience` | [Organization rules](../../src/anonymize/src/detectors/organization_rules.py) |
| Link hệ thống nội bộ | `[ORGANIZATION]` | `work_experience` | [Organization rules](../../src/anonymize/src/detectors/organization_rules.py) |
| Tên đối tác hoặc khách hàng có NDA | `[CLIENT]` | `work_experience` | [Project and client rules](../../src/anonymize/src/detectors/project_rules.py) |
| Codename dự án nội bộ hoặc sản phẩm độc quyền | `[CODENAME]` | `work_experience` | [Project codename rules](../../src/anonymize/src/detectors/project_rules.py) |
| Danh hiệu hoặc giải thưởng có khả năng truy ngược danh tính | `[AWARD]` | `awards` | [Award rules](../../src/anonymize/src/detectors/award_rules.py) |
| Tên bài báo khoa học hoặc bằng sáng chế cụ thể | `[PUBLICATION]` | `other` | [Publication rules](../../src/anonymize/src/detectors/publication_rules.py) |
| Tên, chức vụ, số điện thoại hoặc email của người tham chiếu | `[REFERENCE]` | `other` | [Reference rules](../../src/anonymize/src/detectors/reference_rules.py) |

---

## 2. Thông tin BẮT BUỘC GIỮ (Retain)

| Hạng mục | Dữ liệu cụ thể | Mục đích giữ lại |
| :--- | :--- | :--- |
| **Kỹ năng kỹ thuật (Hard Skills)** | `Python`, `Java`, `Postman`, `Selenium`, `SQL`, `Docker`... | Cốt lõi để chấm điểm độ khớp kỹ năng |
| **Link tài liệu & Mã nguồn mở** | `python.org`, `w3schools.com`, `react.dev`, `docker.com`, `socket.io`... | Tài liệu tham khảo, thư viện công cộng, không chứa định danh |
| **Kỹ năng mềm & Quy trình** | `Agile/Scrum`, `Teamwork`, `Kỹ năng giải quyết vấn đề`... | Đánh giá phương pháp làm việc |
| **Vị trí / Chức danh** | `QA Engineer`, `Manual Tester`, `Backend Developer`... | Đánh giá level và sự thăng tiến |
| **Thời gian làm việc** | `06/2022 - 08/2024`, `2 năm` | Tính số năm kinh nghiệm thực tế |
| **Mô tả công việc & Thành tích** | Thiết kế testcase, tối ưu hóa query, tăng coverage lên 85%... | Đánh giá năng lực thực thi công việc |
| **Thể loại dự án chung** | `Hệ thống Thương mại điện tử`, `Ứng dụng đặt xe`... | Đánh giá mức độ hiểu biết ngành (Domain knowledge) |
| **Bậc học & Chuyên ngành** | `Cử nhân`, `Kỹ sư`, `Khoa học máy tính`, `Công nghệ thông tin` | Đánh giá nền tảng đào tạo chuyên môn |
| **Kết quả học tập** | `GPA: 3.5/4.0`, Xếp loại: `Giỏi` | Đánh giá sự nỗ lực và năng lực học thuật |
| **Giải thưởng & Thành tích thông thường** | `Giải Nhất Hackathon`, `Top 3 Tech Contest`, `Học bổng tài năng`, `Best performance QC`... | Minh chứng năng lực chuyên môn và thành tích thực tế |
| **Chứng chỉ quốc tế chuẩn hóa** | `ISTQB Foundation`, `AWS Certified SAA`, `IELTS 7.0` | Bằng chứng năng lực độc lập và uy tín |

---

## 2.1 Ma trận dữ liệu cho CV scoring

PDF đã che và JSON dùng để so sánh CV--JD không có cùng mục đích với CV gốc.
Mọi field dưới đây phải đi qua một trong ba cách xử lý: **che hoàn toàn**,
**giữ nguyên**, hoặc **khử định danh**. Khử định danh nghĩa là bỏ tên riêng có
thể dẫn tới ứng viên, nhưng giữ lại bằng chứng chuyên môn dưới dạng trung tính.

| Nhóm dữ liệu | PDF đã che | JSON scoring | Quy tắc chốt |
| --- | --- | --- | --- |
| Họ tên, email, điện thoại, giấy tờ định danh, ảnh | Che hoàn toàn | Không ghi | Không được dùng để so sánh hoặc làm evidence. |
| Ngày sinh, tuổi, giới tính, tình trạng hôn nhân | Che hoàn toàn | Không ghi | Không phải tiêu chí CV--JD/rubric. |
| Địa chỉ, quê quán, thành phố học hoặc làm việc | Che hoàn toàn | Không ghi | Không dùng địa điểm để suy luận năng lực. Nếu cần vận hành tuyển dụng, xử lý availability ở luồng riêng sau screening. |
| Tên trường | Che bằng `[SCHOOL]` | Không ghi tên trường | Giữ `degree_level`, `degree`, `major`, GPA và năm học; trường không là input scoring mặc định. |
| Tên công ty, website công ty, link hệ thống nội bộ | Che bằng `[ORGANIZATION]` | Không ghi tên công ty | Giữ role, thời gian làm việc, trách nhiệm và project thuộc công việc. |
| Project có tên riêng, khách hàng NDA, codename/sản phẩm nội bộ | Che tên riêng | Ghi `domains`, overview đã khử định danh, thời gian, role, team size, technologies và responsibilities | Ví dụ giữ `E-commerce platform`, không giữ tên sản phẩm/khách hàng. |
| Technical skills, tools, frameworks, databases, phương pháp làm việc | Giữ nguyên | Ghi nguyên và liên kết evidence project/công việc | Là input trực tiếp để so sánh với JD. |
| Chức danh, thời gian làm việc, loại hình công việc | Giữ nguyên | Ghi nguyên | Dùng để tính kinh nghiệm, thời lượng project và cấp bậc. |
| Học vấn | Giữ degree, major, GPA, năm học; che trường | Ghi degree level, degree, major, GPA, năm học | Không thay năm học bằng tuổi hoặc ngày sinh. |
| Ngoại ngữ | Giữ | Ghi language, proficiency, chứng chỉ/điểm nếu có | Cần để so với yêu cầu CEFR, IELTS hoặc TOEIC sau này. |
| Chứng chỉ chuẩn hóa | Giữ | Ghi name, issuer, score, score scale, năm cấp/hết hạn nếu có | Không ghi credential ID/serial number. |
| Giải thưởng | Che tên cuộc thi/tổ chức nếu có thể tìm ngược | Ghi `award_type`, rank, technical domain, year khi có đủ bằng chứng | Award là field `awards`, không phải `certifications`. |
| Bài báo, bằng sáng chế | Che tiêu đề/tác giả/tên venue có thể tìm ngược | Ghi publication type, technical area, year khi có đủ bằng chứng | Không coi là contact hoặc skills nếu chưa có evidence kỹ thuật rõ ràng. |
| URL profile cá nhân, GitHub cá nhân, portfolio cá nhân | Che URL | Không ghi URL | Chỉ giữ skill/project evidence đã được trích xuất độc lập từ CV. |
| Link tài liệu công khai không gắn danh tính | Giữ | Không dùng làm evidence mặc định | Ví dụ documentation của framework; không phải profile ứng viên. |
| Người tham chiếu | Che hoàn toàn | Không ghi | Bảo vệ PII của người thứ ba. |

### Quy tắc bắt buộc cho schema CV mới

1. Schema scoring không chứa `contact`, tên trường, tên công ty, client name,
   codename, URL profile hay dữ liệu nhân khẩu học.
2. Một project phải có thể biểu diễn domain, role, mốc thời gian, team size,
   technologies và responsibilities mà không cần tên riêng.
3. Mọi evidence dùng để nâng điểm phải xuất phát từ CV đã che; dữ liệu bị che
   không được khôi phục vào JSON hoặc prompt LLM.
4. Nếu không thể khử định danh một field mà vẫn giữ đủ ngữ cảnh chuyên môn,
   field đó không được dùng để scoring và phải được đánh dấu uncertain.

## 3. Nguyên tắc thay thế (Replacement Principle)

1. **Bảo toàn ngữ cảnh (Context Preservation):** Dùng nhãn thay thế dạng `[LABEL]` thay vì xóa trắng để hệ thống AI/ATS sau này vẫn hiểu được câu văn và ngữ pháp.
2. **Không để rò rỉ vết định danh:** Chuỗi có thể tìm kiếm ngược để liên kết trực tiếp với ứng viên phải được che. Với dữ liệu vừa có rủi ro định danh vừa có giá trị chuyên môn, áp dụng khử định danh theo ma trận ở mục 2.1 thay vì xóa toàn bộ evidence.
3. **Chế độ Tuyển dụng Ẩn danh Nghiêm ngặt (Strict Blind Hiring Defaults):** Mặc định toàn bộ các trường định danh gián tiếp và nhân khẩu học đều được kích hoạt che (`redact_school: true`, `redact_company: true`, `redact_city: true`, `redact_dob: true`, `redact_gender: true`). Không duy trì chế độ mặc định làm lộ địa bàn, trường học, công ty cũ, khách hàng hoặc mã dự án.

---

## 4. Xử lý Ảnh chân dung theo Khung hình thực tế (Frame-Aware Portrait Masking)

Thay thế cơ chế che hộp chữ nhật thô sơ bằng xử lý nhận diện khung hình thông minh:

1. **Phát hiện vị trí khung ảnh:** Xác định tọa độ chính xác của ảnh chân dung trong phần header trang đầu tiên (ảnh nhúng, ảnh cắt, hoặc trang quét raster). Tuyệt đối không tự ý cộng thêm padding làm che lấp văn bản xung quanh.
2. **Phân loại hình dạng khung bằng OpenCV:** Trích xuất crop cục bộ của vùng ảnh và phân tích đường viền (contour) / kênh alpha / Hough transform để phân loại chính xác:
   - Hình tròn (Circle)
   - Hình chữ nhật bo góc (Rounded Rectangle)
   - Hình chữ nhật tiêu chuẩn (Rectangle)
   Nếu độ tin cậy phân loại dưới ngưỡng cho phép, che theo đúng bounding box gốc và gắn cờ cảnh báo `PORTRAIT_SHAPE_UNCERTAIN`.
3. **Tiêu hủy vĩnh viễn pixel gốc (Permanent Redaction):** Áp dụng xóa vĩnh viễn toàn bộ pixel của ảnh gốc khỏi luồng dữ liệu PDF (`apply_redactions(images=2)`), ngăn chặn mọi khả năng phục hồi dữ liệu hình ảnh.
4. **Bảo tồn nền trang trí xung quanh:** Chèn lại mảng màu xám trang nhã khít theo đúng viền khung chân dung, giữ nguyên hoa văn và màu nền của trang CV nằm bên ngoài khung hình.

---

## 5. Xác thực Hậu Kiểm và Cơ chế Fail-Closed (Post-Redaction Verification)

Sau khi tạo file PDF ẩn danh, hệ thống tự động chạy quy trình hậu kiểm nghiêm ngặt:

1. **Trích xuất lại văn bản:** Đọc toàn bộ văn bản từ file PDF đầu ra để rà soát.
2. **Rà quét lại bộ phát hiện PII trực tiếp:** Quét lại toàn bộ detector đối với tên, số điện thoại, email, địa chỉ, số định danh pháp lý và liên kết cá nhân.
3. **Kiểm tra rò rỉ Metadata:** Đảm bảo các trường tác giả (Author), tiêu đề (Title), phần mềm tạo (Creator/Producer) không chứa tên ứng viên hay tên file gốc.
4. **Kiểm tra khuôn mặt trên trang hiển thị:** Dùng bộ phát hiện khuôn mặt trên trang PDF đã render để xác minh không còn khuôn mặt người sót lại.
5. **Cơ chế Fail-Closed:**
   - `APPROVED`: Không còn bất kỳ PII trực tiếp nào và không còn rủi ro chân dung chưa giải quyết.
   - `REVIEW_REQUIRED`: Xuất hiện cờ rủi ro hình học hoặc nghi vấn PII gián tiếp cần chuyên viên xem xét.
   - `BLOCKED`: Phát hiện rò rỉ PII trực tiếp, còn khuôn mặt chưa che, rò rỉ metadata hoặc file lỗi. File bị xóa bỏ và dừng toàn bộ luồng xử lý.

---

## 6. Hồ sơ Kiểm toán Cục bộ (Local-Only QA Manifest)

Mỗi lần xử lý file, hệ thống ghi nhận nhật ký kiểm toán tại `data/private/cv/audit/qa_manifest.jsonl`:

- **Dữ liệu được lưu trữ:** Document ID ẩn danh (UUID), số trang, loại thực thể, nguồn detector, độ tin cậy, tọa độ/hình dạng hình học, chiến lược che ảnh, cờ rủi ro và kết luận của thẩm định viên (`accepted`, `missed_pii`, `over_redaction`, `image_shape_error`).
- **Cam kết bảo mật tuyệt đối:** Tuyệt đối không bao giờ ghi lại tên file gốc, văn bản thô, giá trị PII, bảng ánh xạ (mapping), hay thông tin đăng nhập/khóa bí mật.

---

## 7. Kiến trúc mã nguồn theo 6 giai đoạn (Source Code Architecture)

Mã nguồn tại `src/anonymize/src/cv_privacy_processor/` được phân chia thành 6 package tương ứng với các giai đoạn của pipeline:

1. **Giai đoạn 1: Tiếp nhận (`intake/`)**: Tiếp nhận file, kiểm tra tính hợp lệ, chuyển đổi DOCX sang PDF, sinh mã UUID.
2. **Giai đoạn 2: Trích xuất (`extractors/`)**: Trích xuất khối văn bản PDF/DOCX, xử lý OCR Tesseract, chuẩn hóa chuỗi và tọa độ.
3. **Giai đoạn 3: Phát hiện PII (`detectors/`)**: Các quy tắc regex, họ tên tiếng Việt, tên tiếng Anh, địa chỉ, tổ chức, bố cục header và dự phòng fallback.
4. **Giai đoạn 4: Che dữ liệu (`redaction/`)**: Che ký tự text layer (`text.py`), che khuôn mặt/ảnh chân dung (`pdf.py`), làm sạch metadata.
5. **Giai đoạn 5: Hậu kiểm (`verification/`)**: Rà quét PII sót, quét khuôn mặt còn sót, đánh giá cổng chất lượng fail-closed (`verifier.py`).
6. **Giai đoạn 6: Nhật ký kiểm toán (`audit/`)**: Ghi nhật ký QA manifest an toàn (`qa_manifest.py`), tạo tài liệu xem xét nội bộ (`review.py`).

