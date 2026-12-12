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
| 12 | **Giải thưởng & Thành tựu** *(Awards & Honors)* | Giải thưởng học thuật, thành tích thi đấu chuyên môn, học bổng, danh hiệu. *(Khử nhận dạng thành nhãn loại giải rộng; không kèm tên giải/hạng/năm).* | Nhãn an toàn không tính điểm | Thường có |
| 13 | **Nghiên cứu khoa học & Công bố** *(Publications & Patents)* | Bài báo hội nghị/tạp chí khoa học, bản thảo xét duyệt, nghiên cứu hoặc bằng sáng chế. *(Khử nhận dạng thành nhãn trạng thái và có thể kèm chủ đề rộng; không kèm tên bài/DOI/URL/năm).* | Nhãn an toàn không tính điểm | Tùy chọn |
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
| `awards`, `publications` | `Awards & Honors`, `Publications & Patents` | Chỉ lưu nhãn an toàn sau khử nhận dạng (gộp trùng, `year: null`, `score: null`); không tính điểm |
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

### `awards` và `publications`

- Việc khử nhận dạng tên bài báo, tác giả, nơi công bố, DOI, URL, tên giải thưởng, đơn vị tổ chức, cuộc thi, hạng và năm được thực hiện **trước** tại module `anonymize`, không gửi tên nguyên văn sang Gemini. Loại giải thưởng hoặc chủ đề nghiên cứu rộng được giữ dưới dạng nhãn cố định.
- Bước 1 (`stage_01_coordinate_extraction`) nhận diện tiêu đề mục tiếng Việt/Anh cho cả `awards` và `publications` cũng như các dòng nhãn an toàn đứng riêng.
- Bước 2 (`stage_02_gemini_enrichment`) chỉ trích xuất đúng tập nhãn an toàn đã xuất hiện trong văn bản sau ẩn danh:
  - `awards`: nhãn loại giải từ tập cố định, ví dụ `Có giải thưởng trong cuộc thi lập trình`, `Có giải thưởng nghiên cứu khoa học`, `Có học bổng` (mỗi nhãn phân biệt tối đa 1 mục).
  - `publications`: một trong ba trạng thái `Có công bố khoa học`, `Có bản thảo đang xét duyệt`, `Có nghiên cứu khoa học`, có thể kèm mô tả chuyên môn cố định như `về xử lý CV và tuyển dụng`, `về mô hình học máy`, `về kiểm thử phần mềm` (mỗi nhãn phân biệt tối đa 1 mục).
- Bước 3 (`stage_03_contract_validation`) gộp các nhãn trùng, đặt `year: null` và `score: null`, bảo toàn nhãn an toàn (không loại nhầm như thẻ `[PLACEHOLDER]`), và loại bỏ mọi chuỗi tên gốc chưa khử nhận dạng khỏi JSON chuẩn cũng như `evidence[]` (chỉ ghi nhận cờ loại trừ trong `uncertain_fields` mà không chép lại tên gốc).
- Tiêu đề mục trống không tạo mục thành tích; không nhầm công bố khoa học với thao tác publish phần mềm, triển khai website hay mô tả công việc. Hai nhóm này không bao giờ tham gia tiêu chí, trọng số, điểm hay xếp hạng.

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
  6. `languages` (Ngoại ngữ — tên ngôn ngữ, kỹ năng sử dụng và ngưỡng nếu JD nêu rõ)
  Thuật toán chấm điểm chỉ đọc duy nhất mảng này.
