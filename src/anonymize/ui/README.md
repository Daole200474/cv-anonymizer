# `src/anonymize/ui`

## 1. What does this directory do? / Thư mục này làm gì?

This directory contains two separate interfaces: the internal anonymizer UI on the company server and the read-only viewer on AWS. They share a parent folder but are deployed as separate applications.

Thư mục này chứa hai giao diện riêng: UI che CV nội bộ trên server công ty và viewer chỉ xem trên AWS. Hai phần dùng chung thư mục cha nhưng được deploy thành hai ứng dụng riêng.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [`anonymizer/`](anonymizer/) — internal upload, anonymization, preview, storage-management and download UI / UI nội bộ để upload, che, xem trước, quản lý job và tải kết quả.
- [`viewer/`](viewer/) — read-only authenticated viewer for already anonymized PDFs on AWS / viewer có đăng nhập, chỉ xem các PDF đã che trên AWS.

The company server serves only `anonymizer/`. AWS serves only `viewer/`; it must never receive raw CVs or mapping files.

Server công ty chỉ phục vụ `anonymizer/`. AWS chỉ chạy `viewer/`; không được đưa CV gốc hoặc mapping lên AWS.

## 3. How do I use it? / Sử dụng như thế nào?

### Internal anonymizer / UI che nội bộ

Run the anonymizer API from `src/anonymize/` and open:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
.\.venv\Scripts\Activate.ps1
uvicorn cv_privacy_processor.api:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` for upload or `http://127.0.0.1:8000/storage.html` for internal job management. This API may open and delete raw CVs, so keep it on the company internal network.

Mở `http://127.0.0.1:8000/` để upload hoặc `http://127.0.0.1:8000/storage.html` để quản lý job nội bộ. API này có thể mở và xóa CV gốc nên chỉ chạy trong mạng nội bộ công ty.

### AWS viewer / Viewer trên AWS

Follow [`viewer/README.md`](viewer/README.md). The viewer reads only the external anonymized-data directory and has no upload, anonymize, scoring or raw-CV route. Its authenticated operator can permanently delete an individual transferred anonymized CV package or a complete transferred job package; AWS never receives a raw CV or mapping file.

Đọc [`viewer/README.md`](viewer/README.md). Viewer chỉ đọc thư mục dữ liệu anonymized bên ngoài repo, không có route upload, anonymize, scoring hoặc xem CV gốc. Người vận hành đã đăng nhập có thể xóa một CV đã che hoặc toàn bộ Job đã chuyển sang AWS; AWS không bao giờ nhận CV gốc hoặc mapping file.

Do not open the HTML files with `file://`; run the corresponding FastAPI application first.

Không mở HTML bằng `file://`; hãy chạy đúng ứng dụng FastAPI trước.

## 4. Push anonymized PDFs to AWS / Đẩy PDF đã che lên AWS

The internal storage page has an **Đẩy lên AWS** button for jobs in `DONE` status. The browser only calls `POST /storage/push` with the `job_id`; it never receives an AWS key, token or SSH path. The company server performs SCP/SSH, verifies SHA-256, skips an already matching remote file, and writes `push_log.jsonl` under the API runtime directory. AWS receives a job package containing anonymized PDFs plus optional JD and optional score attachments. Raw CVs and mapping files are never sent.

Trang quản lý nội bộ có nút **Đẩy lên AWS** cho job ở trạng thái `DONE`. Trình duyệt chỉ gọi `POST /storage/push` với `job_id`, không nhận key AWS, token hoặc đường dẫn SSH. Server công ty tự chạy SCP/SSH, kiểm tra SHA-256, bỏ qua file đã có cùng hash và ghi `push_log.jsonl` trong runtime API. AWS nhận package theo từng job: PDF CV đã che cùng JD/score đính kèm nếu người vận hành đã chọn. CV gốc và mapping không bao giờ được gửi.

Configure these variables only on the company server. Do not commit them:

```text
PUSH_AWS_HOST=<Elastic-IP-EC2>
PUSH_AWS_USER=ec2-user
PUSH_AWS_DIR=/home/ec2-user/data/anonymized
PUSH_KEY_PATH=/home/devops/.ssh/company-push-key
PUSH_ACTOR=devops
```

The AWS host must already trust the public key for `PUSH_KEY_PATH`. Host-key checking is strict; the code does not accept an unknown host key automatically. The push operation does not delete files from the company server.

Public key setup and AWS security-group rules must be performed manually by the operator. Unit tests mock SCP/SSH and never contact AWS.
