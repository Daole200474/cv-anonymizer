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

---

## 1. Trường BẮT BUỘC XÁC ĐỊNH (Canonical extraction fields)

`Nhãn` là heading hoặc từ đồng nghĩa giúp khoanh vùng, không phải field JSON mới. `Trường` là field đích duy nhất trong CV JSON. Mọi heading lạ hoặc nội dung không đủ evidence phải vào `other`.

| Thông tin | Nhãn | Trường | Link |
| :--- | :--- | :--- | :--- |
| Mục tiêu nghề nghiệp, profile, summary, giới thiệu và chức danh mục tiêu | `Profile`, `Summary`, `Objective`, `About me`, `Giới thiệu`, `Mục tiêu nghề nghiệp` | `candidate_profile` | [Chi tiết candidate profile](#candidate_profile) |
| Học vấn, bằng cấp, chuyên ngành, GPA | `Education`, `Academic Background`, `Học vấn`, `Trình độ học vấn` | `education` | [Chi tiết education](#education) |
| Công việc tại công ty, freelance, dự án cho khách hàng hoặc dự án trong thời gian làm việc | `Work Experience`, `Employment History`, `Kinh nghiệm làm việc`, `Kinh nghiệm` | `work_experience` | [Chi tiết work experience](#work_experience) |
| Đồ án, pet project, side project hoặc dự án cá nhân không có quan hệ thuê mướn | `Projects`, `Personal Projects`, `Dự án`, `Đồ án`, `Dự án cá nhân` | `personal_projects` | [Chi tiết personal projects](#personal_projects) |
| Kỹ năng chuyên môn, công cụ và ngoại ngữ | `Skills`, `Technical Skills`, `Core Competencies`, `Kỹ năng`, `Ngoại ngữ`, `Languages` | `skills` | [Chi tiết skills](#skills) |
| Chứng chỉ, giấy phép nghề nghiệp, giải thưởng và thành tựu có bằng chứng | `Certifications`, `Certificates`, `Awards`, `Achievements`, `Licenses`, `Chứng chỉ`, `Giải thưởng`, `Thành tựu` | `certifications` | [Chi tiết certifications](#certifications) |
| Nội dung không có heading phù hợp, heading lạ, vùng mơ hồ, interests, activities, portfolio hoặc references | Không có nhãn chuẩn hoặc không đủ evidence | `other` | [Chi tiết other](#other) |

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

## 2. Trường hệ thống không tạo vùng bao

| Trường | Quy tắc |
| :--- | :--- |
| `document_id` | UUID nội bộ, không lấy từ nội dung CV. |
| `extraction_metadata` | Do pipeline ghi nhận. |
| `contact` | Luôn giữ giá trị `null` vì PII đã bị che; không khoanh vùng để trích xuất. |
| `uncertain_fields` | Do validator hoặc LLM ghi nhận khi thông tin suy luận/mơ hồ; không phải field nội dung CV. |

---

## 3. Schema và đầu ra

- CV schema: [`src/extract/schemas/cv.schema.json`](../../src/extract/schemas/cv.schema.json)
- CV sample: [`src/extract/schemas/cv.sample.json`](../../src/extract/schemas/cv.sample.json)
- JD schema: [`src/extract/schemas/jd.schema.json`](../../src/extract/schemas/jd.schema.json)
- JD parser: [`src/extract/src/jd_extraction/`](../../src/extract/src/jd_extraction/)

Output local-only:

- CV JSON: `data/private/cv/extracted/`
- Layout review và vùng `other`: `data/private/cv/reviews/` hoặc `data/private/cv/layout-reviews/`

Không commit file trong `data/private/`.
