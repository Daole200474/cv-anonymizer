# `src/anonymize/ui/viewer`

## 1. What does this directory do? / Thư mục này làm gì?

This is an authenticated viewer for job packages pushed from the company server. It groups anonymized PDFs with optional JD and optional score attachments. It never receives raw CVs, mapping files or upload requests.

Đây là viewer có đăng nhập để xem job gồm PDF đã che, JD và file score được phép chuyển. Viewer chạy trên AWS và không nhận CV gốc, mapping hoặc yêu cầu upload.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- `app.py` — FastAPI routes, authentication, safe PDF serving/deletion and health check / route FastAPI, đăng nhập, phục vụ/xóa PDF an toàn và health check.
- `templates/` — login, list and inline PDF detail pages / các trang đăng nhập, danh sách và xem PDF.
- `static/` — viewer stylesheet / stylesheet của viewer.
- `tests/` — synthetic security and route tests / test route và bảo mật bằng dữ liệu tổng hợp.
- `Dockerfile` and `requirements.txt` — standalone viewer container / container và dependency độc lập.

## 3. How do I use it? / Sử dụng như thế nào?

### Local first run / Chạy local lần đầu

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize\ui\viewer
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Set local-only configuration before starting. Do not commit these values:

```powershell
$env:VIEWER_DATA_DIR = "C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\data\test-viewer"
$env:VIEWER_USERNAME = "dao"
$env:VIEWER_PASSWORD_HASH = "<bcrypt-hash>"
$env:VIEWER_SESSION_SECRET = "<random-long-secret>"
$env:VIEWER_COOKIE_SECURE = "false" # change to true after HTTPS is enabled
```

Run the viewer:

```powershell
uvicorn app:app --reload --host 127.0.0.1 --port 8002
```

Open `http://127.0.0.1:8002/`. The empty directory message is a valid state. Copy only a synthetic anonymized PDF into `VIEWER_DATA_DIR` for local testing.

### AWS Docker deployment / Chạy Docker trên AWS

Keep the data outside the repository and mount only the anonymized directory. The viewer needs read-write access because the authenticated operator can delete individual anonymized PDFs:

```yaml
services:
  viewer:
    build:
      context: src/anonymize/ui/viewer
    env_file: .env
    environment:
      VIEWER_DATA_DIR: /data/anonymized
    volumes:
      - /home/ec2-user/data/anonymized:/data/anonymized:rw
    ports:
      - "8002:8002"
```

The AWS viewer has no upload, anonymize, scoring or raw-CV route. It reads only completed job manifests plus allowed anonymized-CV, JD and score attachments. An authenticated operator may permanently delete one transferred candidate package, or one entire job package. Candidate deletion removes its anonymized CV and candidate-only score files and updates the manifest. Job deletion removes the complete package, including every transferred CV, JD, score attachment and manifest. A minimal audit record retains only opaque job/candidate IDs. Keep port 8002 restricted to the operator's IP until HTTPS/Nginx is configured.

AWS viewer không có route upload, anonymize, scoring hoặc xem CV gốc; chỉ có thể xóa từng PDF đã che sau khi đăng nhập. Chỉ mở port 8002 cho IP của người vận hành cho đến khi cấu hình HTTPS/Nginx.
