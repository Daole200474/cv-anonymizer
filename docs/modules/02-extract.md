# Quy định trích xuất CV và JD

> [!IMPORTANT]
> **Phân định vai trò:** Đây là tài liệu **đặc tả trường dữ liệu và quy tắc trích xuất** cho module Extract, chia rõ thành hai luồng độc lập: **Phần A (Trích xuất CV)** và **Phần B (Chuẩn hóa và trích xuất JD)**.
> Hướng dẫn cài đặt và lệnh chạy nằm tại [`src/extract/README.md`](../../src/extract/README.md). Giải thích các thuật ngữ kỹ thuật xem tại [Từ điển dữ liệu](../architecture/04-data-dictionary.md).

---

# Phần A: Trích xuất Hồ sơ ứng viên (CV Extraction)

Luồng trích xuất CV chỉ đọc **CV đã ẩn danh** từ `data/private/cv/anonymized/`; tuyệt đối không đọc CV gốc, bảng ánh xạ hay [PII](../architecture/04-data-dictionary.md). Mục tiêu là tạo CV JSON chuẩn để dùng cho chấm điểm và kiểm tra hồ sơ.

## A.1. Các bước xử lý CV (theo 4 stage trong mã nguồn)

Luồng mã nguồn được tổ chức tại `src/extract/src/cv_extraction/stages/` gồm 3 bước chạy chính (pipeline `layout-gemini`) và 1 bước rà soát độc lập:

1. **Bước 1 — Trích xuất tọa độ và quy tắc (`stage_01_coordinate_extraction`):** Đọc tệp PDF CV đã ẩn danh, trích xuất văn bản kèm tọa độ, phân tích bố cục/mục (section) và tạo bản trích xuất sơ bộ cùng bằng chứng (`evidence`) một cách tất định (deterministic). Nếu trang PDF đã ẩn danh là ảnh quét toàn trang chỉ chứa các thẻ che `[FULL_NAME]`, `[SCHOOL]` mà thiếu lớp chữ nội dung, bộ đọc dự phòng `ocr_fallback.py` tự động gọi `Tesseract OCR` cục bộ (`vie+eng`) ngay trên bức ảnh đã che PII để khôi phục văn bản và tọa độ trước khi chuyển sang Bước 2.
2. **Bước 2 — Chuẩn hóa cấu trúc bằng Gemini (`stage_02_gemini_enrichment`):** Gửi **chỉ văn bản CV đã ẩn danh** cùng bằng chứng mục/tọa độ từ Bước 1 sang Google Gemini để chuẩn hóa cấu trúc và sửa gán trường. Không gửi PDF gốc, bảng ánh xạ hay CV chưa ẩn danh. Cần có `LLM_API_KEY` (hoặc `LLM_API_KEYS`); nếu Gemini hết thời gian chờ, hết hạn mức hoặc trả JSON không hợp lệ, hồ sơ bị dừng (`BLOCKED` / `EXTRACT_FAILED`) và không tạo dữ liệu chấm điểm.
3. **Bước 3 — Kiểm tra hợp đồng dữ liệu (`stage_03_contract_validation`):** Kiểm tra nghiêm ngặt JSON đầu ra theo `cv.schema.json`, kiểm tra placeholder, tính hợp lệ của mốc thời gian và ghi nhận `uncertain_fields` cho các trường thiếu bằng chứng trước khi lưu CV JSON chuẩn dùng cho bước chấm điểm.
4. **Bước 4 — Rà soát phân vùng lưới độc lập (`stage_04_grid_zone_review`):** Công cụ tách vùng lưới (`grid zone`) độc lập phục vụ kiểm tra, đánh giá chất lượng nhận diện bố cục CV (không nằm trên đường chạy chính sang Gemini).

---

## 1. Toàn bộ các trường thông tin trong một CV thực tế (Comprehensive CV Sections)

Trong thực tế, một bản CV có thể được ứng viên trình bày với rất nhiều mục (sections/fields) độc lập nhằm thể hiện các khía cạnh khác nhau của bản thân. Mỗi trường thông tin này là một loại nội dung riêng biệt, phục vụ một mục đích cụ thể:

| STT | Trường thông tin trong CV | Định nghĩa nội dung | Dạng dữ liệu đặc thù | Mức độ phổ biến |
| :---: | :--- | :--- | :--- | :--- |
| 1 | **Thông tin liên hệ & Định danh** *(Contact & Personal Info)* | Họ và tên, số điện thoại, email, địa chỉ, ảnh chân dung, link hồ sơ cá nhân. *(Đã được che/loại bỏ hoàn toàn ở bước Anonymize).* | Dữ liệu định danh PII | Bắt buộc có trên CV gốc |
| 2 | **Mục tiêu nghề nghiệp** *(Career Objective)* | Định hướng phát triển nghề nghiệp, vị trí ứng tuyển mục tiêu ngắn hạn hoặc dài hạn. | Đoạn văn / Câu ngắn | Thường có |
| 3 | **Tóm tắt hồ sơ / Giới thiệu bản thân** *(Summary / About Me)* | Đoạn văn tóm lược năng lực chuyên môn, số năm kinh nghiệm, điểm mạnh và giá trị mang lại. | Đoạn văn ngắn | Thường có |
| 4 | **Học vấn & Bằng cấp** *(Education & Degrees)* | Quá trình đào tạo chính quy, trường đại học/cao đẳng, bậc học, chuyên ngành, niên khóa và điểm GPA. | Danh sách mốc thời gian | Bắt buộc có |
| 5 | **Kinh nghiệm làm việc** *(Work Experience)* | Lịch sử công tác tại các công ty, doanh nghiệp, vị trí đảm nhiệm, thời gian làm việc và trách nhiệm dự án. | Danh sách mốc thời gian kèm công ty | Bắt buộc có |
| 6 | **Dự án cá nhân & Đồ án** *(Personal Projects & Capstones)* | Đồ án tốt nghiệp, đồ án môn học, sản phẩm pet projects, mã nguồn mở tự thực hiện độc lập (không thuộc công ty). | Danh sách dự án kèm công nghệ | Thường có |
| 7 | **Kỹ năng chuyên môn / Kỹ thuật** *(Technical / Hard Skills)* | Ngôn ngữ lập trình, hệ quản trị cơ sở dữ liệu, kiến trúc hệ thống, framework và công nghệ kỹ thuật cốt lõi. | Danh sách từ khóa chuyên môn | Bắt buộc có |
| 8 | **Công cụ & Nền tảng** *(Tools & Platforms)* | Các phần mềm, nền tảng hỗ trợ (Git, Docker, Postman, Jira, AWS, Linux, Figma...). | Danh sách từ khóa công cụ | Thường có |
| 9 | **Kỹ năng mềm** *(Soft Skills)* | Khả năng giao tiếp, làm việc nhóm, quản lý thời gian, giải quyết vấn đề, quy trình Agile/Scrum. | Danh sách từ khóa / Mô tả | Thường có |
| 10 | **Ngoại ngữ** *(Languages)* | Khả năng sử dụng các ngôn ngữ, mức độ thành thạo hoặc điểm số chứng chỉ (IELTS, TOEIC, JLPT...). | Danh sách kèm thang đo | Thường có |
| 11 | **Chứng chỉ chuyên môn** *(Certifications & Licenses)* | Chứng chỉ quốc tế, giấy phép nghề nghiệp, chứng nhận khóa đào tạo do tổ chức uy tín cấp. | Danh sách kèm đơn vị cấp | Thường có |
| 12 | **Giải thưởng & Thành tựu** *(Awards & Honors)* | Giải thưởng học thuật, thành tích thi đấu chuyên môn, học bổng tài năng, danh hiệu nhân viên xuất sắc. | Danh sách kèm năm đạt giải | Thường có |
| 13 | **Nghiên cứu khoa học & Bằng sáng chế** *(Publications & Patents)* | Bài báo hội nghị/tạp chí khoa học, ấn phẩm nghiên cứu hoặc bằng sáng chế đã công bố. | Danh mục tài liệu / Tên bài | Tùy chọn |
| 14 | **Hoạt động ngoại khóa & Tình nguyện** *(Activities & Volunteering)* | Tham gia câu lạc bộ, công tác tình nguyện xã hội, ban cán sự, tổ chức sự kiện cộng đồng. | Danh sách kèm vai trò | Tùy chọn |
| 15 | **Sở thích cá nhân** *(Interests & Hobbies)* | Thể thao, âm nhạc, nghệ thuật, đọc sách, nghiên cứu công nghệ trong thời gian rảnh rỗi. | Danh sách từ khóa | Tùy chọn |
| 16 | **Người tham chiếu** *(References)* | Thông tin người xác thực năng lực (họ tên, chức vụ, công ty, email, số điện thoại của quản lý/giảng viên). | Dữ liệu cá nhân bên thứ ba | Tùy chọn |

