# UI tuyển dụng CV–JD (local MVP)

## 1. Mục đích và phạm vi

Module [`src/ui/`](../../src/ui/) là giao diện FastAPI + Jinja2 chạy local cho hai vai trò: recruiter tạo job/JD và candidate chọn job để nộp CV. Đây là giao diện tuyển dụng, khác với giao diện **che CV nội bộ** ở `src/anonymize/ui/anonymizer/` và **viewer CV đã che trên AWS** ở `src/anonymize/ui/viewer/`.

Luồng mong muốn: recruiter tạo job → chuẩn hóa JD → công bố job → candidate nộp CV → che CV → trích xuất JSON → chấm với JD → recruiter xem ranking/evidence → reveal contact có audit. **Hiện tại UI chỉ thực hiện đến nhận CV (`received`)**. Các màn hình pipeline, extraction, score và ranking đã có chỗ hiển thị để nối worker sau; không được mô tả là đã xử lý CV tự động.

## 2. Vị trí code và trách nhiệm

| File/thư mục | Trách nhiệm |
| --- | --- |
| [`src/ui/app.py`](../../src/ui/app.py) | FastAPI routes, SQLite schema/migration, kiểm tra job mở, chuẩn hóa JD, nhận upload, audit |
| [`src/ui/templates/`](../../src/ui/templates/) | Trang Jinja2; mọi dữ liệu động đi qua auto-escape của template |
| [`src/ui/static/styles.css`](../../src/ui/static/styles.css) | Style chung: navbar, card, form, grid, responsive |
| [`src/ui/static/job-form.css`](../../src/ui/static/job-form.css) | Hai chế độ nhập JD và các ô cấu hình job |
| [`src/ui/static/open-jobs.css`](../../src/ui/static/open-jobs.css) | Hàng trạng thái/ngày đăng trên thẻ job ở cả hai danh sách |
| [`src/ui/tests/test_ui.py`](../../src/ui/tests/test_ui.py) | Test route và hành vi bằng dữ liệu tổng hợp |
| [`src/scoring/jd.py`](../../src/scoring/jd.py) | JD parser/validator dùng lại từ module scoring; không viết parser riêng trong UI |

Trang, template và đường dẫn:

| URL | Template | Người dùng | Chức năng |
| --- | --- | --- | --- |
| `GET /` | `home.html` | Mọi người | Chọn luồng candidate/recruiter |
| `GET /jobs/open` | `open_jobs.html` | Candidate | Chỉ liệt kê job public đang nhận CV |
| `GET /apply/{job_id}` | `apply.html` hoặc `closed_job.html` | Candidate | Xem job/JD và form nộp CV, hoặc thông báo đã đóng |
| `POST /submit/{job_id}` | `submitted.html` khi thành công | Candidate | Nhận PDF/DOCX, tạo submission `received` |
| `GET /recruiter/login`, `POST /login` | `login.html` | Recruiter | Đăng nhập local |
| `GET /jobs`, `POST /jobs` | `jobs.html` | Recruiter | Danh sách job và form tạo job |
| `GET /jobs/{job_id}` | `job.html` | Chủ job | JD JSON, cấu hình, submissions, trạng thái |
| `GET/POST /jobs/{job_id}/edit` | `edit_job.html` | Chủ job | Sửa thông tin, JD và điều kiện nhận CV |
| `POST /jobs/{job_id}/status` | Redirect | Chủ job | Chuyển draft/open/closed |
| `POST /jobs/{job_id}/retry-jd` | Redirect | Chủ job | Thử chuẩn hóa lại JD text/JSON bị lỗi |
| `GET /candidates/{submission_id}` | `candidate.html` | Chủ job | Trạng thái, evidence, breakdown, rank, review, reveal |
| `POST /candidates/{submission_id}/trust` | Redirect | Chủ job | Lưu review confidence ở cấp field |
| `POST /candidates/{submission_id}/reveal` | Redirect | Chủ job | Ghi lý do và audit rồi hiện contact nếu đã có dữ liệu |

Các trang recruiter kiểm tra `recruiter_id` từ cookie và chỉ truy xuất job/submission thuộc recruiter đó. `GET /jobs/open` và `GET /apply/{job_id}` là public. Không thêm link xem CV gốc vào recruiter view.

## 3. Tạo, chỉnh sửa và công bố job

Tại `/jobs`, recruiter chọn **một** cách nhập JD:

