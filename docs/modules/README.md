# Tài liệu các module triển khai

Thư mục này chứa tài liệu chi tiết về thiết kế, kiến trúc và cách thức hoạt động của từng module trong hệ thống `cv-anonymizer`.

## Thứ tự tìm hiểu module

| Thứ tự | Tài liệu | Module | Vai trò chính |
|---|---|---|---|
| 01 | [01-anonymize.md](01-anonymize.md) | Anonymize | Nhận diện và che các thông tin định danh cá nhân (PII), khuôn mặt và metadata trên CV gốc. |
| 02 | [02-extract.md](02-extract.md) | Extract | Bóc tách cấu trúc và trích xuất thông tin năng lực, kinh nghiệm, học vấn từ CV đã che. |
| 03 | [03-scoring.md](03-scoring.md) | Scoring | Chấm điểm và so khớp năng lực ứng viên với yêu cầu công việc (JD) theo tiêu chí minh bạch. |
| 04 | [04-ui.md](04-ui.md) | UI & Dashboard | Giao diện nộp hồ sơ, quản trị tuyển dụng và bảng điều khiển đánh giá chất lượng. |

Mọi thay đổi liên quan đến API hoặc hợp đồng dữ liệu giữa các module cần tuân theo các tài liệu kiến trúc tại `../architecture/`.
