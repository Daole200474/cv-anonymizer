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

- [Thực nghiệm so khớp CV và JD](scoring-evaluation.md): quy trình gán nhãn và khảo sát 330 cặp; chọn mặc định 0,70 sau thử chín ngưỡng 0,50–0,90, cấu hình 5 tầng đạt Precision 90,77%, Recall 76,22%, F1 82,86% theo rubric tham chiếu tự động.
- [Alias có bằng chứng](alias-evidence.md): lựa chọn nguồn ESCO/ISTQB/tài liệu hãng, phân loại quan hệ, 33 cặp kiểm tra và giới hạn kết quả development.
- [Hiệu chỉnh ngưỡng semantic](semantic-threshold-study.md): sweep MiniLM, chia nhóm development/holdout, tác động của guard và bằng chứng giới hạn ngưỡng áp dụng.
- [Mở rộng dữ liệu xác nhận ngưỡng](threshold-validation-plan.md): gói local 90 CV/60 JD, chia tách CV/JD, nhãn độc lập và đánh giá bất định.
- [Pilot Gemini giới hạn 15 CV](gemini-threshold-pilot.md): 204 nhãn đề xuất, giới hạn 20 request, cache và những giới hạn chưa cho phép chốt ngưỡng production.

Mọi thay đổi liên quan đến API hoặc hợp đồng dữ liệu giữa các module cần tuân theo các tài liệu kiến trúc tại `../architecture/`.