1. **Nhập từng trường**: title, role, mô tả, skills, tools, năm kinh nghiệm, học vấn, chứng chỉ, ngôn ngữ. Skills/tools và các list nhập bằng dấu phẩy. `normalized_jd_preview()` map thẳng sang JD JSON rồi gọi `validate_jd()`; không gọi LLM. Những mục chưa có trong form (ví dụ projects/nice-to-have) hiện là list rỗng, không được tự bịa.
2. **Dán JD đầy đủ**: dán nội dung hoặc chọn **một** file UTF-8 `.txt`, `.md`, `.json` (file tối đa 2 MB). TXT/Markdown gọi `normalize_jd_text()` và Gemini JD parser, cần `LLM_API_KEY` trong môi trường của tiến trình UI; `LLM_MODEL`, `LLM_GEMINI_BASE_URL` là tùy chọn. JSON gọi `normalize_jd_json()` và validate trực tiếp. Dán nội dung và tải file cùng lúc bị từ chối.

`jobs.jd_input` là JSON text gồm `source_type`, `file_name`, `raw_text`/`fields`, `normalized`, `validation_status`, `validation_error`. Chỉ `validation_status=valid` mới cho chuyển sang `open`. Thiếu key hoặc parser/validation lỗi sẽ lưu job dưới dạng `draft` với lỗi để recruiter xem và bấm **Retry JD extraction**. JD chuẩn hóa có `must_have`, `nice_to_have`, `weights` và các metadata theo [`src/scoring/jd.py`](../../src/scoring/jd.py). UI hiện dùng trọng số mặc định; form chưa cho sửa trọng số.

Trong trang chi tiết job có nút **Chỉnh sửa job và cấu hình**. Trang edit cho sửa title, mô tả, JD và giới hạn nhận CV. Thay đổi nội dung JD text sẽ chạy lại parser. Đổi trạng thái ở trang chi tiết job; sửa form không thay thế thao tác đổi trạng thái. Một JD không hợp lệ sẽ đưa job về `draft`.

`Job title` là tên tin đăng mà candidate thấy; `role` là vị trí chuyên môn trong JD JSON để so khớp về sau. Chúng có thể khác nhau, ví dụ title “QA Engineer”, role “Manual Tester”.

## 4. Quy tắc nhận CV và thời gian đăng

`job_is_open()` quyết định job có xuất hiện trên `/jobs/open` và có nhận upload hay không. Điều kiện: `status=open`, `visibility=public` để xuất hiện trong listing, đã đến `open_at`, chưa qua `close_at`, chưa đủ `max_submissions`, và chưa đủ số CV đạt khi bật tự đóng. `POST /submit` kiểm tra lại điều kiện trên server, không chỉ ẩn nút trong giao diện.

- **Số CV tối đa nhận**: quota tất cả submission của job.
- **Điểm tối thiểu để tính là CV đạt** (`qualified_threshold`): điểm CV–JD từ 0 đến 100; ví dụ 75 nghĩa là CV được chấm từ 75 trở lên mới tính là đạt.
- **Số CV đạt để tự đóng** (`qualified_target`): ví dụ 10; chỉ có tác dụng nếu bật `close_when_qualified` và có score thật. Đây không phải số CV tối đa.
- Ngày giờ nhập trong form theo giờ Việt Nam (`UTC+07:00`); DB lưu ISO datetime có timezone.
- Nếu mở job mà không chọn ngày bắt đầu, `open_at` được gán thời điểm mở. Sau khi đóng và mở lại, `open_at`/`last_opened_at` được cập nhật theo lần mở mới. Nếu tạo job với ngày mở tương lai, nó chỉ xuất hiện khi đến thời điểm đó.
- Cả danh sách recruiter và candidate hiển thị ngày đăng ở góc phải phía trên thẻ, dạng `dd/mm/yyyy`. Job cũ tạo trước khi có trường thời gian có thể hiện “Chưa ghi nhận”; không suy đoán ngày lịch sử. Recruiter có thể đặt ngày trong trang edit.

## 5. Candidate submission và recruiter review

Candidate vào `/jobs/open` → `/apply/{job_id}`. Trang apply hiển thị tên, mô tả, một phần must-have/nice-to-have của JD và form upload. Phải tick consent. Backend chỉ nhận đuôi `.pdf` hoặc `.docx`, tối đa 20 MB/file, lưu dưới runtime `uploads/{job_id}/` bằng UUID. Mỗi file tạo một hàng `submissions` với `status=received`. Hiện chưa có worker tự đổi sang `anonymized`, `extracted`, `scored`, `reviewed` hoặc `failed`.

