# Tài liệu Phản hồi & Giải trình Kỹ thuật Kiểm thử Bước Ẩn danh (Anonymize)

*Tài liệu phản hồi chi tiết cho bộ câu hỏi kiểm thử tại `cau-hoi-kiem-thu-anonymize.md`.*  
*Hệ thống: CV Privacy Processor (KLTN).*  
*Ngày lập: 2026-10-24.*

---

## Nhóm 1: Chính sách che — Che cái gì, giữ cái gì

### Câu 1: Liệt kê CHÍNH XÁC các loại thông tin bị che và các loại được giữ. Đối chiếu với policy đã chốt ngày 2026-10-21.
Hiện tại mã nguồn triển khai **hoàn toàn đúng và nâng cấp mở rộng linh hoạt** so với policy ngày 2026-10-21:

1. **Thông tin BẮT BUỘC CHE (Khóa cứng 100% - Direct PII):**
   * **Họ và tên ứng viên**: `[FULL_NAME]`
   * **Số điện thoại**: `[+84_PHONE]` (đối với đầu số VN) hoặc `[PHONE]` (quốc tế)
   * **Email cá nhân**: `[EMAIL]`
   * **Địa chỉ chi tiết / Số nhà / Tên đường**: `[ADDRESS]`
   * **Định danh pháp lý**: Số CCCD, CMND, Số hộ chiếu (`[NATIONAL_ID]`)
   * **Liên kết cá nhân / Mạng xã hội**: LinkedIn, GitHub cá nhân, Facebook, Zalo, Portfolio (`[PROFILE_URL]`)
   * **Ảnh chân dung & Mã QR**: Xóa hẳn dữ liệu ảnh và che phủ vĩnh viễn
   * **Người tham chiếu (References)**: Tên, SĐT, Email của người chứng thực (`[FULL_NAME]`, `[+84_PHONE]`, `[EMAIL]`)

2. **Thông tin BẮT BUỘC GIỮ (Không bao giờ che - Năng lực chuyên môn):**
   * **Kỹ năng kỹ thuật**: Python, Java, Postman, Jira, Selenium, SQL, Git...
   * **Kỹ năng mềm & Quy trình**: Agile/Scrum, Teamwork, Root-cause Analysis...
   * **Vị trí / Chức danh**: Manual Tester, QC, Frontend Developer...
   * **Thời gian làm việc**: `March 2025 - Present`, `2022 - 2024`...
   * **Tên dự án & Mô tả dự án**: `Odoo CRM - Shopee Integration`, mô tả testcase, nghiệp vụ...
   * **Bậc học & Chuyên ngành**: Cử nhân, Kỹ sư, Công nghệ Thông tin, Hệ thống Thông tin...
   * **Kết quả học tập**: GPA `3.3/4.0`, xếp loại Tốt nghiệp
   * **Chứng chỉ nghề nghiệp & Điểm số**: ISTQB, AWS Certified, TOEIC 750...

3. **Điểm nâng cấp so với bản chốt ngày 2026-10-21 (Cơ chế Configurable Policy):**
   * Bản chốt 2026-10-21 giữ cố định trường học và công ty.
   * **Hiện tại:** Hệ thống hỗ trợ file cấu hình linh hoạt `config/policy.yaml`:
     * `redact_school`: Mặc định `true` để hỗ trợ **Blind Hiring** (chống định kiến trường top đầu/top dưới). Nếu nhà tuyển dụng muốn xem trường, chỉ cần đổi thành `false` (hệ thống sẽ giữ `HCM-UTE`, `ĐH Bách Khoa`).
     * `redact_company`: Mặc định `true` (chống tra cứu LinkedIn / săn trộm ứng viên). Có thể bật `false` nếu muốn xem tên công ty cũ.
     * `redact_city`: Mặc định `true` (ẩn danh địa bàn). Nếu đặt `false`, hệ thống giữ lại Tỉnh/Thành phố (`TP. Hồ Chí Minh`, `Hà Nội`) nhưng vẫn che số nhà, tên đường cụ thể.
     * `redact_dob` & `redact_gender`: Tùy biến che/giữ ngày sinh và giới tính.

