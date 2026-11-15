# Quy định trích xuất CV và JD (CV and JD Extraction Policy)

> [!IMPORTANT]
> **Phân định vai trò:** Đây là tài liệu **đặc tả trường dữ liệu và quy tắc trích xuất** cho module Extract. Hướng dẫn cài đặt, cấu hình reader và lệnh chạy nằm tại [`src/extract/README.md`](../../src/extract/README.md).

Module chỉ đọc **CV đã che** từ `data/private/cv/anonymized/`; không được đọc CV gốc, mapping hoặc PII. Mục tiêu là tạo CV JSON chuẩn để dùng cho scoring, review tuyển dụng và dữ liệu huấn luyện đã được phê duyệt.

## Các bước làm / Processing steps

1. Đọc PDF CV đã che và tái tạo bố cục trang.
2. Xác định grid zone, lane/cột và heading trong từng lane.
3. Khoanh vùng theo heading; heading chỉ bao nội dung trong cùng lane, đến heading hợp lệ tiếp theo.
4. Gán vùng vào một trong sáu trường CV chuẩn. Vùng không đủ chắc chắn luôn là `other`.
5. Đưa từng vùng `other` đã che sang LLM để phân loại có evidence; LLM chỉ được map vào trường chuẩn hoặc loại bỏ.
6. Chuẩn hóa, validate theo schema và ghi CV JSON. Không đủ evidence thì ghi `uncertain_fields`, không biến suy luận thành dữ kiện.

### Xử lý Gemini cho reader mặc định

Reader `layout-gemini` gửi **chỉ text CV đã anonymize** cùng evidence section/toạ độ deterministic tới Google Gemini để chuẩn hoá và sửa gán field. Không gửi PDF gốc, mapping hay CV chưa che. Cần có `LLM_API_KEY`; nếu Gemini timeout, hết quota hoặc trả JSON không qua validation, document bị `BLOCKED` và không có JSON cho scoring.

Luồng source được tổ chức trong `src/cv_extraction/stages/`: `stage_01_coordinate_extraction` (evidence deterministic), `stage_02_gemini_enrichment` (Gemini chỉ sửa cấu trúc có evidence), `stage_03_contract_validation` (schema, placeholder và timeline), và `stage_04_grid_zone_review` (review độc lập).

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

## 2. Trường BẮT BUỘC XÁC ĐỊNH (Gộp các trường về 7 Nhãn chính)

Trong bài toán trích xuất tự động và so khớp hồ sơ CV với mô tả công việc (JD), việc duy trì 16 trường riêng lẻ sẽ làm phân mảnh dữ liệu và gây nhiễu cho mô hình chấm điểm. Do đó, hệ thống chuẩn hóa bằng cách **gộp toàn bộ 16 trường thực tế ở Mục 1 về 7 Trường chính (Nhãn chính)**.

Bảng dưới đây gom gộp toàn bộ 16 trường thực tế ở Mục 1 về đúng 7 Nhãn chính của hệ thống:

