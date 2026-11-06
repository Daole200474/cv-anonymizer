# Mô hình dữ liệu

Mô hình tách riêng vòng đời job, xử lý application, evidence trích xuất và kết quả scoring.

## Entity chính

| Entity | Trường chính | Quan hệ |
|---|---|---|
| `recruiter` | `id`, `username`, `role` | Một tài khoản được cấu hình trong MVP. |
| `session` | `session_id`, `recruiter_id`, `created_at`, `last_seen_at`, `expires_at`, `revoked_at` | Tối đa năm session đang hoạt động. |
| `job` | `job_id`, `status`, `visibility`, `open_at`, `close_at`, `max_submissions`, `version`, `updated_by` | Sở hữu các version JD và application. |
| `jd_version` | `jd_version_id`, `job_id`, `version_label`, `normalized_json`, `weights_source`, `created_at` | Bất biến sau khi application sử dụng. |
| `application` | `application_id`, `job_id`, `jd_version_id`, `candidate_id`, `file_sha256`, `email_hash`, `processing_status`, `superseded_at` | Một lần nộp cho một version JD. |
| `cv_artifact` | `application_id`, `anonymized_uri`, `extracted_json_uri`, `raw_uri`, `raw_delete_at` | CV gốc tạm thời; downstream dùng artifact đã che. |
| `score_result` | `application_id`, `jd_version_id`, `total_score`, `breakdown_json`, `rank_snapshot` | Một kết quả cho mỗi cặp CV và version JD. |
| `trust_review` | `application_id`, `field`, `model_confidence`, `recruiter_confidence`, `effective_confidence`, `review_status`, `reviewed_at` | Override ở cấp field/entity. |
| `contact_secret` | `candidate_id`, `ciphertext`, `key_reference`, `email_hash` | Lưu tên, điện thoại và email đã mã hóa. |
| `audit_event` | `id`, `session_id`, `actor`, `action`, `object_type`, `object_id`, `reason`, `ip`, `created_at` | Gồm reveal contact và các lần sửa. |

## Chủ sở hữu trạng thái

`job.status` chỉ nhận `DRAFT`, `OPEN` hoặc `CLOSED`. `application.processing_status` quản lý các trạng thái như `EXTRACTING`, `DONE`, `EXTRACT_FAILED` và `REVIEW_REQUIRED`.

## Version và đồng thời

- `job.version` dùng cho optimistic locking khi sửa.
- `jd_version_id` của application không thay đổi.
- Sửa JD đã publish tạo version mới; kết quả cũ vẫn có thể tái hiện.
- Cập nhật bằng version cũ trả `409 Conflict` và không ghi đè thay đổi mới.

## Phân loại dữ liệu

- **Hạn chế cao:** CV gốc, contact ciphertext, mapping và credential.
- **Nội bộ:** CV đã che, JSON trích xuất, kết quả scoring và audit record.
- **Công khai:** các trường JD được đánh dấu hiển thị cho ứng viên.
