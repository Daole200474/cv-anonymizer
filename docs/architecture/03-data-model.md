# Mô hình dữ liệu

Mô hình dữ liệu dưới đây phản ánh các bảng đang được UI sử dụng. CV, dữ liệu liên hệ và artifact chỉ được lưu trong vùng runtime local hoặc storage đã cấu hình; không được đưa vào Git.

## Entity chính

| Entity | Trường chính | Quan hệ |
|---|---|---|
| `recruiters` | `id`, `username`, `password_hash` | Tài khoản recruiter local. |
| `sessions` | `id`, `recruiter_id`, `created_at`, `last_seen_at`, `expires_at`, `ip` | Cookie `session_id` trỏ đến phiên đăng nhập. |
| `jobs` | `id`, `recruiter_id`, `jd_input`, `status`, `open_at`, `close_at`, `max_submissions`, `version`, `jd_version`, `jd_confirmed` | Sở hữu version JD và submission. |
| `jd_versions` | `id`, `job_id`, `version`, `normalized_json`, `source_json`, `created_at`, `created_by` | Snapshot JD dùng để tái hiện score tại thời điểm nộp. |
| `submissions` | `id`, `job_id`, `jd_version_id`, `path`, `anonymized_path`, `extracted_path`, `extracted_json`, `score_json`, `status` | Một CV nộp cho một job; giữ artifact và kết quả pipeline. |
| `field_reviews` | `id`, `submission_id`, `field`, `value`, `model_confidence`, `recruiter_confidence`, `effective_confidence`, `review_status` | Review độ tin cậy theo field. |
| `contact_reveal_audits` | `id`, `submission_id`, `recruiter_id`, `reason`, `revealed_at`, `session_id`, `ip` | Audit riêng cho thao tác mở contact. |
| `audit_events` | `id`, `actor`, `session_id`, `ip`, `action`, `object_type`, `object_id`, `result`, `created_at` | Audit cho các thao tác nghiệp vụ. |

## Chủ sở hữu trạng thái

`jobs.status` dùng các giá trị chữ thường `draft`, `open`, `closed` và `archived`. `submissions.status` đi qua `RECEIVED`, `ANONYMIZING`, `ANONYMIZED`, `EXTRACTING`, `EXTRACTED`, `SCORING`, `DONE`; lỗi dừng ở `ANONYMIZATION_FAILED`, `EXTRACT_FAILED`, `SCORING_FAILED` hoặc `REVIEW_REQUIRED`.

## Version và đồng thời

- `job.version` dùng cho optimistic locking khi sửa.
- `jd_version_id` của application không thay đổi.
- Sửa JD đã publish tạo version mới; kết quả cũ vẫn có thể tái hiện.
- Cập nhật bằng version cũ trả `409 Conflict` và không ghi đè thay đổi mới.

## Phân loại dữ liệu

- **Hạn chế cao:** CV gốc, contact ciphertext, mapping và credential.
- **Nội bộ:** CV đã che, JSON trích xuất, kết quả scoring và audit record.
- **Công khai:** các trường JD được đánh dấu hiển thị cho ứng viên.
