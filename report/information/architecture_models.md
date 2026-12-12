# Mô hình kiến trúc hệ thống

Tài liệu giải thích các mô hình dùng trong báo cáo. Hình chỉnh sửa được trong `report/diagrams` là nguồn sơ đồ thống nhất; không duy trì bản tuần tự song song có nội dung khác nhau.

## 1 Kiến trúc và ranh giới dữ liệu

Ứng viên xem vị trí tuyển dụng, nộp CV, theo dõi tiến trình và xem kết quả đối chiếu cùng PDF đã khử nhận dạng của cá nhân. Nhà tuyển dụng quản lý tin và các đợt tuyển dụng, khởi chạy lại tiến trình theo từng bước, đánh giá hồ sơ ẩn danh, cập nhật trạng thái duyệt 4 mức, mở/ẩn liên hệ có kiểm toán và quản lý tài khoản. Ứng dụng quản lý phiên, quyền sở hữu, trạng thái và lưu trữ. Worker xử lý tác vụ nền trong ứng dụng; không có hàng đợi chuyên dụng được mô tả như thành phần đã triển khai.

Khử nhận dạng chạy cục bộ. Trích xuất đọc PDF đã che, tạo bằng chứng tọa độ và gửi nội dung được phép đến Gemini khi có đồng ý xử lý (các mục Giải thưởng/Công bố giữ nguyên tên và năm ở chế độ tham khảo không tính điểm, trong khi PII trực tiếp đi kèm vẫn bị che). JSON hợp lệ được so với JD theo phiên bản. Chấm điểm kết hợp quy tắc và mô hình ngữ nghĩa cục bộ; không giao quyết định điểm cho dịch vụ LLM.

## 2 Danh mục hình

| Hình | Nội dung |
| ----- | -------------------------------------------------------------- |
| 3.1 | Kiến trúc tổng thể |
| 3.2 | Quy trình khử nhận dạng CV |
| 3.3 | Quy trình trích xuất và chuẩn hóa CV |
| 3.4 | Quy trình trích xuất và chuẩn hóa JD |
| 3.5 | So khớp CV–JD và tổng hợp điểm |
| 3.6 | Sơ đồ use case tổng quát (14 use case của hai vai trò) |
| 3.7 | UC-01 xem tin tuyển dụng |
| 3.8, 3.9 | Các trang UC-02 nộp CV và UC-03 theo dõi tiến trình & xem kết quả cá nhân |
| 3.10, 3.11, 3.12, 3.14 | Các trang UC-04 đăng ký, UC-05 đăng nhập, UC-06 đặt lại mật khẩu và UC-08 đổi mật khẩu |
| 3.13, 3.16 | Các trang UC-07 quản lý tài khoản & nhật ký bảo mật và UC-10 tạo đợt tuyển dụng mới |
| 3.15 | UC-09 quản lý tin tuyển dụng |
| 3.17 | UC-11 xử lý lại theo bước và trang INT-01 thuộc UC-02 về xử lý nền |
| 3.18, 3.20 | Các trang UC-12 đánh giá hồ sơ ẩn danh và UC-14 điều chỉnh kết quả đánh giá |
| 3.19 | UC-13 mở và ẩn thông tin liên hệ |
| 3.21 | Vòng đời xử lý hồ sơ |
| 3.22 | Mô hình 9 bảng dữ liệu và quan hệ tham chiếu logic |
| 4.2 | Sơ đồ luồng màn hình tổng quan của hệ thống |

## 3 Danh mục use case

