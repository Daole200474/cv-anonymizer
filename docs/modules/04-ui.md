# UI tuyển dụng CV–JD (local MVP)

## 1. Mục đích và phạm vi

Module [`src/ui/`](../../src/ui/) là giao diện web xây dựng bằng FastAPI + Jinja2 chạy local cho hai đối tượng người dùng chính:
- **Nhà tuyển dụng (Recruiter)**: Tạo tin tuyển dụng, chuẩn hóa JD, theo dõi tiến trình xử lý, đánh giá hồ sơ ứng viên dưới dạng ẩn danh (blind review) và mở thông tin liên hệ có lưu vết kiểm toán (audit trail).
- **Ứng viên (Candidate)**: Tìm kiếm các vị trí đang mở, đọc đầy đủ tiêu chí JD và nộp hồ sơ (CV) định dạng PDF hoặc DOCX.

> [!NOTE]
> Đây là giao diện tuyển dụng và quản lý hồ sơ ứng viên. Nó tách biệt hoàn toàn với:
> - **Giao diện che CV nội bộ**: `src/anonymize/ui/anonymizer/` (dùng để gán nhãn, kiểm tra thuật toán che thực thể PII).
> - **Viewer CV đã che**: `src/anonymize/ui/viewer/` (xem trực quan file PDF đã che đỏ/đen).

### Nguyên lý cốt lõi: Tuyển dụng bảo vệ quyền riêng tư (Privacy-First Hiring)
Giao diện tuân thủ nguyên tắc tuyển dụng không thiên vị:
1. **Tuyệt đối không để lộ danh tính ứng viên trước khi đánh giá**: Tên file CV gốc (thường chứa họ tên như `Nguyen_Van_A_CV.pdf`), email, số điện thoại, ảnh thẻ và địa chỉ cá nhân bị ẩn khỏi giao diện recruiter.
2. **Định danh ẩn danh**: Ứng viên được hiển thị bằng mã định danh an toàn (ví dụ: `Ứng viên #a1b2c3d4`).
3. **Đánh giá dựa trên bằng chứng (Evidence-based)**: Recruiter chỉ xem xét điểm so khớp năng lực với JD và các trích xuất kỹ năng, kinh nghiệm, học vấn đã qua bước che PII.
4. **Mở liên hệ có kiểm toán (Audited Reveal)**: Chỉ mở thông tin liên hệ khi ứng viên đã vượt qua vòng sơ tuyển năng lực; thao tác mở bắt buộc phải nhập lý do và được ghi nhận vĩnh viễn vào nhật ký kiểm toán.

> [!IMPORTANT]
> **Hiện trạng thực thi**: UI đã tích hợp đầy đủ pipeline worker ngầm (Background Worker) tự động xử lý tuần tự qua các giai đoạn: tiếp nhận (`received`), che PII (`anonymized`), trích xuất schema (`extracted`), so khớp chấm điểm (`scored`), thẩm định tin cậy (`reviewed`) và quản lý thử lại tại bước lỗi (`failed`/`retry`).

---

## 2. Cấu trúc mã nguồn và trách nhiệm

| File / Thư mục | Trách nhiệm |
| --- | --- |
| [`src/ui/app.py`](../../src/ui/app.py) | FastAPI routes, cấu hình SQLite schema/migration, xác thực job mở, chuẩn hóa JD, nhận upload và lưu audit |
| [`src/ui/templates/`](../../src/ui/templates/) | Các template Jinja2 render giao diện; tự động escape dữ liệu chống XSS |
| [`src/ui/static/styles.css`](../../src/ui/static/styles.css) | Toàn bộ style cốt lõi: navbar, card, form, grid, status badges, responsive layout |
| [`src/ui/static/job-form.css`](../../src/ui/static/job-form.css) | Giao diện hai chế độ nhập JD (nhập trường & dán text) và các ô cấu hình tuyển dụng |
| [`src/ui/static/open-jobs.css`](../../src/ui/static/open-jobs.css) | Định dạng nhãn trạng thái và ngày đăng tuyển trên thẻ việc làm |
| [`src/ui/static/i18n.js`](../../src/ui/static/i18n.js) | Chuyển đổi ngôn ngữ song ngữ Tiếng Việt (VI) và Tiếng Anh (EN) phía client qua localStorage |
| [`src/ui/tests/test_ui.py`](../../src/ui/tests/test_ui.py) | Kiểm thử hồi quy tự động cho các route và hành vi UI bằng dữ liệu tổng hợp (synthetic) |
| [`src/extract/src/jd_extraction/`](../../src/extract/src/jd_extraction/) | JD parser và validator dùng chung; UI gọi lại module này, không viết parser riêng |

