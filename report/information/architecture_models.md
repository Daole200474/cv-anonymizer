# Mô hình kiến trúc hệ thống

Tài liệu giải thích các mô hình dùng trong báo cáo. Hình chỉnh sửa được trong report/diagrams là nguồn sơ đồ thống nhất; không duy trì bản tuần tự song song có nội dung khác nhau.

## 1 Kiến trúc và ranh giới dữ liệu

Ứng viên xem vị trí tuyển dụng, nộp CV và theo dõi kết quả cá nhân. Nhà tuyển dụng quản lý tin, xem kết quả ẩn danh và mở liên hệ có kiểm toán. Ứng dụng quản lý phiên, quyền sở hữu, trạng thái và lưu trữ. Worker xử lý tác vụ nền trong ứng dụng; không có hàng đợi chuyên dụng được mô tả như thành phần đã triển khai.

Khử nhận dạng chạy cục bộ. Trích xuất đọc PDF đã che, tạo bằng chứng tọa độ và gửi nội dung được phép đến Gemini khi có đồng ý xử lý. JSON hợp lệ được so với JD theo phiên bản. Chấm điểm kết hợp quy tắc và mô hình ngữ nghĩa cục bộ tùy chọn; không giao quyết định điểm cho dịch vụ LLM.

## 2 Danh mục hình

| Hình | Nội dung                                                      |
| ----- | -------------------------------------------------------------- |
| 3.1.1 | Kiến trúc tổng thể                                         |
|       |                                                                |
| 3.3.1 | Pipeline khử nhận dạng                                      |
| 3.3.2 | Trích xuất CV và chuẩn hóa JD                             |
| 3.3.3 | So khớp CV–JD và tổng hợp điểm                          |
| 3.5.1 | 12 use case của hai vai trò                                  |
| 3.6.1 | Các trang UC-01, UC-09, UC-10 và UC-11 về xác thực        |
| 3.6.2 | UC-02 quản lý tin tuyển dụng                               |
| 3.6.3 | Các trang UC-03 nộp CV và UC-08 tra cứu kết quả          |
| 3.6.4 | UC-04 xử lý lại và INT-01 thuộc UC-03 về xử lý nền    |
| 3.6.5 | Các trang UC-05 đánh giá và UC-12 điều chỉnh kết quả |
| 3.6.6 | UC-06 mở liên hệ                                            |
| 3.6.7 | Vòng đời trạng thái hồ sơ                               |
| 3.7.1 | Mười bảng và quan hệ tham chiếu logic                    |

## 3 Danh mục use case

| Mã   | Tên use case                       | Vai trò          |
| ----- | ----------------------------------- | ----------------- |
| UC-01 | Đăng nhập                        | Nhà tuyển dụng |
| UC-02 | Quản lý tin tuyển dụng          | Nhà tuyển dụng |
| UC-03 | Nộp CV                             | Ứng viên        |
| UC-04 | Yêu cầu xử lý lại hồ sơ      | Nhà tuyển dụng |
| UC-05 | Đánh giá hồ sơ ẩn danh        | Nhà tuyển dụng |
| UC-06 | Mở thông tin liên hệ            | Nhà tuyển dụng |
| UC-07 | Xem tin tuyển dụng                | Ứng viên        |
| UC-08 | Theo dõi tiến trình và xem kết quả cá nhân        | Ứng viên        |
| UC-09 | Đăng ký tài khoản              | Nhà tuyển dụng |
| UC-10 | Đổi mật khẩu                    | Nhà tuyển dụng |
| UC-11 | Đặt lại mật khẩu               | Nhà tuyển dụng |
| UC-12 | Điều chỉnh kết quả đánh giá | Nhà tuyển dụng |

Mỗi mã UC có một bảng trong mục 3.6. Lưu database, ghi nhật ký và thực hiện thuật toán là bước nội bộ; không phải tác nhân ngoài hệ thống. INT-01 mô tả xử lý nền sau khi UC-03 tiếp nhận hồ sơ.

## 4 Các quy tắc đọc mô hình

- Tạo mới cho phép mở ngay khi JD hợp lệ hoặc lưu bản nháp. Bản nháp cần xác nhận trước khi mở.
- REVIEW_REQUIRED của hồ sơ hiện được đặt khi hết lượt thử lại. Không đồng nhất với kết quả hậu kiểm cần xem xét của anonymizer.
- Điều chỉnh trọng số và độ tin cậy sử dụng điểm đã lưu tại ứng dụng; không chạy lại toàn bộ thuật toán so khớp.
- Mở liên hệ cần quyền sở hữu và consent. Code chưa bắt buộc trạng thái sơ tuyển hoặc lý do khác rỗng; SRS FR-10 còn nêu yêu cầu sau shortlist nên đây là chênh lệch giữa yêu cầu và hiện trạng.
- Nhật ký mở liên hệ có thể bị xóa cùng hồ sơ; không phải dữ liệu bất biến hoặc vĩnh viễn.
- Thời gian và JSON lưu trong TEXT; cờ dùng INTEGER. REF trong ERD là tham chiếu logic, chưa được khai báo bằng FOREIGN KEY.
- Mô hình ngữ nghĩa chạy cục bộ khi phụ thuộc và trọng số mô hình đã sẵn sàng. Khi không khả dụng, dùng các tầng xác định còn lại.

## 5 Định dạng và xuất hình

Các file drawio giữ khả năng chỉnh sửa. File tuần tự có thể gồm nhiều trang; chọn đúng trang có mã UC trước khi xuất. Dùng ảnh vector khi chèn vào Word và đánh số bằng caption. Đặc tả và mô tả dữ liệu có bản Markdown cùng nội dung với Word.