| Mã | Tên use case | Vai trò |
| ----- | ----------------------------------- | ----------------- |
| UC-01 | Xem tin tuyển dụng | Ứng viên |
| UC-02 | Nộp CV | Ứng viên |
| UC-03 | Theo dõi tiến trình và xem kết quả cá nhân | Ứng viên |
| UC-04 | Đăng ký tài khoản | Nhà tuyển dụng |
| UC-05 | Đăng nhập | Nhà tuyển dụng |
| UC-06 | Đặt lại mật khẩu | Nhà tuyển dụng |
| UC-07 | Quản lý tài khoản và nhật ký bảo mật | Nhà tuyển dụng |
| UC-08 | Đổi mật khẩu | Nhà tuyển dụng |
| UC-09 | Quản lý tin tuyển dụng | Nhà tuyển dụng |
| UC-10 | Tạo đợt tuyển dụng mới | Nhà tuyển dụng |
| UC-11 | Yêu cầu xử lý lại hồ sơ | Nhà tuyển dụng |
| UC-12 | Đánh giá hồ sơ ẩn danh | Nhà tuyển dụng |
| UC-13 | Mở và ẩn thông tin liên hệ | Nhà tuyển dụng |
| UC-14 | Điều chỉnh kết quả đánh giá | Nhà tuyển dụng |

Mỗi mã UC có một bảng trong mục 3.6 và một sơ đồ tuần tự tương ứng. Lưu database, ghi nhật ký và thực hiện thuật toán là bước nội bộ; không phải tác nhân ngoài hệ thống. `INT-01` mô tả xử lý nền sau khi `UC-02` tiếp nhận hồ sơ.

## 4 Các quy tắc đọc mô hình

- Tạo mới tin tuyển dụng nhận nội dung JD văn bản tự do, tự động chia đều tỷ trọng theo các nhóm tiêu chí xuất hiện; cho phép mở ngay khi JD hợp lệ hoặc lưu bản nháp (bản nháp cần xác nhận trước khi mở).
- Trên giao diện vận hành, nhà tuyển dụng bấm trực tiếp vào từng bước `Khử nhận dạng`, `Trích xuất` hoặc `So khớp` (kèm hộp thoại xác nhận) để khởi chạy lại từ bước chọn đến hoàn tất (`POST /candidates/{id}/reprocess`); API `/retry` vẫn giữ giới hạn 3 lượt cộng dồn trước khi đặt `REVIEW_REQUIRED`.
- Điều chỉnh kết quả đánh giá chỉ thực hiện tùy chỉnh tỷ trọng các nhóm tiêu chí áp dụng (tổng 100%) hoặc khôi phục tỷ trọng mặc định của JD trên điểm thành phần đã lưu; không thay đổi dữ liệu trích xuất gốc và không còn chức năng hiệu chỉnh độ tin cậy (`field_reviews`).
- Mở thông tin liên hệ yêu cầu quyền sở hữu, cờ đồng ý của ứng viên (`contact_consent`) và thao tác xác nhận rõ ràng của nhà tuyển dụng; hỗ trợ ẩn lại liên hệ (`hide-contact`). Toàn bộ nhật ký mở/ẩn liên hệ ghi chung vào `audit_events` và được bảo toàn ngay cả khi xóa hồ sơ ứng viên.
- Cơ sở dữ liệu gồm 9 bảng thực tế (`recruiters`, `password_reset_tokens`, `sessions`, `recruitment_round_groups`, `jobs`, `jd_versions`, `submissions`, `candidate_access_tokens`, `audit_events`); bảng `contact_reveal_audits` và `field_reviews` đã được gỡ bỏ.
- Thời gian và JSON lưu trong `TEXT`; cờ dùng `INTEGER`. `REF` trong ERD là tham chiếu logic do ứng dụng quản lý, chưa khai báo bằng `FOREIGN KEY`.
- Mô hình ngữ nghĩa chạy cục bộ khi phụ thuộc và trọng số mô hình đã sẵn sàng. Khi không khả dụng, dùng các tầng xác định còn lại.

## 5 Định dạng và xuất hình

Các file `.drawio` giữ khả năng chỉnh sửa (XML thuần không nén, font `Arial`, bảng màu học thuật, ký hiệu chuẩn BCE). File tuần tự có thể gồm nhiều trang; chọn đúng trang có mã UC trước khi xuất ảnh PNG độ phân giải cao vào `report/image/` và chèn vào Word kèm caption.