- **`review_requirements[]` (tương thích dữ liệu cũ):** Trích văn bản mới trả mảng rỗng, không có bước review chặn xử lý. Nội dung không chấm điểm được giữ trong `source.additional_qualifications`. Kỹ năng chuyên môn được nêu rõ vẫn là tiêu chí chuyên môn; yêu cầu ngoại ngữ không cần điểm số để được trích vào `languages`. Không tự suy diễn số năm, CEFR hoặc điểm chứng chỉ.
- **Kỹ năng ngoại ngữ:** `language_skills` gồm giao tiếp, nghe, nói, đọc và viết. Đọc hiểu tiếng Anh không tự đáp ứng giao tiếp tiếng Anh; giao tiếp bao hàm nghe/nói, không tự bao hàm đọc/viết. JD chỉ nêu tiếng Anh thì kiểm tra tên ngôn ngữ; JD nêu thêm ngưỡng và kỹ năng thì phải đáp ứng cả hai.
- **Công cụ AI trong CV:** Tên sản phẩm AI nêu rõ trong kỹ năng, công việc hoặc dự án được giữ ở `skills.tools`. Việc dùng AI để viết/debug code được giữ thêm dưới năng lực `AI-assisted Coding` khi có câu nguồn hỗ trợ. Biết lý thuyết AI/ML, dùng VS Code hoặc dự định học một công cụ không tự chứng minh đã dùng công cụ AI. Yêu cầu chung về AI tools có thể nhận các sản phẩm tương ứng qua nhóm năng lực; yêu cầu đích danh sản phẩm vẫn phải có bằng chứng đúng sản phẩm đó.
- **`responsibilities[]`:** Giữ câu nhiệm vụ đầy đủ để hiển thị; công nghệ và năng lực kỹ thuật trong câu đồng thời được trích vào `requirements[]` để so khớp, không cộng thêm điểm cho cả câu nhiệm vụ.
- **Nhóm lựa chọn thay thế:** Khi JD nêu rõ nhiều lựa chọn kèm số năm (ví dụ *"2 năm kinh nghiệm Java hoặc .NET"*), hệ thống giữ nguyên thành một nhóm lựa chọn; khi chấm điểm chỉ chấp nhận bằng chứng kinh nghiệm có mốc thời gian khớp đúng lựa chọn đó.
- **Không nhân đôi tiêu chí:** Danh sách kỹ năng kiểm thử chức năng, tích hợp, hồi quy và API được tách thành từng kỹ năng; không giữ thêm tiêu chí tổng hợp trùng với các kỹ năng đó ở cùng mức ưu tiên. Nhóm lựa chọn thay thế vẫn giữ nguyên.
- **Chuẩn hóa kỹ năng QA:** Nhận diện cả danh sách testing chỉ phân cách bằng khoảng trắng; `test planning and test case design` tách thành `Test Planning` và `Test Case Design`. Lập kế hoạch không tự suy ra thiết kế test case hoặc quản lý lỗi. Kinh nghiệm ngành tài chính/fintech không có ngưỡng số năm được giữ ở `domain_context` tham khảo, với câu và mức ưu tiên từ nguồn nếu xác định được.
- **Năng lực kiểm thử hệ thống:** Tách dữ liệu thời gian thực, tích hợp nhiều dịch vụ, hệ thống phân tán và hệ thống có tải truy cập biến động thành các kỹ năng riêng khi được nêu rõ. Loại nhãn tổng hợp chồng lặp; không tự suy ra hệ thống phân tán từ nhiều dịch vụ, chỉ trích năng lực kỹ thuật từ nhiệm vụ và không biến lựa chọn thay thế thành các yêu cầu đồng thời.
- **Phạm vi số năm:** Trong câu *"3–6 năm kiểm thử phần mềm, trong đó có kinh nghiệm web/mobile"*, ngưỡng tối thiểu 3 năm chỉ áp dụng cho kinh nghiệm kiểm thử phần mềm. Không tự gán 3 năm cho web/mobile. Bộ sửa tất định chỉ xử lý khi tên tiêu chí khớp trực tiếp mệnh đề nguồn; prompt cũng yêu cầu không suy diễn số năm cho mệnh đề phụ.
- **Giữ nghĩa nguồn:** Khi chuyển ngoại ngữ định tính sang tham khảo, giữ câu nguồn và mức bắt buộc/ưu tiên; không đổi đọc hiểu tài liệu thành giao tiếp tiếng Anh. *"Jira hoặc công cụ tương đương"* giữ tên Jira để hiển thị và dùng nhãn năng lực công cụ quản lý lỗi để so khớp. Học vấn giữ cả lựa chọn lĩnh vực liên quan khi nguồn cho phép.

## B.3. Kiểm chứng câu nguồn và lượt rà soát Gemini

