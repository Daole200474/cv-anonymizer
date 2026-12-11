# ADR-005: Semantic tag khi che thông tin

**Trạng thái:** accepted

Thay thông tin định danh trực tiếp và gián tiếp bằng placeholder dạng thẻ như `[FULL_NAME]`, `[EMAIL]`, `[+84_PHONE]`, `[ADDRESS]`, `[NATIONAL_ID]`, `[SCHOOL]`, `[ORGANIZATION]` (các thẻ này bị loại khỏi CV JSON chuẩn). Hệ thống không tự tạo danh tính thay thế.

Riêng `awards` và `publications` sử dụng tập nhãn thay thế an toàn ngay ở bước khử nhận dạng. Nhãn có thể giữ loại giải thưởng hoặc một chủ đề nghiên cứu rộng từ danh sách cố định; không kèm tiêu đề, tác giả, nơi công bố, DOI/URL, năm hay số lượng. Các nhãn được gộp trùng và bảo toàn qua trích xuất để hiển thị tham khảo “Không tính điểm”.