### Danh mục URL, Template và Phân quyền

| URL | Method | Template | Đối tượng | Chức năng chính |
| --- | --- | --- | --- | --- |
| `/` | `GET` | `home.html` | Mọi người | Trang chủ điều hướng: chọn luồng Ứng viên hoặc Nhà tuyển dụng |
| `/jobs/open` | `GET` | `open_jobs.html` | Ứng viên | Liệt kê danh sách các job công khai đang trong thời hạn và còn quota nhận CV |
| `/apply/{job_id}` | `GET` | `apply.html` / `closed_job.html` | Ứng viên | Xem đầy đủ yêu cầu JD (skills, kinh nghiệm, học vấn...) và form nộp CV (hoặc báo job đã đóng) |
| `/submit/{job_id}` | `POST` | `submitted.html` | Ứng viên | Tiếp nhận file PDF/DOCX, xác nhận consent, lưu file và tạo submission `received` |
| `/recruiter/login` | `GET` | `login.html` | Recruiter | Trang đăng nhập local cho nhà tuyển dụng |
| `/login` | `POST` | Redirect | Recruiter | Xử lý kiểm tra mật khẩu (bcrypt) và cấp cookie `recruiter_id` |
| `/jobs` | `GET` | `jobs.html` | Recruiter | Dashboard: Thống kê tổng số job, job đang mở, tổng CV và form tạo tin tuyển dụng mới |
| `/jobs` | `POST` | Redirect | Recruiter | Xử lý tạo job mới theo chế độ form hoặc dán JD |
| `/jobs/{job_id}` | `GET` | `job.html` | Chủ job | Chi tiết job: Cấu hình nhận CV, JD JSON đã chuẩn hóa, đổi trạng thái nhanh, danh sách ứng viên ẩn danh |
| `/jobs/{job_id}/edit` | `GET`, `POST` | `edit_job.html` | Chủ job | Chỉnh sửa tiêu đề, mô tả, nội dung JD và điều chỉnh quota / thời hạn |
| `/jobs/{job_id}/status` | `POST` | Redirect | Chủ job | Cập nhật nhanh trạng thái job (`draft` / `open` / `closed`) |
| `/jobs/{job_id}/retry-jd` | `POST` | Redirect | Chủ job | Thử chuẩn hóa lại JD text/JSON khi parser bị lỗi hoặc thiếu API key |
| `/candidates/{submission_id}` | `GET` | `candidate.html` | Chủ job | Xem chi tiết ứng viên: Pipeline tiến trình, điểm so khớp tiêu chí, evidence trích xuất, trust review và mở liên hệ |
| `/candidates/{submission_id}/trust` | `POST` | Redirect | Chủ job | Lưu đánh giá độ tin cậy (trust review) ở cấp trường dữ liệu kèm audit |
| `/candidates/{submission_id}/reveal` | `POST` | Redirect | Chủ job | Xác nhận mở liên hệ: ghi lý do vào `contact_reveal_audits` và hiển thị contact |

> [!WARNING]
> Mọi route quản lý của recruiter đều kiểm tra quyền sở hữu thông qua cookie `recruiter_id`. Nhà tuyển dụng này không được phép xem job hay CV của nhà tuyển dụng khác. Tuyệt đối không hiển thị đường dẫn xem CV gốc chưa che trong recruiter view.

---

## 3. Tạo, cấu hình và công bố Job (Recruiter Workflow)

### Hai chế độ nhập JD tại `/jobs`
Nhà tuyển dụng có thể linh hoạt chọn một trong hai phương thức:

