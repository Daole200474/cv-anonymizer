# src/anonymize/ui

## 1. What does this directory do? / Thư mục này làm gì?

This directory contains the internal anonymizer upload/review UI served by the anonymizer API; it is not the recruiter UI.

Thư mục này chứa UI upload/review anonymizer nội bộ do API anonymizer phục vụ; đây không phải recruiter UI.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [index.html](index.html) — upload, policy, preview, download, and link to storage management / upload, policy, preview, download và liên kết quản lý dữ liệu.
- [storage.html](storage.html) — internal job/storage management page; it can view and delete raw or anonymized files / trang quản lý job nội bộ, xem và xóa file gốc hoặc file đã che.

## 3. How do I use it? / Sử dụng như thế nào?

### Recommended: run the UI with the API / Khuyến nghị: chạy UI cùng API

The HTML file calls the anonymizer API, so opening it directly with `file://` will only show the static layout; upload, anonymization, preview, and download will not work. Start the API first:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
.\.venv\Scripts\Activate.ps1
uvicorn cv_privacy_processor.api:app --host 127.0.0.1 --port 8000
```

In another PowerShell window, open the UI:

```powershell
Start-Process "http://127.0.0.1:8000/"
```

Open the storage management page from the header link or directly:

```powershell
Start-Process "http://127.0.0.1:8000/storage.html"
```

The storage page calls `/storage/jobs` to list jobs. It provides separate actions for deleting raw inputs, anonymized outputs, or the complete job. The **Đẩy lên Drive** button is intentionally disabled until Google Drive integration is implemented.

Keep the API window running while using the page. Stop it with `Ctrl+C` when finished. The API serves [`index.html`](index.html) and [`storage.html`](storage.html) and keeps runtime files under `data/private/`. The storage page can open raw CVs, so keep this API on the internal network only.

### Open the HTML file only / Chỉ mở file HTML

For a visual-only check, run:

```powershell
Start-Process "C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize\ui\index.html"
```

This mode does not connect to the API and is not suitable for uploading or anonymizing CVs.

Chạy API anonymizer theo [README src/anonymize](../README.md), sau đó mở `http://127.0.0.1:8000/`. Trang quản lý dữ liệu là trang nội bộ; không public port này ra Internet vì nó có thể mở và xóa CV gốc.
