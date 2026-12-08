# ADR-005: Semantic tag khi che thông tin

**Trạng thái:** accepted

Thay thông tin định danh trực tiếp và gián tiếp bằng placeholder dạng thẻ như `[FULL_NAME]`, `[EMAIL]`, `[+84_PHONE]`, `[ADDRESS]`, `[NATIONAL_ID]`, `[SCHOOL]`, `[ORGANIZATION]` (các thẻ này bị loại khỏi CV JSON chuẩn). Hệ thống không tự tạo danh tính thay thế.

Riêng hai mục `awards` và `publications` sử dụng bốn nhãn thay thế an toàn tiếng Việt chuẩn hóa ngay ở bước khử nhận dạng (`Có giải thưởng`; `Có công bố khoa học`, `Có bản thảo đang xét duyệt`, `Có nghiên cứu khoa học`), được gộp trùng và không kèm tiêu đề, tác giả, nơi công bố, DOI/URL, năm hay số lượng. Khác với thẻ `[LABEL]`, bốn nhãn an toàn này được bảo toàn qua trích xuất để hiển thị ngữ cảnh tham khảo “Không tính điểm”.
