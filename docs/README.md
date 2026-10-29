# docs

## 1. What does this directory do? / Thư mục này làm gì?

This directory is the map for project documentation. It answers what the docs contain, where each topic lives, and which document to read first.

Thư mục này chứa tài liệu dùng chung về kiến trúc, pipeline, chính sách, prompt nghiên cứu và yêu cầu boss-test.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [architecture.md](architecture.md) — system architecture and deployment boundary / kiến trúc hệ thống.
- [pipeline.md](pipeline.md) — short end-to-end flow / luồng tổng thể ngắn gọn.
- [modules/](modules/) — one guide per module / hướng dẫn từng module.
- [decisions/](decisions/) — ADRs; only `accepted` decisions are effective / quyết định kiến trúc.
- [research/](research/) — research beyond papers / nghiên cứu rộng hơn paper.
- [reports/](reports/) — dated QA and benchmark results / báo cáo theo ngày.
- [prompts/](prompts/) — reusable prompts for AI implementers / prompt dùng giao việc cho AI.
- [boss-test/](boss-test/README.md) — boss-test documents / tài liệu boss-test.

## 3. How do I use it? / Sử dụng như thế nào?

Start with `architecture.md` and `pipeline.md`, then open the module guide for the code you will change. Read `decisions/` before changing cross-module behavior, `research/` for evidence, and `reports/` for measured results. Documentation changes use a branch and PR; do not put CVs, secrets, or generated outputs here.

Bắt đầu từ bản đồ này rồi mở README của nhóm liên quan. Mọi thay đổi tài liệu phải qua branch và PR; không đặt CV, secret hoặc output sinh ra vào đây.
