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

Trước khi deploy, file `.env` chỉ có trên server phải giữ hai đường dẫn SSH dùng để đẩy PDF đã che sang AWS. Không commit key, `known_hosts` hoặc `.env` vào Git:

```dotenv
PUSH_SSH_KEY_FILE=/duong-dan-tren-server/company-push-key
PUSH_SSH_KNOWN_HOSTS_FILE=/duong-dan-tren-server/company-known_hosts
```

Lệnh dưới đây cập nhật source từ GitLab `main`, sau đó chỉ rebuild/restart API. Không dùng `docker compose down -v` vì có thể xóa volume runtime.

```bash
cd ~/cv-anonymizer
git pull --ff-only origin main

sudo docker compose \
  --env-file .env \
  -f deploy/compose/docker-compose.anonymizer.yml \
  -f deploy/compose/docker-compose.anonymizer.local.yml \
  up -d --build --force-recreate --no-deps api
```

Kiểm tra:

```bash
sudo docker compose \
  --env-file .env \
  -f deploy/compose/docker-compose.anonymizer.yml \
  -f deploy/compose/docker-compose.anonymizer.local.yml \
  ps api

curl -I http://127.0.0.1:8000/storage.html
```

Mở giao diện bằng địa chỉ nội bộ của server, ví dụ `http://192.168.1.185:8000/`.

## Luồng sử dụng

1. Upload một hoặc nhiều CV tổng hợp.
2. Chọn các trường cần che và bấm **Bắt đầu che**.
3. Mở **Quản lý job và dữ liệu trên server** để xem file gốc, PDF đã che, ZIP và mapping.
   - Bấm **Mở CV gốc** để xem CV chưa che ở khung bên trái. Với DOCX, server chuyển tạm sang PDF để browser hiển thị nội tuyến, rồi xóa bản preview tạm sau khi gửi xong.
   - Bấm **Xem PDF** tương ứng để mở PDF đã che ở khung bên phải và so sánh trực tiếp.
   - Hai khung preview chỉ hiển thị trong trang quản lý nội bộ; không tạo bản sao mới trên server.
4. Khi xử lý đã kết thúc và có ít nhất một PDF đã che, dùng **Đẩy lên AWS**. File lỗi được đánh dấu riêng và không được chuyển; nếu có CV trùng, giao diện yêu cầu đối chiếu trước khi quyết định chuyển.

CV gốc, mapping và file runtime không được commit lên GitHub. Chỉ PDF đã che mới được phép đẩy sang viewer AWS.

## Cấu trúc file

- `index.html` — màn hình upload và bắt đầu anonymize.
- `storage.html` — màn hình quản lý job, xóa dữ liệu và push PDF đã che.

Viewer AWS nằm riêng tại [`../viewer/README.md`](../viewer/README.md).
