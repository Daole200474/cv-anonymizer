# Tài liệu yêu cầu nghiệp vụ

*(Giải thích các thuật ngữ kỹ thuật và từ viết tắt xem tại [Từ điển dữ liệu](../architecture/04-data-dictionary.md)).*

## Mục đích

Xây dựng hệ thống tuyển dụng ưu tiên bảo vệ quyền riêng tư cho một công ty. Hệ thống giảm công sức xem CV và hiển thị rõ bằng chứng dùng để so sánh CV với JD. Hệ thống không tự quyết định tuyển hay loại ứng viên.

## Người dùng

- **Ứng viên:** xem job đang mở, nộp CV PDF/DOCX và chỉ xem kết quả của chính mình.
- **Nhà tuyển dụng:** tạo và quản lý job, xem bằng chứng từ CV đã che, xem xếp hạng trong cùng một job và yêu cầu xem thông tin liên hệ sau khi shortlist.
- **Hệ thống:** che thông tin, trích xuất, chấm điểm, lưu kết quả và ghi nhật ký audit.

## Phạm vi

### Trong phạm vi

- Quản lý tài khoản nhà tuyển dụng: đăng ký tài khoản (hỗ trợ mã mời `REGISTRATION_INVITE_CODE` tùy chọn), đăng nhập bằng tên đăng nhập hoặc email, đổi mật khẩu, đặt lại mật khẩu qua email SMTP và xem nhật ký hoạt động bảo mật.
- Nhập trực tiếp nội dung mô tả công việc (JD) dạng văn bản tự do; hệ thống tự động chuẩn hóa về schema 6 tiêu chí chấm điểm (`experience`, `skills`, `tools`, `education`, `certifications`, `languages`).
- Trang tuyển dụng công khai và link nộp CV riêng.
- Kiểm tra file PDF/DOCX, che thông tin, trích xuất, chấm điểm deterministic và xếp hạng.
- Ứng viên xem kết quả của mình; nhà tuyển dụng xem bằng chứng.
- Chỉ hiện thông tin liên hệ sau thao tác của nhà tuyển dụng và có audit log.
- Mỗi CV tối đa 10 MB, mỗi JD tối đa 100 CV.

### Chưa làm trong MVP

- Quản lý không gian làm việc nhóm theo tổ chức (multi-tenant cho nhiều HR dùng chung trong một công ty) và phân quyền quản trị nâng cao.
- Fine-tuning, tự động quyết định tuyển hoặc tự động loại ứng viên.
- Tự động backup/restore và SLA thời gian xử lý. Các phần này để giai đoạn sau.

## Kết quả mong muốn

- Giảm thời gian xem CV thủ công.
- Bảo vệ thông tin định danh trong giai đoạn đánh giá ban đầu.
- Giải thích được điểm số bằng bằng chứng, thông tin thiếu và mức độ không chắc chắn.
- Theo dõi được mỗi yêu cầu đã được thiết kế, triển khai và kiểm thử hay chưa.