---

## 2. Trường BẮT BUỘC XÁC ĐỊNH

Trong bài toán trích xuất tự động và so khớp hồ sơ CV với mô tả công việc (JD), hệ thống chuẩn hóa các section thành những collection có mục đích rõ ràng. Chỉ field trong contract mới là dữ liệu đầu vào cho scoring.

Bảng dưới đây mô tả các field nội dung chính của contract:

| Nhãn chính | Nhãn gộp (Merged English Sections) | Link |
| :--- | :--- | :--- |
| `candidate_profile` | `Career Objective`, `Summary / About Me` *(Contact & Personal Info is anonymized in prior step)* | [Chi tiết candidate_profile](#candidate_profile) |
| `education` | `Education & Degrees` | [Chi tiết education](#education) |
| `work_experience` | `Work Experience` | [Chi tiết work_experience](#work_experience) |
| `projects` | `Personal Projects & Capstones`, dự án thực hiện trong công việc | [Chi tiết projects](#projects) |
| `skills` | `Technical / Hard Skills`, `Tools & Platforms`, `Soft Skills`, `Languages` | [Chi tiết skills](#skills) |
| `certifications` | `Certifications & Licenses` | [Chi tiết certifications](#certifications) |
| `awards`, `publications` | `Awards & Honors`, `Publications & Patents` | Có evidence thì lưu riêng; không phải tiêu chí mặc định |
| `other` | `Activities & Volunteering`, `Interests & Hobbies`, `References` | [Chi tiết other](#other) |

### `candidate_profile`

- Chỉ lưu target role và số năm kinh nghiệm có evidence; không lưu summary tự do.
- `total_years_experience` được tính từ `work_experience`, không lấy từ một câu tự khai nếu chưa đối chiếu mốc thời gian.
- Header/profile là vùng ngữ nghĩa của field này; tên, liên hệ, ảnh và nhân khẩu học trong vùng đó vẫn bị anonymize và không được ghi thành giá trị JSON.
- Chức danh nằm trong header vẫn có thể vào field này nếu không chứa PII.

### `education`

- Lưu bậc học, chuyên ngành, khoảng thời gian và GPA khi có.
- Chỉ lưu bằng cấp, chuyên ngành, năm học và GPA. Tên trường đã bị che không được đưa vào JSON scoring.

### `work_experience`

- Giữ role, mốc thời gian, loại hình làm việc và trách nhiệm có bằng chứng.
- Không lưu tên công ty/khách hàng hoặc placeholder đã che.

### `projects`

- Dùng một collection duy nhất cho mọi dự án. `source_type: work` liên kết bằng
  `work_experience_id`; `source_type: personal` dành cho đồ án, capstone, pet
  project, side project và dự án tự thực hiện.
- Có thể chứa role, domain, thời gian, team size, technology và responsibilities khi có evidence.

### `skills`

- Kỹ năng kỹ thuật vào `skills.technical_skills`; tool/framework vào `skills.tools`.
- Heading `Languages` hoặc `Ngoại ngữ` không tạo field mới mà ghi vào `skills.languages`.

### `certifications`

- Chỉ dành cho certificate và license có bằng chứng rõ ràng. Award/achievement có
  collection riêng `awards`; publication có collection riêng `publications`.
- Khóa học chỉ đưa vào đây khi thể hiện chứng nhận/bằng cấp; nếu là sản phẩm học tập thì đánh giá để đưa vào `projects`.

### `other`

- Là vùng chứa tạm các nội dung chưa đủ chắc chắn ở Bước 1, không phải trường chính của CV JSON và không đi thẳng vào chấm điểm.
- Ở Bước 2 (`stage_02_gemini_enrichment`), nội dung đã ẩn danh của vùng này được gửi cùng bản trích xuất sơ bộ sang Gemini để đối chiếu với danh sách trường chuẩn.
- Gemini chỉ được trả về một trong ba kết quả: ánh xạ vào một trường chuẩn kèm bằng chứng, giữ lại để người dùng xem xét, hoặc loại bỏ (`discard`).
- Nếu không có bằng chứng, hệ thống loại bỏ nội dung; không cho phép LLM tự tạo trường mới hoặc suy diễn dữ kiện.

---

## 3. Trường hệ thống không tạo vùng bao

| Trường | Quy tắc |
| :--- | :--- |
| `document_id` | UUID nội bộ, không lấy từ nội dung CV. |
| `extraction_metadata` | Do pipeline ghi nhận. |
| `evidence` | Evidence đã che gồm id, trang, text và toạ độ (nếu có); liên kết qua `evidence_ids`. |
| `uncertain_fields` | Do validator hoặc LLM ghi nhận khi thông tin suy luận/mơ hồ; không phải field nội dung CV. |

---

---

# Phần B: Chuẩn hóa và trích xuất Mô tả công việc (JD Normalization)

## B.1. Mục đích và ranh giới dữ liệu

- Chuyển đổi nội dung mô tả công việc ([JD](../architecture/04-data-dictionary.md)) dạng văn bản tự do do nhà tuyển dụng nhập thành cấu trúc dữ liệu chuẩn dùng cho bộ chấm điểm CV tất định (deterministic).
- Trước khi gửi sang bộ phân tích [LLM](../architecture/04-data-dictionary.md) (Gemini), hệ thống tạo một bản sao tạm đã lọc bỏ các thông tin không liên quan đến chấm điểm: phúc lợi, lương thưởng, thông tin liên hệ, lịch làm việc, địa điểm và hướng dẫn nộp hồ sơ. Nội dung JD gốc vẫn được giữ nguyên trong quy trình nhà tuyển dụng.
- Quá trình này không làm thay đổi luồng trích xuất CV, và LLM không bao giờ trực tiếp quyết định điểm số cuối cùng.

## B.2. Phân loại yêu cầu trích xuất từ JD

- **`requirements[]` (dùng để chấm điểm):** Chỉ chứa các tiêu chí rõ ràng, đo đếm được thuộc đúng 6 nhóm:
  1. `experience` (Kinh nghiệm làm việc — bắt buộc có ngưỡng số năm cụ thể `minimum_years`)
  2. `skills` (Kỹ năng chuyên môn)
  3. `tools` (Công cụ và công nghệ)
  4. `education` (Học vấn)
  5. `certifications` (Chứng chỉ)
  6. `languages` (Ngoại ngữ — có ngưỡng CEFR hoặc chứng chỉ cụ thể)
  Thuật toán chấm điểm chỉ đọc duy nhất mảng này.
- **`review_requirements[]` (chỉ hiển thị tham khảo, không chấm điểm):** Chứa các yêu cầu định tính như làm việc nhóm, giao tiếp, giải quyết vấn đề, hoặc yêu cầu kinh nghiệm/ngoại ngữ không có ngưỡng định lượng (ví dụ *"có kinh nghiệm SQL"*, *"tiếng Anh tốt"*). Hệ thống tuyệt đối không tự suy diễn ra số năm hay mức điểm cho nhóm này.
- **`responsibilities[]`:** Chứa mô tả nhiệm vụ công việc của vị trí, không phải tiêu chí đánh giá ứng viên.
- **Nhóm lựa chọn thay thế:** Khi JD nêu rõ nhiều lựa chọn kèm số năm (ví dụ *"2 năm kinh nghiệm Java hoặc .NET"*), hệ thống giữ nguyên thành một nhóm lựa chọn; khi chấm điểm chỉ chấp nhận bằng chứng kinh nghiệm có mốc thời gian khớp đúng lựa chọn đó.

## B.3. Đánh giá trên tập dữ liệu JD (Corpus Evaluation)

Script `src/extract/scripts/normalize_jd_corpus.py` chia tập dữ liệu JD theo tỷ lệ cố định 75/25 (development/holdout) dựa trên mã băm [SHA-256](../architecture/04-data-dictionary.md) đã sắp xếp. Tệp thống kê và kết quả chuẩn hóa được ghi vào `data/private/jd/` và không được commit lên Git.

---

## Schema và đầu ra

- CV schema: [`src/extract/schemas/cv.schema.json`](../../src/extract/schemas/cv.schema.json)
- JD schema: [`src/extract/schemas/jd.schema.json`](../../src/extract/schemas/jd.schema.json)
- Bộ xử lý JD: [`src/extract/src/jd_extraction/`](../../src/extract/src/jd_extraction/)

Đầu ra chỉ lưu cục bộ (không commit):

- CV JSON: `data/private/cv/extracted/`
- Kết quả chuẩn hóa JD: `data/private/jd/`
- Dữ liệu kiểm tra bố cục và vùng `other`: `data/private/cv/reviews/` hoặc `data/private/cv/layout-reviews/`