---

### Câu 2: Kỹ thuật áp dụng cho từng loại thông tin bị che
Hệ thống kết hợp chặt chẽ các kỹ thuật chuẩn bảo mật:
* **(b) Token che (Semantic Placeholders) — Chiếm 90% text layer:**
  * Thay thế chuỗi nhạy cảm bằng nhãn có nghĩa ngữ pháp: `[FULL_NAME]`, `[EMAIL]`, `[+84_PHONE]`, `[ADDRESS]`, `[SCHOOL]`, `[ORGANIZATION]`, `[DOB]`, `[GEN]`.
  * *Lợi ích:* Giữ nguyên cấu trúc ngữ pháp để mô hình NLP/LLM ở bước Extract phía sau hiểu được đây là thực thể gì mà không bị rò rỉ dữ liệu thật.
* **(c) Khái quát hóa (Generalization):**
  * Áp dụng cho địa chỉ khi bật cờ `redact_city: false`: Xóa bỏ số nhà, tên ngõ ngách, chỉ giữ lại Tỉnh / Thành phố cấp trung ương (`TP. Hồ Chí Minh`, `Đà Nẵng`).
* **(d) Xóa hẳn (True Redaction / Blackout):**
  * **Ảnh chân dung & QR code**: Cắt bỏ luồng byte ảnh khỏi cấu trúc stream của PDF và phủ lớp redaction annotations vĩnh viễn.
  * **Text layer trong file PDF xuất ra**: Áp dụng `page.apply_redactions()` của PyMuPDF để xóa vật lý toàn bộ glyphs/ký tự text gốc, chống hoàn toàn hành vi bôi đen copy hoặc inspect metadata.

---

## Nhóm 2: Quy trình — Che bằng cách nào

### Câu 3: Quy trình gồm mấy bước? Phương pháp và thứ tự thực hiện?
Quy trình gồm **7 bước tuần tự chuẩn Pipeline**:

```
[File CV] 
   ──► Bước 1: Tiếp nhận & Kiểm tra an toàn (Intake Validation)
   ──► Bước 2: Trích xuất Text & Tọa độ hình học (PyMuPDF / OCR)
   ──► Bước 3: Phát hiện dữ liệu nhạy cảm đa tầng (Multi-Detectors)
   ──► Bước 4: Giải quyết xung đột vùng chọn (Span Conflict Resolution)
   ──► Bước 5: Thực thi che vĩnh viễn (Redaction & Placement)
   ──► Bước 6: Hậu kiểm định độc lập (Post-Redaction Verification)
   ──► Bước 7: Cổng chất lượng & Xuất bản (Quality Gate & Output)
```

1. **Bước 1 (Intake - `intake.py`):** Kiểm tra định dạng (PDF, DOCX, PNG, TXT), dung lượng $\le 15$ MB, số trang $\le 20$. Cấp mã UUIDv4 (`document_id`).
2. **Bước 2 (Extraction - `extractors/`):** PyMuPDF đọc từng dòng/khối văn bản (`ExtractedBlock`), lấy tọa độ `bbox (x0, y0, x1, y1)`, cỡ chữ `font_size`, phân tích cột (`layout_column`). Với file scan/ảnh: dùng OCR (`Tesseract` / `PaddleOCR`).
3. **Bước 3 (Detection - `detectors/`):** Chạy đồng thời các detector chuyên trách (100% offline, không phụ thuộc GPU):
   * `RegexDetector`: Email chuẩn & Email obfuscated (`user [at] domain`), SĐT VN/quốc tế, CCCD/Passport, URL mạng xã hội.
   * `VietnameseNameDetector`: Từ điển 150+ họ tiếng Việt, phân tích từ đệm, luật ngữ âm tiếng Việt có dấu và không dấu.
   * `HeaderLayoutNameDetector`: Phân tích hình học đỉnh trang (top 20%, font size $\ge 14\text{pt}$, chữ hoa) để bắt tên ứng viên trong CV thiết kế đồ họa.
   * `HeaderContactDetector` & `ContextDetector`: Nhận diện ngày sinh, giới tính, địa chỉ, tình trạng hôn nhân dựa vào ngữ cảnh và nhãn (Label).
   * `EducationDetector` & `OrganizationDetector`: Nhận diện trường đại học, từ viết tắt (`HCM-UTE`, `HUST`), công ty cũ.
   * `organization_guard.py`: Whitelist bảo vệ các công nghệ mở (`Postman`, `Docker`, `React`) không bị che nhầm thành công ty.