| Nhãn chính | Nhãn gộp (Merged English Sections) | Link |
| :--- | :--- | :--- |
| `candidate_profile` | `Career Objective`, `Summary / About Me` *(Contact & Personal Info is anonymized in prior step)* | [Chi tiết candidate_profile](#candidate_profile) |
| `education` | `Education & Degrees` | [Chi tiết education](#education) |
| `work_experience` | `Work Experience` | [Chi tiết work_experience](#work_experience) |
| `personal_projects` | `Personal Projects & Capstones` | [Chi tiết personal_projects](#personal_projects) |
| `skills` | `Technical / Hard Skills`, `Tools & Platforms`, `Soft Skills`, `Languages` | [Chi tiết skills](#skills) |
| `certifications` | `Certifications & Licenses`, `Awards & Honors` | [Chi tiết certifications](#certifications) |
| `other` | `Publications & Patents`, `Activities & Volunteering`, `Interests & Hobbies`, `References` | [Chi tiết other](#other) |

### `candidate_profile`

- Chỉ lưu target role và summary có liên quan trực tiếp tới năng lực nghề nghiệp.
- `total_years_experience` được tính từ `work_experience`, không lấy từ một câu tự khai nếu chưa đối chiếu mốc thời gian.
- Header/profile là vùng ngữ nghĩa của field này; tên, liên hệ, ảnh và nhân khẩu học trong vùng đó vẫn bị anonymize và không được ghi thành giá trị JSON.
- Chức danh nằm trong header vẫn có thể vào field này nếu không chứa PII.

### `education`

- Lưu bậc học, chuyên ngành, khoảng thời gian và GPA khi có.
- Tên trường đã được anonymize thành `[SCHOOL]`; vẫn giữ placeholder để bảo toàn cấu trúc dữ liệu.

### `work_experience`

- Có công ty thuê, khách hàng thật, freelance có trả phí hoặc dự án thực hiện trong thời gian làm việc thì thuộc field này.
- Dự án nội bộ không tách thành `personal_projects`, nhằm tránh tính trùng kinh nghiệm.
- Tên công ty/khách hàng đã che vẫn được giữ bằng placeholder như `[ORGANIZATION]` hoặc `[CLIENT]`.

### `personal_projects`

- Dành cho đồ án môn học, đồ án tốt nghiệp, pet project, side project và dự án tự thực hiện không có quan hệ thuê mướn.
- Có thể chứa role, thời gian, team size, technology và responsibilities khi có evidence.

### `skills`

- Kỹ năng kỹ thuật vào `skills.technical_skills`; tool/framework vào `skills.tools`.
- Heading `Languages` hoặc `Ngoại ngữ` không tạo field mới mà ghi vào `skills.languages`.

### `certifications`

- Dùng chung cho certificate, license, award và achievement có bằng chứng rõ ràng.
- Khóa học chỉ đưa vào đây khi thể hiện chứng nhận/bằng cấp; nếu là sản phẩm học tập thì đánh giá để đưa vào `personal_projects`.

### `other`

- Là hàng chờ cục bộ, không phải field của CV JSON chính và không đi thẳng vào scoring hoặc training.
- Chỉ gửi nội dung **đã che** của vùng này cho LLM cùng danh sách sáu field chuẩn.
- LLM phải trả về một trong ba kết quả: map vào một field chuẩn kèm evidence, giữ để human review, hoặc `discard`.
- Nếu không có evidence, hệ thống loại bỏ nội dung; không cho phép LLM tạo field mới hoặc bịa dữ kiện.

---

## 3. Trường hệ thống không tạo vùng bao

| Trường | Quy tắc |
| :--- | :--- |
| `document_id` | UUID nội bộ, không lấy từ nội dung CV. |
| `extraction_metadata` | Do pipeline ghi nhận. |
| `contact` | Luôn giữ giá trị `null` vì PII đã bị che; không khoanh vùng để trích xuất. |
| `uncertain_fields` | Do validator hoặc LLM ghi nhận khi thông tin suy luận/mơ hồ; không phải field nội dung CV. |

---

## 4. Schema và đầu ra

- CV schema: [`src/extract/schemas/cv.schema.json`](../../src/extract/schemas/cv.schema.json)
- CV sample: [`src/extract/schemas/cv.sample.json`](../../src/extract/schemas/cv.sample.json)
- JD schema: [`src/extract/schemas/jd.schema.json`](../../src/extract/schemas/jd.schema.json)
- JD parser: [`src/extract/src/jd_extraction/`](../../src/extract/src/jd_extraction/)

Output local-only:

- CV JSON: `data/private/cv/extracted/`
- Layout review và vùng `other`: `data/private/cv/reviews/` hoặc `data/private/cv/layout-reviews/`

Không commit file trong `data/private/`.
