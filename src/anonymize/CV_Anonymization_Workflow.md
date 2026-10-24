# Quy trình ẩn danh CV PDF

## Mục tiêu

Nhận một CV PDF có đầy đủ thông tin cá nhân và tạo ra một PDF mới đã che các thông tin có thể nhận diện ứng viên. File đầu ra phải không còn dữ liệu nhạy cảm cả ở phần nhìn thấy lẫn text layer có thể copy/search.

## Phạm vi bản đầu (MVP)

- Hỗ trợ PDF có thể bôi chọn và copy text.
- Che: họ tên, email, số điện thoại, URL cá nhân (LinkedIn/GitHub/portfolio), địa chỉ, ngày sinh, giới tính, ảnh chân dung và QR code nếu có.
- Xuất một file `<id>_anonymized.pdf`.
- Với PDF có text layer, ảnh chân dung và QR code được che sau bước review. PDF scan toàn trang sẽ được hỗ trợ ở giai đoạn sau vì cần OCR.

## Luồng xử lý

```mermaid
flowchart LR
    A[CV PDF gốc] --> B[Trích xuất text và tọa độ]
    B --> C[Phát hiện dữ liệu nhạy cảm]
    C --> D[Review vùng cần che]
    D --> E[Redaction vĩnh viễn]
    E --> F[Kiểm tra lại]
    F --> G[CV PDF đã ẩn danh]
```

## Các bước thực hiện

| Bước | Thực hiện | Kết quả |
|---|---|---|
| 1. Nhận file | Kiểm tra PDF có text layer hay là bản scan. Gán `document_id`. | CV đầu vào được phân loại. |
| 2. Trích xuất | Đọc từng word/text block cùng số trang và `bbox` (tọa độ vùng text). | Text và vị trí tương ứng trên trang. |
| 3. Phát hiện | Dùng regex cho email, phone, URL, ngày tháng; dùng rule/AI hoặc review cho name và address. | Danh sách vùng nhạy cảm cần che. |
| 4. Review | Kiểm tra vùng có độ tin cậy thấp, ảnh chân dung, QR code và tên riêng. | Danh sách redaction đã xác nhận. |
| 5. Che vĩnh viễn | Dùng PDF redaction để xóa text gốc; che vùng ảnh và chèn placeholder, ví dụ `[IMAGE-PERSONAL]`. | PDF không còn nội dung gốc ở các vùng đã che. |
| 6. Kiểm tra | Trích xuất text lần nữa, tìm giá trị gốc và render trang để kiểm tra bằng mắt. | Kết quả pass/fail cho từng CV. |
| 7. Xuất file | Chỉ xuất PDF khi tất cả kiểm tra đều pass. | `<id>_anonymized.pdf`. |

## Dữ liệu nhạy cảm và cách xử lý

| Loại | Cách phát hiện | Cách thay thế |
|---|---|---|
| Họ tên | Header CV, Vietnamese Name Rules, review | `[FULL_NAME]` hoặc che trắng |
| Email | Regex | `[EMAIL]` |
| Số điện thoại | Regex | `[+84_PHONE]` (VN) / `[PHONE]` (Quốc tế) |
| LinkedIn/GitHub/portfolio | Regex URL | `[PROFILE_URL]` |
| Địa chỉ | Keyword + regex + review | `[ADDRESS]` |
| Ngày sinh | Keyword + regex + review | `[DOB]` |
| Giới tính | Keyword + regex + review | `[GEN]` |
| Ảnh chân dung | Image detection + review | `[IMAGE-PERSONAL]` |
| QR code | Image detection + review | `[QR_CODE]` |

## Yêu cầu kỹ thuật chính

- Dùng PyMuPDF (`fitz`) để lấy word kèm `bbox` và áp dụng redaction.
- Không chỉ vẽ hình chữ nhật đè lên text: cần áp dụng redaction để text gốc không thể copy hoặc trích xuất lại.
- Thêm padding nhỏ quanh `bbox` để tránh sót ký tự ở rìa.
- Lưu `document_id`, loại dữ liệu đã che, trang, `bbox`, confidence và trạng thái review; không lưu lâu dài giá trị nhạy cảm gốc nếu không cần thiết.

## Kiểm tra bắt buộc trước khi bàn giao

- Không còn email, phone, URL hoặc name gốc khi extract text từ PDF đầu ra.
- Không còn thông tin nhạy cảm khi xem PDF đã render thành ảnh.
- Các vùng có confidence thấp đã được review thủ công.
- File gốc chỉ nằm trong khu vực nội bộ; không commit hoặc upload vào Git/GitLab công khai.

## Thứ tự triển khai

1. Tạo script xử lý một PDF text và che email, phone, URL.
2. Thêm name, address, date of birth và bước review.
3. Thêm verification tự động và log trạng thái.
4. Hỗ trợ PDF scan toàn trang bằng OCR.
