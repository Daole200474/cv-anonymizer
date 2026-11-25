# Kiến trúc giải pháp

*(Giải thích các thuật ngữ kỹ thuật dùng trong tài liệu xem tại [Từ điển dữ liệu](./04-data-dictionary.md)).*

## Ranh giới hệ thống

Hệ thống hỗ trợ nhiều tài khoản nhà tuyển dụng độc lập (đăng ký qua `/recruiter/register`, hỗ trợ mã mời `REGISTRATION_INVITE_CODE` tùy chọn) với dữ liệu tin tuyển dụng và ứng viên cô lập theo từng tài khoản. Chưa có mô hình [đa tổ chức (Multi-tenant)](./04-data-dictionary.md) cho nhiều nhân sự tuyển dụng dùng chung trong một công ty và phân quyền quản trị nâng cao.

```text
Trình duyệt ứng viên
  → giao diện job/nộp CV công khai
  → API
      → mã hóa contact và tạo email hash
      → pipeline anonymize
      → pipeline extraction
      → scoring deterministic theo version JD
      → giao diện ứng viên và recruiter

Trình duyệt recruiter
  → giao diện recruiter có xác thực
  → API
      → job và version JD
      → application và evidence
      → ranking và reveal contact có audit
```

## Ranh giới xử lý

CV gốc đi vào vùng tiếp nhận riêng tư. Module anonymize tạo ra artifact duy nhất mà module extract được phép đọc. Extraction là một lần chạy pipeline, bên trong gồm đọc layout, tách section, chuẩn hóa bằng LLM khi được cấu hình và kiểm tra deterministic. Scoring chỉ đọc JSON hợp lệ.

```text
CV PDF/DOCX
  → kiểm tra file và phát hiện trùng
  → lưu CV gốc tạm thời
  → anonymize
  → CV đã che
  → extract một lần
  → CV JSON
  → chấm theo version JD
  → kết quả evidence và ranking
```

CV gốc bị xóa sau tối đa 14 ngày, kể cả khi xử lý lỗi. CV đã che, JSON trích xuất, kết quả chấm và audit record có chính sách lưu riêng.

## Ranh giới bảo mật

- Contact trực tiếp được mã hóa riêng ngoài dữ liệu application và scoring.
- Token nộp CV là chuỗi ngẫu nhiên, có hạn sử dụng và không chứa dữ liệu ứng viên.
- Session recruiter tối đa năm phiên, hết hạn sau tám giờ không hoạt động và dùng cookie bảo mật.
- Mọi thao tác nhạy cảm ghi session, user, IP, thời gian, đối tượng và kết quả.
- Không commit CV gốc, mapping, secret hoặc credential vào repository.

## Hạ tầng để sau

Hệ thống chạy bằng Docker Compose (PostgreSQL + S3 private trên AWS EC2 hoặc filesystem ở local) và đã tích hợp gửi email qua SMTP cho luồng đặt lại mật khẩu. Backup/restore tự động và SLA thời gian xử lý từng module là phần kiến trúc để sau, không được mô tả như đã hoàn thành.