1. **Nhập từng trường (Structured Form)**:
   - Điền trực tiếp: Job title, Role chuyên môn, Mô tả tóm tắt, Kỹ năng (skills), Công cụ (tools), Số năm kinh nghiệm tối thiểu (`min_years_experience`), Trình độ học vấn (education), Chứng chỉ (certifications), Ngoại ngữ (languages).
   - Hàm `normalized_jd_preview()` tự động ánh xạ thành cấu trúc JD JSON chuẩn và chạy `validate_jd()` mà **không cần gọi LLM**.
2. **Dán JD đầy đủ (Full-text / File Upload)**:
   - Dán trực tiếp văn bản tuyển dụng hoặc tải lên file `.txt`, `.md`, hoặc `.json` (dung lượng tối đa 2 MB).
   - File TXT/Markdown sẽ gọi `normalize_jd_text()` sử dụng Gemini JD parser (yêu cầu biến môi trường `LLM_API_KEY`). File JSON được validate trực tiếp qua `normalize_jd_json()`.

### Trạng thái chuẩn hóa JD và kiểm soát phát hành
- Kết quả chuẩn hóa được lưu trong `jobs.jd_input` gồm: `source_type`, `file_name`, `raw_text`/`fields`, `normalized`, `validation_status`, `validation_error`.
- **Chỉ khi `validation_status = 'valid'` thì job mới được chuyển sang trạng thái `open`**.
- Nếu việc gọi LLM parser thất bại hoặc cấu hình sai, job tự động lưu ở trạng thái `draft` với `validation_status = 'blocked'`. Trang chi tiết job sẽ hiển thị thông báo lỗi cụ thể và cung cấp nút **Retry JD extraction** để thử lại khi đã cấu hình key.

### Cấu hình nhận CV và vòng đời Job
Tại form tạo và form chỉnh sửa (`/jobs/{job_id}/edit`), recruiter có thể cấu hình:
- **Trạng thái Job**: `draft` (bản nháp), `open` (đang tuyển), `closed` (đã đóng). Thao tác cập nhật trạng thái có thể thực hiện tức thì ngay tại thanh điều khiển đầu trang `job.html`.
- **Số CV tối đa nhận (`max_submissions`)**: Giới hạn tổng số lượng CV nộp vào.
- **Thời gian nhận CV (`open_at`, `close_at`)**: Đặt thời điểm mở và hạn chót nhận CV (nhập theo giờ địa phương Việt Nam UTC+07:00).
- **Ngưỡng điểm đạt chuẩn (`qualified_threshold`)**: Điểm so khớp CV–JD từ 0 đến 100 (ví dụ: đặt 75 điểm).
- **Tự động đóng khi đủ chỉ tiêu (`close_when_qualified` & `qualified_target`)**: Hệ thống tự động ngừng nhận CV khi số lượng CV đạt điểm chuẩn chạm mốc mong muốn (ví dụ: đủ 10 CV từ 75 điểm trở lên).
- **Trọng số chấm điểm (`scoring_weights`)**: Cơ chế phân bổ tỷ trọng điểm giữa các nhóm tiêu chí (Kỹ năng, Công cụ, Kinh nghiệm, Dự án, Bằng cấp/Chứng chỉ, Ngoại ngữ).

---

## 4. Quy tắc nhận CV và kiểm soát thời gian

Hàm `job_is_open(job)` chịu trách nhiệm kiểm tra nghiêm ngặt điều kiện một job có được phép hiển thị trên trang công khai `/jobs/open` và tiếp nhận upload hay không:
- `status == 'open'` và `visibility == 'public'`.
- Đã đến thời điểm mở (`now >= open_at`).
- Chưa quá hạn chót nộp hồ sơ (`now < close_at`).
- Tổng số CV hiện tại chưa vượt quá `max_submissions`.
- Chưa đạt đủ số CV đạt chuẩn (nếu kích hoạt tính năng tự đóng).

> [!NOTE]
> Mọi giới hạn trên đều được kiểm tra 2 lần: ở tầng giao diện (ẩn nút hoặc hiện trang đóng) và ở tầng máy chủ tại route `POST /submit/{job_id}` để ngăn chặn nộp vượt hạn mức.

---

## 5. Luồng trải nghiệm người dùng chi tiết