Parser dùng JSON schema cho phản hồi Gemini và yêu cầu `source_quote` tạm thời
trên mỗi tiêu chí. Chỉ câu nguồn khớp với phần yêu cầu ứng viên mới được dùng để
chuẩn hóa tiêu chí; phần nhiệm vụ không tự trở thành yêu cầu chấm điểm. Trường
tạm này được loại bỏ trước khi ghi JD canonical. Tiêu chí không xác minh được
được ghi nhận trong `uncertain_fields` thay vì âm thầm đưa vào scoring.

Khi nhận diện được phần yêu cầu, parser gọi Gemini một lần cho vai trò/nhiệm vụ,
sau đó trích từng nhóm bốn đơn vị yêu cầu, tối đa 80 đơn vị. Vượt giới hạn sẽ
dừng trước khi gọi API. Mỗi nhóm phải khai báo đủ đơn vị; phản hồi sai schema
được yêu cầu sửa một lần, sau đó dừng nếu vẫn sai. Khi không nhận diện được
đơn vị yêu cầu, parser giữ luồng trích toàn văn và audit. `LLM_JD_AUDIT=0`
chọn luồng một lượt. Retry kết nối có thể tăng số request.
Chỉ văn bản đã lọc được gửi đi. Ví dụ tổng hợp trong prompt và quy tắc có bằng
chứng nguồn là cải tiến inference, không huấn luyện lại trọng số mô hình.
`source.quality_audit` và ledger không phải tỷ lệ chính xác.

Danh sách công cụ mang tính ví dụ được giữ trong metadata, không biến mọi ví dụ
thành tiêu chí bắt buộc. Khả năng viết SQL tách khỏi việc biết một RDBMS.
JD v2 lưu diagnostics với severity info/warning/blocking. Warning gắn requirement
loại item đó; blocking hoặc không còn requirement chặn publish và scoring. Chỉ
yêu cầu ứng viên có nguồn được chấm; nhiệm vụ và tech stack giữ làm ngữ cảnh.
Mục tham khảo không được chấm. Hợp đồng cũ giữ hành vi tương thích, bao gồm cờ
`review_required` không chặn. Trạng thái `ready` không chứng minh độ chính xác
ngữ nghĩa. Xem [ADR-007](../architecture/adr/ADR-007-jd-v2-source-contract.md).

Bullet yêu cầu kết thúc bằng dấu hai chấm không làm đóng phần bắt buộc. Các
bullet con thụt vào được giữ cùng câu cha để bảo toàn ngữ cảnh bằng cấp/ngành
học và danh sách ví dụ công nghệ. Link Markdown được bỏ URL nhưng giữ chữ hiển
thị trước khi lọc liên hệ. Nếu yêu cầu bắt buộc chứa `[protected info]`, parser
ghi nhận nguồn bị che trong metadata, không đoán tên công nghệ và không chặn scoring.

Nhóm lựa chọn trùng nhau không được tăng trọng số nhiều lần. Điều kiện bằng cấp
kết hợp chứng chỉ theo nhánh lựa chọn, trạng thái sinh viên và giấy giới thiệu
được giữ trong `source.additional_qualifications` khi contract không thể biểu diễn đúng điều kiện, không yêu cầu review. Thời
gian cam kết thực tập không được chuyển thành số năm kinh nghiệm. Quy tắc dự
phòng về kiểm thử phải có ngữ cảnh kiểm thử, không áp cho mọi JD kỹ thuật.

Kỹ năng, công nghệ, giao thức và kiến trúc nêu rõ trong phần nhiệm vụ cũng được
trích thành tiêu chí `skills`/`tools`; câu nhiệm vụ đầy đủ vẫn được giữ để hiển thị.
Tiêu chí trùng được gộp; mức ưu tiên và nhóm lựa chọn trong phần yêu cầu được giữ.
Điều kiện 1–3 năm vẫn ghi nhận ngưỡng tối thiểu 1 năm và cận trên 3 năm; nếu JD
chấp nhận Fresher, lưu điều kiện đó và hiển thị cấp bậc Fresher khi chưa có cấp
bậc rõ ràng khác. Các chẩn đoán trích xuất, kể cả cờ review trong JD đã lưu,
không ngăn bước scoring; kiểm tra schema hợp lệ vẫn áp dụng.

## B.4. Đánh giá trên tập dữ liệu JD (Corpus Evaluation)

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
