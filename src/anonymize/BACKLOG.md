# Backlog

## Hỗ trợ PDF scan hoặc mixed PDF (làm sau)

**Hiện trạng:** Lệnh `anonymize-pdf` chỉ nhận PDF có text layer đầy đủ. Nếu một trang là scan/ảnh,
tool trả về `PDF_TEXT_LAYER_REQUIRED` và không xuất file. Đây là cơ chế an toàn để tránh sót dữ liệu
nhạy cảm trên trang không có text layer.

**Cần triển khai sau:**

1. Nhận diện từng trang text-PDF và scan-PDF.
2. Chạy OCR cục bộ cho trang scan để lấy text và tọa độ.
3. Áp dụng các rule PII lên kết quả OCR, rồi che theo tọa độ ảnh.
4. Render PDF đầu ra để kiểm tra trực quan các vùng che.
5. Đánh dấu `manual review required` khi OCR không đủ tin cậy hoặc không xác định được vùng che.

**Lưu ý:** Không được tự xuất PDF nếu một vùng nhạy cảm trên trang scan chưa xác định được tọa độ che đáng tin cậy.
