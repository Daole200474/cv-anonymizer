# ADR-005: Semantic tag khi che thông tin

**Trạng thái:** accepted

Thay thông tin định danh trực tiếp và gián tiếp bằng placeholder dạng thẻ như `[FULL_NAME]`, `[EMAIL]`, `[+84_PHONE]`, `[ADDRESS]`, `[NATIONAL_ID]`, `[SCHOOL]`, `[ORGANIZATION]` (các thẻ này bị loại khỏi CV JSON chuẩn). Hệ thống không tự tạo danh tính thay thế.

Riêng hai mục `awards` và `publications` được giữ lại nội dung gốc để làm ngữ cảnh tham khảo chuyên môn (hiển thị với nhãn “Không tính điểm”, không tham gia chấm điểm hay xếp hạng), trong khi các PII trực tiếp và liên kết định danh cá nhân (như họ tên, email, số điện thoại, ORCID, Google Scholar, liên kết mạng xã hội) vẫn bị che bằng thẻ placeholder. Rủi ro truy ngược ở trường hợp bài báo/giải thưởng tác giả duy nhất được ghi nhận là giới hạn hiện tại cần cơ chế ẩn tùy chọn ở bước phát triển tiếp theo.