### 5.1. Luồng Ứng viên (Candidate Flow)
```
Trang chủ (/) → Danh sách việc (/jobs/open) → Chi tiết & Nộp CV (/apply/{job_id}) → Xác nhận (/submitted/{job_id})
```
1. **Tìm kiếm việc**: Ứng viên truy cập `/jobs/open` xem các vị trí đang mở kèm ngày đăng tuyển.
2. **Xem yêu cầu JD đầy đủ**:
   - Trang `/apply/{job_id}` hiển thị đầy đủ thông tin: Vị trí chuyên môn, Hạn nộp, Quota, cùng toàn bộ tiêu chí:
     - **Bắt buộc (Must-have)**: Số năm kinh nghiệm tối thiểu, Kỹ năng, Công cụ, Bằng cấp học vấn, Chứng chỉ, Ngoại ngữ.
     - **Ưu tiên (Nice-to-have)**: Kỹ năng bổ sung, công cụ mở rộng, chứng chỉ liên quan.
3. **Nộp hồ sơ bảo mật**:
   - Chỉ chấp nhận file định dạng `.pdf` hoặc `.docx`, tối đa 20 MB/file.
   - Bắt buộc tích chọn cam kết (consent) cho phép xử lý dữ liệu phục vụ tuyển dụng.
   - Khi submit thành công, file được lưu trữ với tên mã hóa UUID tại `data/private/uploads/{job_id}/<uuid>.<ext>`, bản ghi lưu vào DB với trạng thái `received`.
4. **Trang xác nhận an tâm**:
   - `/submitted/{job_id}` thông báo rõ ràng hồ sơ đã được tiếp nhận an toàn, cam kết tự động ẩn danh thông tin PII trước khi chuyển tới nhà tuyển dụng, kèm liên kết quay lại danh sách việc làm.

### 5.2. Luồng Nhà tuyển dụng (Recruiter Review Flow)
```
Đăng nhập (/recruiter/login) → Quản lý Job (/jobs/{job_id}) → Đánh giá ứng viên (/candidates/{submission_id}) → Mở liên hệ
```
1. **Theo dõi danh sách ứng viên tại `/jobs/{job_id}`**:
   - Danh sách ứng viên được sắp xếp theo thứ tự điểm số giảm dần (với các CV đã được chấm điểm).
   - **Tên ứng viên được bảo vệ tuyệt đối**: Hiển thị dưới dạng `Ứng viên #<id_ngắn>` (ví dụ: `Ứng viên #4f2a1b9c`), kèm nhãn trạng thái pipeline hiện tại.
2. **Chi tiết hồ sơ ứng viên tại `/candidates/{submission_id}`**:
   - **Tiến trình xử lý (Processing Pipeline)**: Hiển thị trực quan 5 bước xử lý: `CV received` → `Anonymized` → `Extracted` → `Scored` → `Reviewed`. Bổ sung hiển thị cảnh báo đỏ `Failed` nếu CV gặp sự cố ở bất kỳ bước nào (ví dụ: file scan mờ không OCR được, lỗi định dạng).
   - **Điểm so khớp JD (`JD-derived score`)**: Bảng phân rã điểm theo từng tiêu chí, thanh tiến độ (progress bar), danh sách bằng chứng khớp (`Matched evidence`) và tiêu chí còn thiếu (`Missing`).
   - **Dữ liệu trích xuất (`Extraction evidence`)**: Hiển thị thông tin năng lực, kỹ năng, kinh nghiệm đã che danh tính dưới dạng cấu trúc JSON có format rõ ràng.
   - **Đánh giá độ tin cậy (`Trust / Confidence Review`)**: Cho phép recruiter ghi nhận ý kiến đánh giá hoặc override độ tin cậy của từng trường dữ liệu. Giao diện tích hợp sẵn danh mục trường chuẩn hóa (`datalist`) giúp chọn nhanh thay vì phải tự gõ thủ công JSON path.
   - **Mở thông tin liên hệ (`Contact Reveal`)**:
     - Mặc định ẩn hoàn toàn thông tin liên hệ (Email, SĐT, Tên thật, Tên file CV gốc).
     - Khi muốn liên hệ phỏng vấn, recruiter phải điền **Lý do mở liên hệ** và xác nhận qua hộp thoại cảnh báo.
     - Sau khi mở, nhãn `REVEALED` xuất hiện, tên file CV gốc cùng các thông tin liên lạc được hiển thị, đồng thời ghi lại vết kiểm toán vào bảng `contact_reveal_audits`.

