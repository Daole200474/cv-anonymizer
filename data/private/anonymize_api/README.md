# data/private/api

## 1. What does this directory do? / Thư mục này làm gì?

It stores local runtime state for the API job and storage flow.

Thư mục này lưu trạng thái runtime local cho job API và luồng storage.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- API job metadata, raw uploads, anonymized outputs, and mappings / metadata job API, upload gốc, output đã che và mapping.

## 3. How do I use it? / Sử dụng như thế nào?

Inspect or delete jobs through the API/operator workflow; never commit or expose this directory directly over HTTP.

Kiểm tra hoặc xóa job qua API/quy trình vận hành; không commit hoặc expose trực tiếp thư mục này qua HTTP.
