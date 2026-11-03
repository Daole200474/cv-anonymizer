# docs

## 1. What does this directory do? / Thư mục này làm gì?

This directory is the map for project documentation. It answers what the docs contain, where each topic lives, and which document to read first.

Thư mục này chứa tài liệu dùng chung về kiến trúc, pipeline, chính sách, prompt nghiên cứu và yêu cầu boss-test.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [architecture.md](architecture.md) — system architecture and deployment boundary / kiến trúc hệ thống.
- [pipeline.md](pipeline.md) — short end-to-end flow / luồng tổng thể ngắn gọn.
- [project-plan.md](project-plan.md) — deadline, milestones, scope, and completion criteria / kế hoạch, mốc và tiêu chí hoàn thành.
- [project-plan-vi.md](project-plan-vi.md) — Vietnamese delivery plan / bản kế hoạch tiếng Việt.
- [modules/](modules/) — one guide per module / hướng dẫn từng module.
- [decisions/](decisions/) — ADRs; only `accepted` decisions are effective / quyết định kiến trúc.
- [reports/](reports/) — dated QA and benchmark results / báo cáo theo ngày.
- [reports/semantic-matching-comparison.md](reports/semantic-matching-comparison.md) — comparison of methods for anonymize, extract and scoring / nghiên cứu so sánh phương pháp cho ba module.
- [prompts/](prompts/) — reusable prompts for AI implementers / prompt dùng giao việc cho AI.
- [`report/papers/`](../report/papers/README.md) — literature metadata and module research notes / tài liệu tham khảo.

Literature metadata is organized separately in [`report/papers/`](../report/papers/), with four module folders and one shared `references.xlsx` workbook.

## 3. How do I use it? / Sử dụng như thế nào?

Start with `architecture.md` and `pipeline.md`, then open the module guide for the code you will change. Read `decisions/` before changing cross-module behavior, the method-comparison report for research evidence, and `reports/` for measured results. Documentation changes use a branch and PR; do not put CVs, secrets, or generated outputs here.

Bắt đầu từ bản đồ này rồi mở README của nhóm liên quan. Mọi thay đổi tài liệu phải qua branch và PR; không đặt CV, secret hoặc output sinh ra vào đây.