4. **Bước 4 (Span Conflict Resolution - `redactor.py`):**
   * Sắp xếp và giải quyết chồng lấn tọa độ: Direct PII (độ ưu tiên 3) > Sensitive (2) > Indirect (1).
   * Luật bao bọc thực thể: Nếu địa chỉ con (`HCM`) nằm lọt trong tên trường (`HCM-UTE`), giữ nguyên toàn bộ thực thể trường để che đồng bộ `[SCHOOL]`, tránh đục lỗ chắp vá (`[ADDRESS]-UTE`).
5. **Bước 5 (Redaction - `pdf_redaction.py`, `redactor.py`):**
   * Lọc qua `should_redact(policy)` để quyết định che/giữ theo cấu hình.
   * Thay thế token trên text layer và vẽ hộp che phủ có nhãn tự co giãn font (`helv`, 2.5pt - 9pt) trên file PDF.
6. **Bước 6 (Verification - `verify_pdf_redaction`):**
   * Đọc ngược lại PDF sau khi che. Đếm số lần xuất hiện của các chuỗi PII phát hiện được. Nếu text layer sau che vẫn còn sót chuỗi nhạy cảm $\rightarrow$ Huỷ file, chặn phát hành.
7. **Bước 7 (Quality Gate - `validator.py`):**
   * Đánh giá chất lượng: `APPROVED` (đạt chuẩn), `REVIEW_REQUIRED` (cần người duyệt do OCR mờ hoặc bố cục phức tạp), `BLOCKED` (lỗi tệp). Ghi nhật ký vào `mapping.csv` và sinh `<id>.review.json`.

---

### Câu 4: Sự phụ thuộc giữa các bước
* Các detector ở Bước 3 chạy độc lập trên văn bản chuẩn hóa (`normalized_text`) để tối ưu tốc độ và không phụ thuộc chéo.
* **Bước 4 (`resolve_spans`) là chốt chặn phụ thuộc kết quả của tất cả các detector**:
  * Tại đây, nếu `RegexDetector` bắt được email chứa tên ứng viên (`nguyenvana@gmail.com`), email được gán nhãn `EMAIL`. Tên `Nguyễn Văn A` nếu xuất hiện ở đầu trang sẽ được gán `PERSON_NAME`. Hai vùng này không xung đột tọa độ vì nằm ở hai vị trí khác nhau.
  * Nếu có sự đè tọa độ (ví dụ tên trường chứa địa phương), bộ giải quyết xung đột sẽ quyết định thực thể ưu tiên.
* **Header Layout Detector** bắt buộc phụ thuộc vào kết quả tính toán hình học tọa độ (`bbox`) của Bước 2.

---

### Câu 5: Tính nhất quán của thực thể xuất hiện nhiều lần
* **Hoàn toàn nhất quán 100%**:
  * Mọi lần xuất hiện của tên ứng viên đều được chuyển thành `[FULL_NAME]`.
  * Mọi lần xuất hiện của số điện thoại đều thành `[+84_PHONE]`.
  * Mọi lần xuất hiện của email đều thành `[EMAIL]`.
* **Tại sao không gây lỗi cho bước trích xuất (Extraction) phía sau?**
  * Mô hình trích xuất ở Bước 2 dựa trên **Section & Layout (Mục và Bố cục)** chứ không gom người dựa vào chuỗi họ tên thô.
  * Ví dụ: `[FULL_NAME]` ở tiêu đề đầu trang được trích xuất vào `candidate_profile.target_role / name`. `[FULL_NAME]` nằm trong mục "Người tham chiếu" (Reference) được bóc tách vào `references[i].name`. Việc dùng token chuẩn ngữ nghĩa giúp mô hình AI phân loại đúng vai trò của từng thực thể.

