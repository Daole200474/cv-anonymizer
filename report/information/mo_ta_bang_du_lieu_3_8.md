# 3.8. Mô tả chi tiết các bảng dữ liệu

Tài liệu này mô tả chi tiết cấu trúc 9 bảng trong cơ sở dữ liệu tương ứng với sơ đồ ERD (`Hình 3.22` / `3_22_erd_co_so_du_lieu.drawio`) và mã nguồn khởi tạo tại `src/ui/app.py`.

Kiểu dữ liệu theo câu lệnh khởi tạo hiện tại: thời gian ISO-8601 và JSON lưu trong TEXT; cờ đúng/sai dùng INTEGER. PK là khóa chính; NN là NOT NULL (bắt buộc có giá trị); D là giá trị mặc định. REF là tham chiếu logic do ứng dụng quản lý, không phải ràng buộc FOREIGN KEY đã được khai báo trong database. ERD chỉ trình bày các trường chính; bảng dưới mô tả đầy đủ hơn.

## 3.8.1 Bảng `recruiters`

Lưu thông tin tài khoản nhà tuyển dụng và cơ chế khóa tạm thời chống dò mật khẩu.

**Bảng 3.8.1. Mô tả cấu trúc bảng `recruiters`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `id` | `TEXT, PK` | Mã định danh duy nhất (UUID) của nhà tuyển dụng. |
| `username` | `TEXT, UNIQUE` | Tên đăng nhập duy nhất của nhà tuyển dụng. |
| `password_hash` | `TEXT, NN` | Chuỗi mật khẩu đã được băm an toàn bằng thuật toán bcrypt. |
| `email` | `TEXT` | Địa chỉ email dùng để đăng nhập và nhận liên kết đặt lại mật khẩu. |
| `full_name` | `TEXT` | Họ và tên hiển thị của nhà tuyển dụng. |
| `created_at` | `TEXT` | Thời điểm tạo tài khoản (định dạng ISO-8601 UTC). |
| `updated_at` | `TEXT` | Thời điểm cập nhật thông tin tài khoản gần nhất (UTC). |
| `password_changed_at` | `TEXT` | Thời điểm đổi mật khẩu gần nhất nhằm phục vụ kiểm toán bảo mật. |
| `failed_login_attempts` | `INTEGER, NN, D=0` | Số lần đăng nhập sai liên tiếp hiện tại. |
| `locked_until` | `TEXT` | Thời điểm hết hạn khóa tạm thời sau 5 lần đăng nhập sai liên tiếp (15 phút). |

## 3.8.2 Bảng `password_reset_tokens`

Lưu mã xác thực đặt lại mật khẩu dùng một lần gửi qua email SMTP.

**Bảng 3.8.2. Mô tả cấu trúc bảng `password_reset_tokens`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `token_hash` | `TEXT, PK` | Giá trị băm SHA-256 của mã đặt lại mật khẩu (không lưu mã gốc). |
| `recruiter_id` | `TEXT, REF, NN` | Mã nhà tuyển dụng yêu cầu đặt lại mật khẩu (tham chiếu `recruiters.id`). |
| `expires_at` | `TEXT, NN` | Thời điểm hết hiệu lực của mã (mặc định 15 phút kể từ khi tạo). |
| `used_at` | `TEXT` | Thời điểm mã đã được sử dụng nhằm ngăn chặn tái sử dụng. |
| `created_at` | `TEXT, NN` | Thời điểm khởi tạo yêu cầu đặt lại mật khẩu (UTC). |

## 3.8.3 Bảng `sessions`

Quản lý phiên đăng nhập của nhà tuyển dụng thông qua cookie HttpOnly.

**Bảng 3.8.3. Mô tả cấu trúc bảng `sessions`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `id` | `TEXT, PK` | Mã phiên đăng nhập ngẫu nhiên (giá trị cookie `session_id`). |
| `recruiter_id` | `TEXT, REF, NN` | Mã nhà tuyển dụng sở hữu phiên (tham chiếu `recruiters.id`). |
| `created_at` | `TEXT, NN` | Thời điểm khởi tạo phiên đăng nhập (UTC). |
| `last_seen_at` | `TEXT, NN` | Thời điểm ghi nhận hoạt động gần nhất của phiên. |
| `expires_at` | `TEXT, NN` | Thời điểm hết hạn phiên đăng nhập (mặc định 8 giờ). |
| `ip` | `TEXT` | Địa chỉ IP của thiết bị đăng nhập phục vụ đối chiếu kiểm toán. |

