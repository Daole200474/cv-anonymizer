# Quy tắc nghiệp vụ

## Job và JD

- Job có trạng thái `DRAFT`, `OPEN`, `CLOSED` hoặc `ARCHIVED`. Vòng đời này tách khỏi trạng thái xử lý CV. Khi cần tuyển đợt tiếp theo, nhà tuyển dụng có thể tạo đợt tuyển mới (`new-round`) sao chép JD đã chuẩn hóa từ tin nguồn trong cùng nhóm `recruitment_round_groups`.
- Job chỉ nhận CV khi đang mở, thỏa `open_at <= now < close_at`, được hiển thị công khai và chưa vượt quota.
- Nhà tuyển dụng có thể đặt `max_submissions`.
- Nếu không nhập thời điểm mở, thời điểm publish sẽ trở thành `open_at`. Thời gian lưu trong UTC; giao diện dùng `Asia/Ho_Chi_Minh`.
- JD đã xác nhận được tạo thành một version. Nếu đã có application thì mọi thay đổi tạo `jd_version_id` mới.
- Nếu không có requirement nào cho một nhóm tiêu chí, loại nhóm đó khỏi điểm và chuẩn hóa lại trọng số. Requirement có priority là `required` hoặc `preferred`.

## Application và định danh

- Thông tin cần để liên hệ là tên, điện thoại và email. Ứng viên phải đồng ý che/chấm trước khi nộp; lựa chọn cho phép xem contact là quyết định cuối cho application đó.
- Contact được mã hóa ngoài dữ liệu chấm. `email_hash` một chiều dùng cho phát hiện trùng và giới hạn tần suất.
- Candidate chỉ xem application và kết quả của chính mình.
- Cùng email, cùng JD và cùng hash file trong 24 giờ là trùng. File khác tạo application mới và bản cũ bị loại khỏi xếp hạng hiện tại.
- Cùng hash CV với JD khác có thể dùng lại kết quả anonymize/extract mà không chạy lại hai bước này.

## Xử lý

Mỗi application chạy qua một pipeline extraction duy nhất, bên trong có nhiều bước:

```text
RECEIVED → ANONYMIZING → ANONYMIZED → EXTRACTING → EXTRACTED → SCORING → DONE
```

Trạng thái lỗi là `ANONYMIZATION_FAILED`, `EXTRACT_FAILED`, `SCORING_FAILED`, và `REVIEW_REQUIRED` (nếu gọi API `/retry` vượt quá 3 lượt cộng dồn). Trên giao diện vận hành, nhà tuyển dụng bấm trực tiếp vào bước `Khử nhận dạng`, `Trích xuất` hoặc `So khớp` (kèm hộp thoại xác nhận) để khởi chạy lại từ bước đã chọn đến hoàn tất (`POST /candidates/{id}/reprocess`), xóa điểm cũ và bỏ qua cache trích xuất khi chạy từ `ANONYMIZING` hoặc `EXTRACTING`.

## Chấm điểm và bằng chứng

- Scoring chỉ đọc CV JSON và JD JSON đã được kiểm tra hợp lệ.
- Sáu nhóm tiêu chí chấm điểm là `experience` (Kinh nghiệm), `skills` (Kỹ năng), `tools` (Công cụ), `education` (Học vấn), `certifications` (Chứng chỉ) và `languages` (Ngoại ngữ). `projects`, `awards` và `publications` chỉ dùng để hiển thị ngữ cảnh CV, không tham gia tiêu chí, trọng số, điểm hoặc xếp hạng.
- Mục `awards` và `publications` được giữ nguyên tên thành tích và năm (nếu có) để hiển thị tham khảo ở chế độ “Không tính điểm” và không ảnh hưởng công thức 6 tiêu chí; các định danh trực tiếp (họ tên, email, SĐT, trường học, tổ chức, liên kết hồ sơ cá nhân như ORCID/Google Scholar) nếu xuất hiện trong đoạn văn bản vẫn bị che ở bước `ANONYMIZING`. Hồ sơ cũ đã xử lý theo quy tắc che trước đó có thể bấm chạy lại từ bước `ANONYMIZING` để hiển thị đầy đủ.
- So khớp không phân biệt hoa thường và dùng alias đã cấu hình. Bằng chứng có thể lấy từ skills và responsibilities.
- `missing_evidence`, `redacted`, `uncertain` và `not_required_by_jd` là bốn trạng thái khác nhau.
- Contact, tuổi, giới tính, ảnh và địa điểm không bao giờ ảnh hưởng điểm.
- Nhà tuyển dụng có thể tùy chỉnh tỷ trọng các nhóm tiêu chí đang áp dụng cho từng hồ sơ (tổng 100%) hoặc khôi phục tỷ trọng mặc định của JD để tính lại điểm tổng hợp từ điểm thành phần đã lưu, không làm thay đổi dữ liệu trích xuất gốc.
- Thông tin liên hệ chỉ được giải mã và hiển thị khi ứng viên đã đồng ý (`contact_consent`) và có thao tác xác nhận rõ ràng của nhà tuyển dụng; hỗ trợ ẩn lại liên hệ; mọi thao tác mở/ẩn ghi nhận vào `audit_events`.

## Đo lường

```text
Precision = TP / (TP + FP)
Recall    = TP / (TP + FN)
F1        = 2 * Precision * Recall / (Precision + Recall)
```

Anonymize đo theo từng loại PII. Extraction đo theo từng trường bằng normalized match, báo cả micro và macro. Scoring so sánh với rubric chấm tay của recruiter theo từng tiêu chí, không chỉ theo tổng điểm.
