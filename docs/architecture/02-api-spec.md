# Đặc tả API

Đây là hợp đồng logic của API. Chi tiết OpenAPI có thể được sinh từ FastAPI đang chạy, nhưng hành vi phải tuân theo các quy tắc dưới đây.

## Tài nguyên công khai cho ứng viên

| Method | Tài nguyên | Mục đích |
|---|---|---|
| GET | `/jobs/open` | Liệt kê job đang mở, được hiển thị và còn quota. |
| GET | `/jobs/{job_id}/apply` | Hiển thị một job và phần tóm tắt JD đã chuẩn hóa. |
| POST | `/jobs/{job_id}/applications` | Kiểm tra consent và file PDF/DOCX rồi tạo application. |
| GET | `/applications/{application_id}/status` | Trả trạng thái xử lý của chính ứng viên qua token riêng. |
| GET | `/applications/{application_id}/result` | Trả điểm, evidence và thông tin thiếu của chính ứng viên sau `DONE`. |

## Tài nguyên cho recruiter

| Method | Tài nguyên | Mục đích |
|---|---|---|
| POST | `/recruiter/jobs` | Tạo job bản nháp từ form, text hoặc JSON. |
| PUT | `/recruiter/jobs/{job_id}` | Sửa job hoặc tạo version JD mới bằng optimistic locking. |
| POST | `/recruiter/jobs/{job_id}/publish` | Xác nhận JD hợp lệ và mở job. |
| POST | `/recruiter/jobs/{job_id}/close` | Đóng job hoặc version hiện tại. |
| GET | `/recruiter/jobs/{job_id}/applications` | Liệt kê application đã ẩn danh và ranking trong một version JD. |
| GET | `/recruiter/applications/{application_id}` | Hiển thị evidence trích xuất và breakdown điểm. |
| POST | `/recruiter/applications/{application_id}/trust` | Lưu confidence do recruiter chỉnh ở cấp field/entity. |
| POST | `/recruiter/applications/{application_id}/reveal-contact` | Hiện ba trường contact và tạo audit event. |

## Quy tắc hợp đồng

- Giới hạn upload là 10 MB; loại file được xác định từ nội dung thật.
- JD cập nhật bằng version cũ trả `409 Conflict`.
- JSON JD lỗi hoặc weights không bằng `1.00` trả lỗi validation.
- Lỗi extraction hoặc scoring không bao giờ trả về điểm 0 giả.
- Contact không xuất hiện trong CV JSON, response scoring hoặc ranking trước khi reveal.
- Response lỗi có mã lỗi ổn định, thông báo dễ hiểu và request identifier.

Endpoint gửi email, backup và SLA xử lý chưa thuộc hợp đồng MVP.
