# ADR-004: Chính sách đọc và kiểm tra dữ liệu

**Trạng thái:** accepted

Dùng bước đọc layout, tách section và chuẩn hóa LLM tùy chọn trong cùng một pipeline extraction. Validation deterministic kiểm tra ngày tháng, GPA, kiểu danh sách, placeholder, uncertainty và các trường bắt buộc trước khi scoring.
