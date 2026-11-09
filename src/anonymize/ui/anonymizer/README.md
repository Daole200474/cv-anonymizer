# Internal Anonymizer UI

## Mục đích

Thư mục này chứa giao diện nội bộ để upload CV, chọn chính sách che, theo dõi job, xem trước PDF đã che và quản lý dữ liệu trên server công ty. Giao diện được FastAPI phục vụ; không mở trực tiếp bằng `file://`.

## Chạy local lần đầu

Chạy từ repository root trên Windows PowerShell:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr,server]"
```

## Chạy các lần sau

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
.\.venv\Scripts\Activate.ps1
uvicorn cv_privacy_processor.api:app --host 127.0.0.1 --port 8000
```

Mở:

- `http://127.0.0.1:8000/` — upload và che CV.
- `http://127.0.0.1:8000/storage.html` — xem job, xóa dữ liệu và đẩy PDF đã che lên AWS.
- `http://127.0.0.1:8000/docs` — Swagger API.

## Chạy trên server công ty

```bash
cd ~/cv-anonymizer
git checkout main
git pull --ff-only origin main
docker compose -f deploy/compose/docker-compose.yml up -d --build api
```

Kiểm tra:

```bash
docker compose -f deploy/compose/docker-compose.yml ps
curl http://127.0.0.1:8000/health
```

Mở giao diện bằng địa chỉ nội bộ của server, ví dụ `http://192.168.1.185:8000/`.

## Luồng sử dụng

1. Upload một hoặc nhiều CV tổng hợp.
2. Chọn các trường cần che và bấm **Bắt đầu che**.
3. Mở **Quản lý job và dữ liệu trên server** để xem file gốc, PDF đã che, ZIP và mapping.
   - Bấm **Mở CV gốc** để xem CV chưa che ở khung bên trái. Với DOCX, server chuyển tạm sang PDF để browser hiển thị nội tuyến, rồi xóa bản preview tạm sau khi gửi xong.
   - Bấm **Xem PDF** tương ứng để mở PDF đã che ở khung bên phải và so sánh trực tiếp.
   - Hai khung preview chỉ hiển thị trong trang quản lý nội bộ; không tạo bản sao mới trên server.
4. Chỉ khi job ở trạng thái `DONE` mới dùng **Đẩy lên AWS**.

CV gốc, mapping và file runtime không được commit lên GitHub. Chỉ PDF đã che mới được phép đẩy sang viewer AWS.

## Cấu trúc file

- `index.html` — màn hình upload và bắt đầu anonymize.
- `storage.html` — màn hình quản lý job, xóa dữ liệu và push PDF đã che.

Viewer AWS nằm riêng tại [`../viewer/README.md`](../viewer/README.md).
