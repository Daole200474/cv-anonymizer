# Bản đồ tài liệu

## 1. Thư mục này làm gì?

Thư mục này là bản đồ tài liệu của dự án. `requirements/` và `architecture/` là nguồn chính cho định nghĩa hệ thống đã chốt.

Thư mục này chứa tài liệu về yêu cầu, kiến trúc, pipeline, module, nghiên cứu, báo cáo và prompt giao việc.

## 2. Thư mục này chứa những gì?

- [requirements/](requirements/) — business, system and business-rule requirements / yêu cầu nghiệp vụ và hệ thống.
- [architecture/](architecture/) — solution architecture, API contract, data model and ADRs / thiết kế kỹ thuật.
- [architecture/04-data-dictionary.md](architecture/04-data-dictionary.md) — shared terminology and data definitions / thuật ngữ và định nghĩa dữ liệu dùng chung.
- [architecture/adr/](architecture/adr/) — accepted technical decisions / quyết định kỹ thuật đã chốt.
- [modules/](modules/) — implementation guide for each module / hướng dẫn từng module.
- [prompts/](prompts/) — reusable prompts for AI implementers / prompt dùng giao việc cho AI.
- [`report/papers/`](../report/papers/README.md) — literature metadata and module research notes / tài liệu tham khảo.

Literature metadata is organized separately in [`report/papers/`](../report/papers/), with four module folders and one shared `references.xlsx` workbook.

## 3. Sử dụng như thế nào?

Đọc `requirements/01-brd.md` trước, sau đó đọc `requirements/02-srs.md` và `requirements/03-business-rules.md`. Dùng `architecture/01-solution-architecture.md` để hiểu ranh giới hệ thống, `architecture/02-api-spec.md` để hiểu API và `architecture/03-data-model.md` để hiểu dữ liệu lưu trữ. Đọc các ADR đã accepted trước khi đổi hành vi liên module, rồi mở tài liệu của module liên quan. Không đặt CV, secret hoặc output sinh ra vào đây.

Bắt đầu từ file này, sau đó mở README của nhóm liên quan. Mọi thay đổi tài liệu phải qua branch và PR; không đặt CV, secret hoặc output sinh ra vào đây.
