# Data

## 1. What does this directory do? / Thư mục này làm gì?

This directory defines where project inputs, generated outputs, and safe shared samples live. Real candidate data is local-only and ignored by Git.

Thư mục này quy định nơi chứa input, output sinh ra và sample an toàn. Dữ liệu ứng viên thật chỉ ở local và bị Git bỏ qua.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- `private/` — local-only CVs, outputs, reviews, and mappings; its safety README is local-only because Git ignores this path / CV, output, review, mapping local-only; README an toàn chỉ tồn tại local vì Git ignore đường dẫn này.

## 3. How do I use it? / Sử dụng như thế nào?

Place local input under `data/private/raw/`; run the module command from [src/anonymize/README.md](../src/anonymize/README.md). Never commit or share `data/private/`; delete local runtime data after the test according to the retention policy.

Đặt input local vào `data/private/raw/`; chạy lệnh trong [README anonymize](../src/anonymize/README.md). Không commit hoặc chia sẻ `data/private/`; xóa dữ liệu runtime local sau test theo chính sách lưu trữ.