## 3.8.4 Bảng `recruitment_round_groups`

Quản lý nhóm các đợt tuyển dụng dùng chung tiêu đề gốc để cấp phát số đợt tăng dần (`Đợt 2`, `Đợt 3`...) khi nhà tuyển dụng tạo đợt tuyển mới từ tin nguồn.

**Bảng 3.8.4. Mô tả cấu trúc bảng `recruitment_round_groups`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `id` | `TEXT, PK` | Mã định danh duy nhất (UUID) của nhóm đợt tuyển dụng. |
| `recruiter_id` | `TEXT, REF, NN` | Mã nhà tuyển dụng sở hữu nhóm đợt tuyển (tham chiếu `recruiters.id`). |
| `base_title` | `TEXT, NN` | Tiêu đề gốc của vị trí tuyển dụng dùng để sinh tên các đợt tiếp theo. |
| `next_round` | `INTEGER, NN, D=2` | Số thứ tự đợt tuyển kế tiếp sẽ cấp phát, kiểm soát tạo đợt đồng thời. |

## 3.8.5 Bảng `jobs`

Lưu thông tin tin tuyển dụng, cấu hình nhận CV, trọng số chấm điểm, liên kết đợt tuyển và trạng thái phát hành.

**Bảng 3.8.5. Mô tả cấu trúc bảng `jobs`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `id` | `TEXT, PK` | Mã định danh duy nhất (UUID) của tin tuyển dụng. |
| `recruiter_id` | `TEXT, REF, NN` | Mã nhà tuyển dụng tạo tin tuyển dụng (tham chiếu `recruiters.id`). |
| `title` | `TEXT, NN` | Tiêu đề vị trí tuyển dụng. |
| `description` | `TEXT, NN` | Mô tả tóm tắt vị trí tuyển dụng. |
| `jd_input` | `TEXT (JSON), NN` | Dữ liệu JD đầu vào dạng văn bản, kết quả chuẩn hóa và trạng thái `validation_status`. |
| `status` | `TEXT, NN, D='draft'` | Trạng thái tin tuyển dụng: `draft`, `open`, `closed` hoặc `archived`. |
| `open_at` | `TEXT` | Thời điểm bắt đầu mở nhận hồ sơ (lưu UTC, hiển thị UTC+07:00). |
| `close_at` | `TEXT` | Hạn chót ngừng nhận hồ sơ (lưu UTC, hiển thị UTC+07:00). |
| `last_opened_at` | `TEXT` | Thời điểm mở tuyển gần nhất của vị trí. |
| `first_published_at` | `TEXT` | Thời điểm công khai lần đầu của tin tuyển dụng (dùng tính nhãn `Mới đăng` phía ứng viên). |
| `max_submissions` | `INTEGER` | Giới hạn số lượng hồ sơ tối đa được phép tiếp nhận (1–100). |
| `scoring_weights` | `TEXT (JSON), NN` | Tỷ trọng điểm của 6 nhóm tiêu chí áp dụng cho vị trí. |
| `version` | `INTEGER, NN, D=1` | Số phiên bản bản ghi dùng cho khóa lạc quan (Optimistic Locking, trả `409` khi xung đột). |
| `jd_version` | `INTEGER, NN, D=1` | Số phiên bản JD hiện hành đang áp dụng cho hồ sơ mới. |
| `jd_confirmed` | `INTEGER, NN, D=0` | Cờ xác nhận nhà tuyển dụng đã duyệt JD chuẩn hóa (0: chưa, 1: đã duyệt). |
| `recruitment_group_id` | `TEXT, REF` | Mã nhóm đợt tuyển dụng (tham chiếu `recruitment_round_groups.id`, có giá trị khi thuộc chuỗi nhiều đợt). |
| `round_number` | `INTEGER, NN, D=1` | Số thứ tự đợt tuyển trong nhóm (chỉ mục duy nhất theo cặp `recruitment_group_id`, `round_number`). |
| `updated_at` | `TEXT` | Thời điểm cập nhật cấu hình tin tuyển dụng gần nhất (UTC). |
| `updated_by` | `TEXT` | Mã hoặc tên tài khoản thực hiện lần cập nhật gần nhất. |

## 3.8.6 Bảng `jd_versions`

Lưu bản chụp JD chuẩn hóa. Phiên bản đã gắn với hồ sơ được bảo toàn khi chỉnh sửa JD; phiên bản chưa có hồ sơ sử dụng có thể được cập nhật.