---

## 6. Lưu trữ, cấu hình và giới hạn an toàn

### Cấu trúc cơ sở dữ liệu (SQLite)
Database mặc định lưu tại `data/private/ui.sqlite3`:
- `recruiters`: Quản lý tài khoản recruiter local (`id`, `username`, `password_hash`).
- `jobs`: Quản lý tin tuyển dụng (`id`, `recruiter_id`, `title`, `description`, `jd_input`, `status`, `open_at`, `close_at`, `max_submissions`, `close_when_qualified`, `qualified_threshold`, `qualified_target`, `scoring_weights`, `visibility`).
- `submissions`: Hồ sơ ứng viên nộp (`id`, `job_id`, `filename`, `path`, `status`, `score`, `extracted_json`, `score_json`, `contact_json`, `created_at`, `updated_at`).
- `field_reviews`: Nhật ký recruiter review/override độ tin cậy của trường dữ liệu (`id`, `submission_id`, `field`, `value`, `confidence`, `source`, `review_status`, `reviewed_at`).
- `contact_reveal_audits`: Nhật ký kiểm toán thao tác mở thông tin liên hệ (`id`, `submission_id`, `recruiter_id`, `reason`, `revealed_at`).

### Biến môi trường cấu hình

| Biến môi trường | Mặc định | Mục đích |
| --- | --- | --- |
| `DATABASE_PATH` | `data/private/ui.sqlite3` | Đường dẫn file cơ sở dữ liệu SQLite |
| `CV_ANONYMIZER_RUNTIME_DIR` | `data/private` | Thư mục gốc chứa runtime local và thư mục uploads |
| `RECRUITER_USERNAME` | `demo` | Tài khoản nhà tuyển dụng khởi tạo mặc định cho môi trường dev |
| `RECRUITER_PASSWORD` | `demo-local-only` | Mật khẩu tài khoản nhà tuyển dụng khởi tạo mặc định |
| `LLM_API_KEY` | *(Không có)* | API Key (Gemini) dùng cho JD text parser khi dán nguyên văn bản tuyển dụng |

### Giới hạn an toàn của Local MVP
- **Phiên đăng nhập**: Quản lý phiên bằng session token ngẫu nhiên qua cookie `HttpOnly`, `SameSite`, kiểm soát thời hạn 8 giờ và giới hạn tối đa 5 phiên làm việc đồng thời; mật khẩu recruiter được băm bằng bcrypt.
- **Bảo mật dữ liệu**: Thư mục `data/private/` được gitignore hoàn toàn. Không commit file database, CV thật hoặc API key lên Git repository.

---

## 7. Hướng dẫn chạy và kiểm thử

### Khởi chạy máy chủ phát triển
Từ thư mục gốc của repository trên Windows PowerShell:

```powershell
.\src\anonymize\.venv\Scripts\python.exe -m uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

Truy cập:
- Trang chủ: `http://127.0.0.1:8001/`
- Cổng ứng viên: `http://127.0.0.1:8001/jobs/open`
- Cổng nhà tuyển dụng: `http://127.0.0.1:8001/recruiter/login` (Tài khoản mặc định: `demo` / `demo-local-only`)

### Chạy kiểm thử tự động (Pytest)
Chạy bộ test hồi quy của module UI với dữ liệu tổng hợp:

```powershell
.\src\anonymize\.venv\Scripts\python.exe -m pytest src/ui/tests -q
```

---

## 8. Các điểm bất hợp lý đã được nhận diện & khắc phục

Dưới đây là bảng tổng hợp các điểm bất cập trong thiết kế giao diện ban đầu và phương án đã được hoàn thiện:

