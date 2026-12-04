# Tài liệu các module triển khai

Thư mục này chứa tài liệu chi tiết về thiết kế, kiến trúc và cách thức hoạt động của từng module trong hệ thống `cv-anonymizer`.

## Thứ tự tìm hiểu module

| Thứ tự | Tài liệu | Module | Vai trò chính |
|---|---|---|---|
| 01 | [01-anonymize.md](01-anonymize.md) | Anonymize | Cách nhận diện, che thông tin định danh cá nhân (PII), khung ảnh chân dung và hậu kiểm fail-closed. |
| 02 | [02-extract.md](02-extract.md) | Extract | Quy trình 4 stage trích xuất CV đã ẩn danh (Phần A) và chính sách chuẩn hóa JD (Phần B). |
| 03 | [03-scoring.md](03-scoring.md) | Scoring | Cấu trúc mã nguồn, cơ chế so khớp 6 tiêu chí và công thức tính điểm tổng tất định. |
| 04 | [04-ui.md](04-ui.md) | UI | Kiến trúc giao diện nộp hồ sơ ứng viên, quản trị tuyển dụng, xác thực tài khoản và nhật ký kiểm toán. |

## Đánh giá module

- [Tiêu chí đánh giá khử nhận dạng CV](anonymize-evaluation.md): chia 346 CV thành development/test, bảng kiểm tra 31 cột và bốn chỉ số tổng hợp có AI local hỗ trợ.

## Thực nghiệm

- [Thực nghiệm so khớp CV và JD](scoring-evaluation.md): pilot QA/Tester, gán nhãn yêu cầu, Precision/Recall/F1/MAE và đối chiếu rules với hybrid.

Mọi thay đổi liên quan đến API hoặc hợp đồng dữ liệu giữa các module cần tuân theo các tài liệu kiến trúc tại `../architecture/`.