**Bảng 3.8.6. Mô tả cấu trúc bảng `jd_versions`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `id` | `TEXT, PK` | Mã phiên bản ghép từ mã tin tuyển dụng và số phiên bản, theo dạng `job_id:vN`. |
| `job_id` | `TEXT, REF, NN` | Mã tin tuyển dụng tương ứng (tham chiếu `jobs.id`). |
| `version` | `INTEGER, NN` | Số thứ tự phiên bản tăng dần (ràng buộc duy nhất cặp `job_id`, `version`). |
| `normalized_json` | `TEXT (JSON), NN` | Nội dung JD đã chuẩn hóa gồm 6 tiêu chí chấm điểm và trọng số tại thời điểm chụp. |
| `source_json` | `TEXT (JSON)` | Bản lưu cấu trúc văn bản JD nguồn trước khi chuẩn hóa. |
| `created_at` | `TEXT, NN` | Thời điểm tạo bản chụp phiên bản JD (UTC). |
| `created_by` | `TEXT, NN` | Định danh nhà tuyển dụng tạo phiên bản JD. |

## 3.8.7 Bảng `submissions`

Lưu hồ sơ ứng tuyển, đường dẫn phân vùng tệp, trạng thái pipeline, kết quả trích xuất, kết quả so khớp và trạng thái duyệt của nhà tuyển dụng.

**Bảng 3.8.7. Mô tả cấu trúc bảng `submissions`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `id` | `TEXT, PK` | Mã định danh ẩn danh (UUID) của hồ sơ ứng tuyển. |
| `job_id` | `TEXT, REF, NN` | Mã tin tuyển dụng ứng viên nộp vào (tham chiếu `jobs.id`). |
| `jd_version_id` | `TEXT, REF` | Mã phiên bản JD cố định tại thời điểm nộp (tham chiếu `jd_versions.id`). |
| `filename` | `TEXT, NN` | Tên tệp CV gốc (bị ẩn hoàn toàn khỏi giao diện đánh giá cho đến khi mở liên hệ). |
| `path` | `TEXT, NN` | Đường dẫn tệp CV gốc trong vùng lưu trữ riêng tư (lưu tối đa 14 ngày). |
| `anonymized_path` | `TEXT` | Đường dẫn PDF khử nhận dạng được phép giữ lại sau hậu kiểm; kết quả `BLOCKED` không được chuyển tiếp. |
| `extracted_path` | `TEXT` | Tham chiếu artifact JSON trong lưu trữ local hoặc S3 theo cấu hình. |
| `status` | `TEXT, NN` | Trạng thái pipeline: `RECEIVED`, `ANONYMIZING`, `ANONYMIZED`, `EXTRACTING`, `EXTRACTED`, `SCORING`, `DONE` hoặc `ANONYMIZATION_FAILED`, `EXTRACT_FAILED`, `SCORING_FAILED`, `REVIEW_REQUIRED`. |
| `score` | `REAL` | Điểm phù hợp tổng thể trên thang 0 đến 100. |
| `extracted_json` | `TEXT (JSON)` | Hồ sơ năng lực JSON đã khử định danh (không chứa PII, tên trường, tên công ty; Giải thưởng và Công bố khoa học lưu dạng thông tin tham khảo không tính điểm). |
| `score_json` | `TEXT (JSON)` | Báo cáo chấm điểm chi tiết 6 tiêu chí, bằng chứng khớp, tiêu chí thiếu, tỷ trọng áp dụng riêng (nếu điều chỉnh) và tầng đối sánh. |
| `contact_json` | `TEXT` | Thông tin liên hệ mã hóa Fernet gồm họ tên, email và điện thoại; chỉ giải mã hiển thị khi `contact_revealed = 1`. |
| `contact_consent` | `INTEGER, NN, D=0` | Cờ đồng ý cho phép liên hệ về vị trí ứng tuyển (0: không, 1: đồng ý). |
| `gemini_consent` | `INTEGER, NN, D=0` | Cờ đồng ý trích xuất cấu trúc từ văn bản CV đã ẩn danh (0: không, 1: đồng ý). |
| `extraction_reader` | `TEXT` | Bộ đọc trích xuất đã sử dụng (worker hiện dùng `layout-gemini`). |
| `outbound_processing` | `INTEGER, NN, D=0` | Cờ ghi nhận hồ sơ đã gửi văn bản ẩn danh ra API trích xuất bên ngoài. |
| `file_sha256` | `TEXT` | Mã băm SHA-256 của tệp CV dùng để tái sử dụng cache và phát hiện nộp trùng. |
| `email_hash` | `TEXT` | Mã băm email ứng viên phục vụ quy tắc phát hiện nộp lại mà không lưu email thô. |
| `is_superseded` | `INTEGER, NN, D=0` | Đánh dấu bản nộp cũ đã bị thay thế bởi lần nộp mới hơn (loại khỏi xếp hạng hiện tại). |
| `review_state` | `TEXT, NN, D='unreviewed'` | Trạng thái duyệt của nhà tuyển dụng: `unreviewed` (Chưa duyệt), `contact` (Liên hệ), `accepted` (Đạt) hoặc `not_suitable` (Chưa phù hợp). |
| `shortlisted` | `INTEGER, NN, D=0` | Cột tương thích cũ từ phiên bản trước; giao diện hiện hành đã chuyển sang quản lý qua `review_state`. |
| `retry_count` | `INTEGER, NN, D=0` | Bộ đếm lượt thử lại qua API `/retry` (tối đa 3 lượt; được đặt về 0 khi khởi chạy lại từ bước qua `/reprocess`). |
| `last_error` | `TEXT` | Mã và thông điệp lỗi tại bước dừng (`ANONYMIZATION_FAILED`, `EXTRACT_FAILED` hoặc `SCORING_FAILED`). |
| `contact_revealed` | `INTEGER, NN, D=0` | Cờ đánh dấu thông tin liên hệ đang mở hay ẩn (0: ẩn, 1: đang mở). |
| `created_at, updated_at` | `TEXT, NN` | Thời điểm tiếp nhận hồ sơ và thời điểm cập nhật trạng thái gần nhất (UTC). |

