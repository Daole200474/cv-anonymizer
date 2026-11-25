# Đặc tả API

Đây là hợp đồng logic của [API](./04-data-dictionary.md). Chi tiết OpenAPI có thể được sinh từ FastAPI đang chạy, nhưng hành vi phải tuân theo các quy tắc dưới đây. Các thuật ngữ kỹ thuật được giải thích tại [Từ điển dữ liệu](./04-data-dictionary.md).

## Tài nguyên công khai cho ứng viên

| Method | Tài nguyên | Mục đích |
|---|---|---|
| GET | `/jobs/open` | Liệt kê job đang mở, được hiển thị và còn quota. |
| GET | `/jobs/{job_id}/apply` | Hiển thị một job và phần tóm tắt JD đã chuẩn hóa. |
| POST | `/jobs/{job_id}/applications` | Kiểm tra consent và file PDF/DOCX rồi tạo application. |
| GET | `/applications/{application_id}/status` | Trả trạng thái xử lý của chính ứng viên qua token riêng. |
| GET | `/applications/{application_id}/result` | Trả điểm tổng, điểm theo nhóm tiêu chí, từng yêu cầu JD, evidence và thông tin còn thiếu của chính ứng viên sau `DONE`. |

## Tài nguyên xác thực và tài khoản recruiter

| Method | Tài nguyên | Mục đích |
|---|---|---|
| GET / POST | `/recruiter/register` | Đăng ký tài khoản nhà tuyển dụng mới (hỗ trợ mã mời `REGISTRATION_INVITE_CODE` tùy chọn). |
| GET / POST | `/recruiter/login`, `/login` | Đăng nhập bằng username hoặc email; khóa tạm thời 15 phút sau 5 lần sai liên tiếp. |
| GET / POST | `/logout` | Đăng xuất phiên hiện tại và xóa cookie `session_id`. |
| GET / POST | `/recruiter/forgot-password` | Yêu cầu gửi liên kết đặt lại mật khẩu qua email SMTP (hiệu lực 15 phút). |
| GET / POST | `/recruiter/reset-password` | Đặt lại mật khẩu mới bằng token dùng 1 lần và thu hồi toàn bộ phiên cũ. |
| GET | `/account` | Xem thông tin tài khoản, đổi mật khẩu và 20 nhật ký hoạt động bảo mật gần nhất. |
| POST | `/account/profile`, `/account/password` | Cập nhật họ tên/email hoặc đổi mật khẩu (thu hồi phiên trên thiết bị khác). |

## Tài nguyên cho recruiter

| Method | Tài nguyên | Mục đích |
|---|---|---|
| POST | `/recruiter/jobs` | Tạo job (`draft` hoặc `open`) từ nội dung JD văn bản tự do. |
| PUT | `/recruiter/jobs/{job_id}` | Sửa job hoặc tạo version JD mới bằng optimistic locking. |
| POST | `/recruiter/jobs/{job_id}/publish` | Xác nhận JD hợp lệ và mở job. |
| POST | `/recruiter/jobs/{job_id}/close` | Đóng job hoặc version hiện tại. |
| GET | `/recruiter/jobs/{job_id}/applications` | Liệt kê application đã ẩn danh, ranking và trạng thái recruiter đánh dấu. |
| POST | `/candidates/{submission_id}/mark` | Lưu hoặc bỏ đánh dấu hồ sơ do recruiter sở hữu, kèm audit event khi trạng thái đổi. |
| GET | `/recruiter/applications/{application_id}` | Hiển thị evidence trích xuất và breakdown điểm. |
| POST | `/recruiter/applications/{application_id}/trust` | Lưu confidence do recruiter chỉnh ở cấp field/entity. |
| POST | `/recruiter/applications/{application_id}/reveal-contact` | Hiện ba trường contact và tạo audit event. |

`POST /recruiter/jobs` và `PUT /recruiter/jobs/{job_id}` hỗ trợ nhận sáu tỷ trọng dạng phần trăm: `weight_experience`, `weight_skills`, `weight_tools`, `weight_education`, `weight_certifications`, `weight_languages` (tổng bằng 100%). Khi tạo job mới mà không truyền tỷ trọng tùy chỉnh, hệ thống tự động chia đều 100% cho các tiêu chí có mặt trong JD; thanh tỷ trọng tương tác được dùng ở trang chi tiết/sửa job và trang ứng viên.

## Quy tắc hợp đồng

- Giới hạn upload là 10 MB; loại file được xác định từ nội dung thật.
- JD cập nhật bằng version cũ trả `409 Conflict`.
- JSON JD lỗi hoặc weights không bằng `1.00` trả lỗi validation.
- Lỗi extraction hoặc scoring không bao giờ trả về điểm 0 giả.
- CV upload chỉ được bắt đầu khi có consent tuyển dụng. Consent này bao gồm xử lý dữ liệu, trích xuất từ nội dung CV đã ẩn danh và liên hệ về vị trí đang ứng tuyển. Hệ thống che PII tại máy chủ trước, rồi chỉ gửi text CV đã ẩn danh cùng coordinate evidence sang Gemini. Thiếu consent, thiếu key, timeout/quota, hoặc JSON Gemini không qua validation phải fail-closed ở `EXTRACT_FAILED`; không tạo `score_json`.
- Contact không xuất hiện trong CV JSON, response scoring hoặc ranking trước khi reveal.
- Response `GET /applications/{application_id}/result` dùng `overall_fit_percent` làm điểm chính; `score` được giữ tạm thời để tương thích client cũ. Response cũng có `axis_scores`, `criteria`, `requirement_results`, `gaps` và `missing`. Không trả ranking, contact, hoặc đánh giá cấp bậc nội bộ.
- Response lỗi có mã lỗi ổn định, thông báo dễ hiểu và request identifier.

Backup/restore tự động và SLA xử lý chưa thuộc hợp đồng MVP.
