# Backlog

## Hoàn thiện OCR cho PDF scan (làm sau)

**Hiện trạng:** PDF scan và PDF mixed đã được nhận diện theo từng trang. OCR cục bộ trả về text theo dòng cùng tọa độ, sau đó hệ thống che trực tiếp các vùng PII trên ảnh PDF. Chỉ xuất file khi người dùng đã hoàn thành manual review và confidence OCR đạt ngưỡng policy.

**Cần hoàn thiện sau:**

1. Thêm phát hiện khuôn mặt và QR code đáng tin cậy trên trang scan.
2. Lưu bằng chứng review cục bộ thay cho cờ `--manual-review-completed` do người dùng tự xác nhận.
3. Render PDF đầu ra thành ảnh và so sánh tự động các vùng che.
4. Hỗ trợ layout OCR phức tạp hơn như bảng và nhiều cột.

**Lưu ý:** Không được tự xuất PDF nếu OCR không đọc được trang, confidence thấp hoặc manual review chưa hoàn tất.
