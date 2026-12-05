# ADR-007: Hợp đồng JD v2 có nguồn và phiên bản độc lập

Trạng thái: accepted. Ngày: 05/12/2026. Đạo yêu cầu triển khai đặc tả JD v2.

## Quyết định

- Chỉ yêu cầu năng lực ứng viên rõ ràng được đưa vào `requirements[]`, với
  `source_section`, `source_quote` và lịch sử gộp nguồn. Nhiệm vụ và môi trường
  kỹ thuật không tự sinh tiêu chí chấm điểm.
- `review_requirements[]` giữ kỹ năng mềm, kinh nghiệm định tính và nội dung
  chưa có quy tắc so sánh. Scorer không chấm collection này.
- Gộp yêu cầu cùng priority, phạm vi và điều kiện. Điều kiện ưu tiên mạnh hơn
  không được biến thành bắt buộc. Số năm gắn năng lực dùng trục experience.
- CV và JD dùng registry taxonomy chung cho tên công nghệ và khái niệm đã biết.
  Tên chưa có mapping giữ category đầu vào; registry cần được bổ sung có kiểm thử.
- `language_level` ghi hệ và mức của CEFR, IELTS, TOEIC, JLPT, TOPIK, HSK hoặc
  descriptive. Không tự quy đổi các hệ; descriptive chưa có rule là tham khảo.
- Diagnostics có severity info, warning hoặc blocking. Warning gắn requirement
  loại item đó; blocking hoặc không còn requirement chặn scoring và publish.
  Không có nút xác nhận để bỏ qua blocking; sửa nguồn và trích lại.
- JD cũ không có schema_version vẫn đọc theo hợp đồng cũ. Trích lại tạo một
  `jd_versions` mới. Submission hiện có giữ JD snapshot và kết quả đã lưu.

## Kiểm chứng và giới hạn

Test synthetic kiểm tra ranh giới nguồn, priority, choice, duration, provenance,
ngôn ngữ, legacy và snapshot. Đây là bằng chứng hành vi phần mềm; không phải
bằng chứng độ chính xác extraction trên dữ liệu thực tế hoặc cam kết 90%.
Không gọi Gemini trong kiểm thử triển khai này.
