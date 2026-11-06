# Data

## 1. What does this directory do? / Thư mục này làm gì?

This directory defines where project inputs, generated outputs, and safe shared samples live. Real candidate data is local-only and ignored by Git.

Thư mục này quy định nơi chứa input, output sinh ra và sample an toàn. Dữ liệu ứng viên thật chỉ ở local và bị Git bỏ qua.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- `private/` — local-only CVs, JDs, outputs, reviews, scoring results, and mappings; its safety README is local-only because Git ignores this path / CV, JD, output, review, scoring và mapping local-only.
- `samples/` — committed synthetic fixtures used for repeatable evaluation; never place real candidate data here / fixture synthetic dùng để đánh giá có thể lặp lại; tuyệt đối không đặt dữ liệu ứng viên thật tại đây.

## 3. How do I use it? / Sử dụng như thế nào?

Place local CV input under `data/private/cv/raw/` and JD source files under `data/private/jd/raw/`; run the module command from [src/anonymize/README.md](../src/anonymize/README.md). Never commit or share `data/private/`; delete local runtime data after the test according to the retention policy.

Đặt CV input vào `data/private/cv/raw/`, JD gốc vào `data/private/jd/raw/`; chạy lệnh trong [README anonymize](../src/anonymize/README.md). Không commit hoặc chia sẻ `data/private/`; xóa dữ liệu runtime local sau test theo chính sách lưu trữ.