Trang recruiter `/jobs/{job_id}` liệt kê submissions của đúng job, theo score giảm dần khi có score. `/candidates/{submission_id}` có các vùng pipeline, extraction evidence, JD-derived score/breakdown, rank và contact. Khi chưa có kết quả, hiển thị trạng thái trống, **không tạo điểm giả**. Rank được tính trong cùng job từ các submission có score; radar/profile tự động chưa được nối ở UI này. Các JSON/cột score chỉ là nơi worker tương lai sẽ ghi dữ liệu.

Form trust lưu `field_reviews` gồm đường dẫn field, value, confidence `0..1`, review status, source `recruiter`, thời gian. **Hiện nó chỉ lưu bản review/audit; chưa chạy lại scoring và chưa làm thay đổi breakdown hoặc total score.** Contact mặc định ẩn ở candidate detail. Reveal yêu cầu reason, ghi `contact_reveal_audits` gồm recruiter, submission và timestamp. UI chỉ hiện được contact nếu `contact_json` đã được một thành phần khác cung cấp; luồng upload hiện chưa trích contact. Contact không tham gia scoring.

## 6. Lưu trữ, cấu hình và giới hạn an toàn

SQLite mặc định ở `data/private/ui.sqlite3`, upload ở `data/private/uploads/`. Có thể đổi runtime bằng `CV_ANONYMIZER_RUNTIME_DIR`, DB bằng `DATABASE_PATH`. `db()` tạo bảng và bổ sung cột còn thiếu cho database local cũ. Các bảng chính: `recruiters`, `jobs`, `submissions`, `field_reviews`, `contact_reveal_audits`. Không commit runtime, CV, JD riêng tư, `.env`, API key hay database. Test chỉ dùng fixture tổng hợp trong thư mục tạm.

Đăng nhập local mặc định dùng `demo` / `demo-local-only` nếu chưa cấu hình `RECRUITER_USERNAME` và `RECRUITER_PASSWORD`; tài khoản được tạo vào DB khi đăng nhập lần đầu. Đây là **local MVP**, chưa phải cơ chế xác thực để đưa public Internet: cookie hiện chỉ chứa recruiter ID, chưa có session ký, phân quyền đầy đủ, CSRF protection hay cơ chế lưu contact tách biệt. Không triển khai trang này lên mạng công khai khi chưa xử lý các điểm đó. UI này cũng chưa nối trực tiếp với anonymizer API hay viewer AWS.

## 7. Chạy và kiểm thử

Từ root repository trên PowerShell, dùng Python đã cài FastAPI/Uvicorn:

```powershell
.\src\anonymize\.venv\Scripts\python.exe -m uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

Mở `http://127.0.0.1:8001/`; login recruiter tại `/recruiter/login`; candidate listing tại `/jobs/open`. Nếu chạy từ terminal đang kích hoạt môi trường extract, vẫn dùng đường dẫn Python tường minh bên trên. Hướng dẫn cài lần đầu và Docker nằm tại [`src/ui/README.md`](../../src/ui/README.md).

```powershell
.\src\anonymize\.venv\Scripts\python.exe -m pytest src/ui/tests -q
```

## 8. Hướng dẫn cho AI chỉnh sửa tiếp

1. Đọc [`docs/README.md`](../README.md), [`docs/decisions/`](../decisions/) và file này; xác nhận ADR nào `accepted` trước khi đổi policy/schema.
2. Khi sửa route/DB, cập nhật template và test liên quan. Khi đổi form, giữ tên field HTML khớp tham số `Form(...)` trong `app.py`; cập nhật cả create và edit.
3. Không dùng file trong `data/private/` làm fixture hoặc đưa vào log/commit. Dùng `tmp_path` và JD/CV tổng hợp.
4. Không mô tả `ui-preview` của form là LLM extraction. Không mô tả trang evidence/ranking là có kết quả thật khi worker chưa chạy.
5. Giữ public view không có contact/CV gốc; chỉ hiển thị evidence đã che trong recruiter view. Kiểm tra mọi POST thay đổi job/review thuộc đúng recruiter.
6. Phần cần làm tiếp: nối worker che → trích → chấm, cập nhật trạng thái và score có evidence, áp dụng confidence override rồi chấm lại, tách và bảo vệ contact, thay local login bằng authentication/session phù hợp trước khi public deployment. Mỗi thay đổi phải có test dùng dữ liệu tổng hợp và báo cáo rõ giới hạn còn lại.