| Khu vực | Điểm chưa hợp lý ban đầu | Rủi ro / Bất cập | Giải pháp đã khắc phục |
| --- | --- | --- | --- |
| **Bảo mật PII** | Hiển thị tên file gốc (`candidate.filename`) trong danh sách và tiêu đề review của recruiter | Tên file thường đặt theo tên thật của ứng viên (ví dụ `CV_Nguyen_Van_A.pdf`), làm lộ danh tính ngay từ đầu, phá vỡ nguyên tắc ẩn danh | Ẩn tên file gốc; thay bằng mã định danh an toàn `Ứng viên #<id_ngắn>`. Tên file gốc chỉ được hiển thị sau khi đã bấm Reveal Contact có audit |
| **Trang nộp CV (`apply.html`)** | Phần "JD requirements" chỉ hiển thị Kỹ năng và Công cụ, bỏ qua Kinh nghiệm, Học vấn, Chứng chỉ, Ngoại ngữ | Ứng viên không nắm được đầy đủ yêu cầu tối thiểu (ví dụ: cần 2 năm kinh nghiệm, bằng CNTT, chứng chỉ ngoại ngữ) dẫn đến nộp hồ sơ không phù hợp | Bổ sung đầy đủ các tiêu chí: Số năm kinh nghiệm tối thiểu, Học vấn, Chứng chỉ, Ngoại ngữ ở cả hai nhóm Must-have và Nice-to-have |
| **Trang xác nhận (`submitted.html`)** | Chỉ có 1 thông báo ngắn ngủn, thiếu điều hướng và thiếu thông điệp bảo mật | Ứng viên hoang mang không biết CV của mình được xử lý như thế nào và không có đường dẫn xem tiếp các việc khác | Bổ sung thông điệp cam kết che PII offline bảo vệ quyền riêng tư, nút quay lại danh sách việc làm (`/jobs/open`) |
| **Quản lý Job (`job.html`)** | Nút cập nhật trạng thái (`draft`/`open`/`closed`) bị đặt ẩn bên trong panel phụ Pipeline | Thao tác chuyển đổi trạng thái job bị sai lệch ngữ cảnh (Pipeline là theo dõi CV, không phải quản lý vòng đời job), khó tìm | Chuyển bộ điều khiển trạng thái lên vị trí trang trọng ở Header/Action bar cạnh nút chỉnh sửa job |
| **Đánh giá độ tin cậy (`candidate.html`)** | Form Trust review bắt recruiter tự nhập text chuỗi JSON Path (ví dụ `skills.technical_skills[0]`) | Giao diện mang tính kỹ thuật lập trình cao, nhà tuyển dụng không thể nhớ hoặc gõ đúng cú pháp JSON path, dễ nhập sai | Bổ sung `datalist` với các trường chuẩn hóa gợi ý sẵn (Skills, Tools, Experience, Education...) giúp chọn nhanh |
| **Tiến trình Pipeline (`candidate.html`)** | Pipeline chỉ có trạng thái thành công, thiếu hiển thị trạng thái lỗi | Khi CV gặp sự cố ở bước che PII, OCR hoặc trích xuất (status `failed`), giao diện không phản ánh được | Bổ sung bước hiển thị `Failed (Gặp lỗi xử lý)` với màu cảnh báo rõ ràng khi trạng thái là `failed` |
| **Mở thông tin liên hệ (`candidate.html`)** | Bấm Reveal contact submit ngay chỉ với 1 ô text reason | Dễ bấm nhầm làm lộ dữ liệu cá nhân của ứng viên khi chưa cân nhắc kỹ | Thêm hộp thoại xác nhận cảnh báo (`confirm dialog`) trước khi gửi form mở contact |

### Phạm vi MVP đã hoàn thành và các hạng mục ngoài phạm vi

Worker nền đã được tích hợp: sau khi nhận CV hợp lệ, hệ thống lần lượt che PII, trích xuất JSON và chấm điểm deterministic. Lỗi dừng tại đúng bước và recruiter có thể thử lại tối đa ba lần theo quy tắc nghiệp vụ.

Các hạng mục dưới đây không thuộc SRS MVP hiện tại, vì vậy không được xem là lỗi hoặc yêu cầu còn thiếu:

1. Giao diện chỉnh trọng số bằng slider; MVP dùng trọng số deterministic trong JD đã chuẩn hóa.
2. Bộ lọc và sắp xếp ứng viên nâng cao ngoài ranking theo điểm hiện có.
3. Cơ chế bảo mật bổ sung cho triển khai public nhiều người dùng, như CSRF protection và hệ thống identity provider. Bản hiện tại là local MVP; khi deploy mạng công khai phải cấu hình HTTPS và `CONTACT_ENCRYPTION_KEY` theo hướng dẫn ở phần cấu hình.
