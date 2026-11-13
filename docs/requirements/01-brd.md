# Tài liệu yêu cầu nghiệp vụ

## Mục đích

Xây dựng hệ thống tuyển dụng ưu tiên bảo vệ quyền riêng tư cho một công ty. Hệ thống giảm công sức xem CV và hiển thị rõ bằng chứng dùng để so sánh CV với JD. Hệ thống không tự quyết định tuyển hay loại ứng viên.

## Người dùng

- **Ứng viên:** xem job đang mở, nộp CV PDF/DOCX và chỉ xem kết quả của chính mình.
- **Nhà tuyển dụng:** tạo và quản lý job, xem bằng chứng từ CV đã che, xem xếp hạng trong cùng một job và yêu cầu xem thông tin liên hệ sau khi shortlist.
- **Hệ thống:** che thông tin, trích xuất, chấm điểm, lưu kết quả và ghi nhật ký audit.

## Phạm vi

### Trong phạm vi

- Một công ty và một tài khoản nhà tuyển dụng được cấu hình sẵn.
- Nhập JD bằng form hoặc bằng văn bản TXT/Markdown/JSON.
- Trang tuyển dụng công khai và link nộp CV riêng.
- Kiểm tra file PDF/DOCX, che thông tin, trích xuất, chấm điểm deterministic và xếp hạng.
- Ứng viên xem kết quả của mình; nhà tuyển dụng xem bằng chứng.
- Chỉ hiện thông tin liên hệ sau thao tác của nhà tuyển dụng và có audit log.
- Mỗi CV tối đa 10 MB, mỗi JD tối đa 100 CV.

### Chưa làm trong MVP

- Nhiều công ty, đăng ký nhà tuyển dụng công khai và phân quyền quản trị nâng cao.
- Fine-tuning, tự động quyết định tuyển hoặc tự động loại ứng viên.
- Tích hợp email, tự động backup/restore và SLA thời gian xử lý. Các phần này để giai đoạn sau.

## Kết quả mong muốn

- Giảm thời gian xem CV thủ công.
- Bảo vệ thông tin định danh trong giai đoạn đánh giá ban đầu.
- Giải thích được điểm số bằng bằng chứng, thông tin thiếu và mức độ không chắc chắn.
- Theo dõi được mỗi yêu cầu đã được thiết kế, triển khai và kiểm thử hay chưa.