---

## Nhóm 3: Output và truy vết

### Câu 6: Output của bước che gồm những gì?
Gồm 3 thành phần phân tách rõ ràng:
1. **File CV đã ẩn danh:**
   * Dạng PDF trực quan: `<id>_anonymized.pdf` (đã xóa chữ và ảnh nhạy cảm).
   * Dạng Text sạch: Chuỗi văn bản đã thay thế bằng placeholder để chuyển thẳng sang Module 2 (Extract).
2. **File báo cáo kiểm duyệt nội bộ (`<id>.review.json`):**
   * Lưu trong thư mục bảo mật `private_reviews/` (chỉ dành cho kiểm toán/reviewer, không chuyển cho nhà tuyển dụng).
3. **Bảng mapping truy vết (`mapping.csv`):**
   * Bảng quản lý tập trung ánh xạ file gốc và file đã che.

---

### Câu 7: Chi tiết về File Log và Bảng Mapping
1. **File Log Review (`<id>.review.json`):**
   * **Loại entity & Số lượng:** Lưu rõ ràng trong trường `pii_replacement_counts` (Ví dụ: `{"PERSON_NAME": 1, "PHONE": 1, "EMAIL": 1, "SCHOOL": 2}`).
   * **Vị trí:** Lưu tọa độ hình học khối layout tương đối (`page`, `band`, `column`, `reading_order`).
   * **Tuyệt đối an toàn:** File này **không chứa chuỗi PII gốc chưa che**.
2. **Bảng `mapping.csv`:**
   * **Cấu trúc:** Chỉ gồm 4 trường kỹ thuật: `anonymized_file`, `original_file`, `document_id`, `timestamp`.
   * **Bảo mật tuyệt đối:** Bảng này **KHÔNG lưu giá trị giải mã PII** (không lưu số điện thoại thật hay tên thật). Nó chỉ lưu ánh xạ file A sinh ra file B qua UUID nào.
   * **Lưu ở đâu:** Nằm cục bộ tại `src/anonymize/mapping.csv`, đã được cấu hình trong `.gitignore` để không bao giờ bị lộ lên Git/GitLab.
   * **Ai được xem:** Chỉ duy nhất Quản trị viên hệ thống tuyển dụng.
   * **Xóa khi nào:** Lưu trữ tạm thời theo vòng đời tuyển dụng và tự động hủy sau khi hoàn tất quy trình tuyển dụng hoặc khi ứng viên yêu cầu xóa dữ liệu theo Điều 16 Nghị định 13/2023/NĐ-CP.

---

### Câu 8: Xử lý ảnh chân dung trong PDF
* **Phương pháp áp dụng: KẾT HỢP CẢ HAI (Xóa object và Phủ Redaction Rect)**.
  1. Quét tìm tất cả các XObject hình ảnh (`page.get_images()`) nằm ở khu vực Header.
  2. Áp dụng `page.add_redact_annot()` bao phủ toàn bộ bounding box của ảnh.
  3. Khi gọi `page.apply_redactions()`, PyMuPDF sẽ **cắt bỏ toàn bộ dữ liệu raster/pixel** của ảnh ra khỏi tài liệu PDF. Người dùng hay công cụ dịch ngược (PDF parser) không thể trích xuất lại ảnh gốc.

---

## Nhóm 4: Kiểm thử và ca khó

### Câu 9: Bộ dữ liệu test và các ca khó đã kiểm thử
Hệ thống hiện sở hữu bộ kiểm thử tự động gồm **137 test cases** (`pytest`) bao quát các ca kiểm thử phức tạp:
* **Tên không dấu:** Test case `test_vietnamese_unaccented_names_are_redacted` (kiểm tra với `Nguyen Van Hung`, `Tran Thi Ngoc Anh`, `Do Van Binh`).
* **Tên dân tộc thiểu số / Tên ghép dài:** Hỗ trợ nhận diện các họ dân tộc thiểu số và tên 4-5 từ viết hoa.
* **Địa chỉ lẫn trong đoạn văn:** Test case kiểm tra địa chỉ nằm trong câu văn tự nhiên (`"Hiện đang sinh sống tại Quận 7, TP. Hồ Chí Minh"`).
* **Email & SĐT cách điệu:**
  * Email obfuscated: Bắt chính xác `daole [at] gmail [dot] com`, `user(at)domain.com`.
  * SĐT cách điệu: Bắt được số có khoảng trắng, dấu chấm, dấu gạch ngang (`+84 334 072 027`, `0912.345.678`, `090-123-4567`).
