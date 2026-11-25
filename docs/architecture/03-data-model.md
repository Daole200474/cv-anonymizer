# Mô hình dữ liệu

Mô hình dữ liệu dưới đây phản ánh các bảng đang được giao diện web sử dụng. Hồ sơ ứng viên (CV), dữ liệu liên hệ và các tệp trung gian chỉ được lưu trong vùng chạy cục bộ hoặc kho lưu trữ riêng đã cấu hình; không được đưa vào Git. Các thuật ngữ chuyên ngành trong tài liệu này được giải thích tại [Từ điển dữ liệu](./04-data-dictionary.md).

## Thực thể chính

| Bảng dữ liệu | Trường chính | Vai trò và quan hệ |
|---|---|---|
| `recruiters` | `id`, `username`, `password_hash`, `email`, `full_name`, `created_at`, `updated_at`, `password_changed_at`, `failed_login_attempts`, `locked_until` | Tài khoản nhà tuyển dụng (đăng ký, đăng nhập, khóa tạm thời chống dò mật khẩu). |
| `password_reset_tokens` | `token_hash`, `recruiter_id`, `expires_at`, `used_at`, `created_at` | [Token](./04-data-dictionary.md) đặt lại mật khẩu dùng 1 lần (băm [SHA-256](./04-data-dictionary.md), hiệu lực 15 phút). |
| `sessions` | `id`, `recruiter_id`, `created_at`, `last_seen_at`, `expires_at`, `ip` | Cookie `session_id` trỏ đến [phiên đăng nhập (Session)](./04-data-dictionary.md). |
| `candidate_access_tokens` | `token_hash`, `submission_id`, `expires_at`, `created_at` | [Token](./04-data-dictionary.md) tra cứu trạng thái và kết quả riêng tư của ứng viên. |
| `jobs` | `id`, `recruiter_id`, `jd_input`, `status`, `open_at`, `close_at`, `max_submissions`, `version`, `jd_version`, `jd_confirmed` | Tin tuyển dụng; sở hữu các phiên bản JD và hồ sơ ứng viên. |
| `jd_versions` | `id`, `job_id`, `version`, `normalized_json`, `source_json`, `created_at`, `created_by` | [Bản chụp (Snapshot)](./04-data-dictionary.md) JD dùng để tái hiện điểm số tại thời điểm ứng viên nộp hồ sơ. |
| `submissions` | `id`, `job_id`, `jd_version_id`, `path`, `anonymized_path`, `extracted_path`, `extracted_json`, `score_json`, `status` | Một hồ sơ CV nộp cho một tin tuyển dụng; giữ đường dẫn tệp trung gian và kết quả xử lý. |
| `field_reviews` | `id`, `submission_id`, `field`, `value`, `model_confidence`, `recruiter_confidence`, `effective_confidence`, `review_status` | Đánh giá độ tin cậy theo từng trường dữ liệu trích xuất. |
| `contact_reveal_audits` | `id`, `submission_id`, `recruiter_id`, `reason`, `revealed_at`, `session_id`, `ip` | [Nhật ký kiểm toán (Audit Log)](./04-data-dictionary.md) riêng cho thao tác mở thông tin liên hệ. |
| `audit_events` | `id`, `actor`, `session_id`, `ip`, `action`, `object_type`, `object_id`, `result`, `created_at` | [Nhật ký kiểm toán (Audit Log)](./04-data-dictionary.md) cho toàn bộ các thao tác nghiệp vụ và bảo mật. |

## Chủ sở hữu trạng thái

Trạng thái tin tuyển dụng (`jobs.status`) dùng các giá trị chữ thường: `draft` (bản nháp), `open` (đang tuyển), `closed` (đã đóng) và `archived` (lưu trữ). Trạng thái xử lý hồ sơ (`submissions.status`) đi qua các bước: `RECEIVED`, `ANONYMIZING`, `ANONYMIZED`, `EXTRACTING`, `EXTRACTED`, `SCORING`, `DONE`; khi gặp lỗi sẽ dừng tại `ANONYMIZATION_FAILED`, `EXTRACT_FAILED`, `SCORING_FAILED` hoặc `REVIEW_REQUIRED`.

## Phiên bản và xử lý đồng thời

- Trường `jobs.version` dùng cho cơ chế [khóa lạc quan (Optimistic Locking)](./04-data-dictionary.md) khi chỉnh sửa tin tuyển dụng.
- Trường `jd_version_id` của mỗi hồ sơ ứng viên không thay đổi sau khi nộp.
- Sửa tin tuyển dụng đã có hồ sơ sẽ tạo phiên bản JD mới; kết quả chấm của hồ sơ cũ vẫn được tái hiện nguyên vẹn.
- Cập nhật bằng phiên bản cũ trả về mã lỗi `409 Conflict` và không ghi đè thay đổi mới.

## Phân loại dữ liệu

- **Hạn chế cao:** CV gốc, thông tin liên hệ đã mã hóa ([Fernet](./04-data-dictionary.md)), bảng ánh xạ ẩn danh và khóa bí mật.
- **Nội bộ:** CV đã ẩn danh, dữ liệu JSON trích xuất, kết quả chấm điểm và [nhật ký kiểm toán](./04-data-dictionary.md).
- **Công khai:** Các trường thông tin JD được phép hiển thị cho ứng viên.