## 3.8.8 Bảng `candidate_access_tokens`

Lưu mã truy cập riêng tư cho phép ứng viên tự theo dõi tiến trình, xem đối chiếu chi tiết CV–JD và PDF đã khử nhận dạng của riêng mình.

**Bảng 3.8.8. Mô tả cấu trúc bảng `candidate_access_tokens`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `token_hash` | `TEXT, PK` | Giá trị băm SHA-256 của mã truy cập ứng viên. |
| `submission_id` | `TEXT, REF, NN` | Mã hồ sơ ứng tuyển tương ứng (tham chiếu `submissions.id`). |
| `expires_at` | `TEXT, NN` | Thời điểm hết hiệu lực của mã tra cứu (30 ngày). |
| `created_at` | `TEXT, NN` | Thời điểm cấp mã truy cập (UTC). |

## 3.8.9 Bảng `audit_events`

Nhật ký kiểm toán tổng hợp cho toàn bộ thao tác nghiệp vụ và sự kiện bảo mật trong hệ thống (bao gồm đăng nhập, đổi mật khẩu, quản lý tin/đợt tuyển, cập nhật trạng thái duyệt, mở/ẩn liên hệ và xóa dữ liệu). Các bản ghi kiểm toán được bảo toàn độc lập, không bị xóa khi xóa hồ sơ ứng viên.

**Bảng 3.8.9. Mô tả cấu trúc bảng `audit_events`**

| Thuộc tính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `id` | `TEXT, PK` | Mã định danh duy nhất (UUID) của sự kiện kiểm toán. |
| `actor` | `TEXT` | Tác nhân thực hiện hành động (mã nhà tuyển dụng, ứng viên hoặc hệ thống). |
| `session_id` | `TEXT, REF` | Mã phiên làm việc liên quan nếu có (tham chiếu `sessions.id`). |
| `ip` | `TEXT` | Địa chỉ IP phát sinh sự kiện. |
| `action` | `TEXT, NN` | Tên hành động nghiệp vụ hoặc bảo mật (ví dụ: `login`, `job_round_create`, `submission_reprocess`, `candidate_review_state`, `contact_reveal`, `contact_hide`, `candidate_data_delete`). |
| `object_type` | `TEXT` | Loại đối tượng chịu tác động (`recruiter`, `session`, `job`, `submission`). |
| `object_id` | `TEXT` | Mã định danh của đối tượng chịu tác động. |
| `result` | `TEXT` | Kết quả thực thi hành động (`ok`, `denied`, `failed`, giá trị trạng thái mới). |
| `created_at` | `TEXT, NN` | Thời điểm ghi nhận sự kiện kiểm toán (UTC). |