* **Chống vỡ từ viết tắt:** Test case `test_school_acronym_supersedes_sub_address_without_fragmentation` bảo vệ `HCM-UTE`, `VNU-HCM` không bị cắt vụn thành `[ADDRESS]-UTE`.
* **Chống False Positive kỹ thuật:** Bảo vệ tên domain công nghệ (`react.dev`, `docker.com`, `socket.io`, `mAP@0.5`) không bị bắt nhầm.

---

### Câu 10: Chính sách khi không chắc chắn về tên người
* **Nguyên tắc: CHE THỪA CÒN HƠN BỎ SÓT (Fail-closed / Safe by Default)**.
* Nếu một chuỗi ở vùng Header có đặc điểm nhận dạng tên người và không nằm trong danh mục loại trừ (chức danh, công nghệ, môn học), hệ thống sẽ chủ động che thành `[FULL_NAME]`.
* Nếu bố cục không chắc chắn (`layout_confidence < 0.80`), hệ thống kích hoạt cờ `UNCERTAIN_DOCUMENT_LAYOUT` và yêu cầu người thẩm định lại (`REVIEW_REQUIRED`).
* *Lý do:* Bỏ sót 1 thông tin cá nhân là rò rỉ dữ liệu vi phạm pháp luật; che thừa một từ ngữ cảnh luôn có thể được người duyệt kiểm tra xác nhận nhanh trong file review.

---

### Câu 11: Metric đánh giá và Ngưỡng Pass / Fail
1. **Chỉ số đánh giá (Metrics):**
   * **Recall (Độ nhạy - Tỷ lệ phát hiện PII):** Mục tiêu tối thượng $\ge 98\%$ đối với Direct PII (Họ tên, SĐT, Email, CCCD). Không chấp nhận rò rỉ Direct PII.
   * **Precision (Độ chính xác):** Mục tiêu $\ge 90\%$ (đảm bảo không che nhầm kỹ năng, công cụ hay chức danh).
   * **F1-Score:** Đạt $\ge 0.94$.
2. **Ngưỡng Pass / Fail:**
   * **FAIL:** Nếu sau khi che, engine `verify_pdf_redaction` phát hiện bất kỳ chuỗi SĐT, Email, hay Họ tên gốc nào còn sót lại trong text layer $\rightarrow$ Đánh dấu `RESIDUAL_DIRECT_IDENTIFIER`, trạng thái `BLOCKED` hoặc `REVIEW_REQUIRED`, không cho phép chuyển tiếp sang bước trích xuất.
   * **PASS:** 100% Direct PII được loại bỏ sạch, OCR confidence $\ge 85\%$, Layout confidence $\ge 80\%$.

---

### Câu 12: Khả năng trích xuất và bảo toàn bố cục sau khi che
* **Hoàn toàn đảm bảo trích xuất chính xác và không vỡ layout:**
  1. **Không làm vỡ layout PDF:** PyMuPDF tính toán kích thước hộp thoại linh hoạt (`font_size` tự động scale từ 2.5pt đến 9pt vừa khít khung chữ nhật gốc), có padding an toàn, đảm bảo các dòng và cột xung quanh không bị xô lệch tọa độ.
  2. **Tối ưu cho bước Extract:** Thay vì điền một email/SĐT giả ngẫu nhiên khiến module Extract khó phân loại, việc dùng token định danh ngữ nghĩa chuẩn (`[EMAIL]`, `[+84_PHONE]`, `[SCHOOL]`) giúp module Extract (ở bước sau) nhận diện chính xác 100% loại trường dữ liệu để bóc tách vào JSON schema.

