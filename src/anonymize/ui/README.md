# Internal CV anonymizer UI

Thư mục này chứa giao diện HTML/CSS/JavaScript dùng cho **boss-test flow**:
người vận hành tải CV lên, chọn policy che thông tin, kiểm tra PDF đã che và
tải kết quả xuống. Đây **không phải** giao diện tuyển dụng, ứng viên, JD hoặc
chấm điểm ứng viên.

## Thành phần trong thư mục

- `index.html`: toàn bộ giao diện và logic gọi API.
- `README.md`: hướng dẫn phạm vi, cách chạy và vận hành UI.

FastAPI phục vụ `index.html` tại `/`. UI và API dùng cùng một origin nên không
cần cấu hình CORS khi chạy theo hướng dẫn bên dưới.

## Chức năng hiện có

- Tải lên một hoặc nhiều file PDF/DOCX trong cùng một đợt che CV.
- Chọn policy cho: tên trường, tên công ty, ngày sinh và giới tính.
- Hiển thị trạng thái từng đợt và từng file; file lỗi được đánh dấu để kiểm tra.
- Xem nhanh **một PDF đã che tại một thời điểm**. Bấm “Xem nhanh” ở file khác
  sẽ thay nội dung đang xem.
- Tải toàn bộ file đã che hoặc chỉ các file được chọn dưới dạng ZIP. ZIP có
  kèm `anonymize-mapping.csv` để đối chiếu tên file/output.
- Xóa một đợt xử lý thông qua API.

Giới hạn hiện tại của API là tối đa **1.000 file/đợt**, mỗi file tối đa 20 MB và
tổng một đợt tối đa 1 GB. Đây là giới hạn bảo vệ server, không phải khuyến nghị
đưa 1.000 CV thật vào một lần khi đang test.

## Chạy local không dùng Docker

Chạy các lệnh sau từ thư mục `src/anonymize`:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr,server]"
python -m uvicorn cv_privacy_processor.api:app --reload --host 127.0.0.1 --port 8000
```

Mở UI tại `http://127.0.0.1:8000/`, Swagger tại `/docs`, ReDoc tại `/redoc`.
Kiểm tra API bằng `curl http://127.0.0.1:8000/health`.

Khi không đặt `MINIO_ENDPOINT`, dữ liệu runtime được lưu ở thư mục local theo
`CV_ANONYMIZER_RUNTIME_DIR`, phù hợp để phát triển và test nhanh.

## Chạy bằng Docker Compose trên server

Chạy từ repository root:

```bash
cd ~/cv-anonymizer
cp .env.example .env
# sửa .env, đặc biệt MINIO_ROOT_USER và MINIO_ROOT_PASSWORD
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
```

Trên PowerShell, lệnh sao chép tương đương là `Copy-Item .env.example .env`.
Sau khi container chạy, mở `http://<server-ip>:8000/`; Swagger ở
`http://<server-ip>:8000/docs`.

```bash
docker compose logs -f api       # log API
docker compose logs -f storage   # log RustFS
docker compose down              # dừng, giữ lại volume dữ liệu
```

`docker compose down -v` sẽ xóa cả volume `api_runtime` và `minio_data`; chỉ
dùng khi cố ý xóa toàn bộ dữ liệu test. Sau khi code mới được merge vào `main`:

```bash
git checkout main
git pull --ff-only origin main
docker compose up -d --build
```

## Lưu trữ và bảo mật dữ liệu

- CV gốc, PDF đã che, job metadata và mapping được lưu trên server trong
  runtime; đóng trình duyệt **không tự xóa** chúng.
- Docker Compose dùng RustFS (S3-compatible) với hai bucket mặc định `cv-raw`
  và `cv-anonymized`. Cổng storage `9000/9001` chỉ bind vào `127.0.0.1`; chỉ
  API công khai cổng 8000.
- Không commit CV thật, PII, `data/private/`, file mapping, `.env`, token hoặc
  key lên GitHub. Dùng dữ liệu synthetic khi test.
- UI không có nút tải CV gốc và không hiển thị nội dung mapping; mapping chỉ đi
  kèm ZIP tải xuống cho người vận hành.

## API mà UI sử dụng

| Method | Endpoint | Mục đích |
|---|---|---|
| `GET` | `/health` | Kiểm tra API còn hoạt động |
| `POST` | `/jobs` | Tạo đợt che CV và upload file |
| `GET` | `/jobs/{job_id}` | Lấy trạng thái và danh sách file của đợt |
| `GET` | `/jobs/{job_id}/files` | Lấy riêng danh sách file |
| `GET` | `/jobs/{job_id}/download` | Tải ZIP toàn bộ file đã che + mapping |
| `POST` | `/jobs/{job_id}/download` | Tải ZIP các file được chọn + mapping |
| `GET` | `/jobs/{job_id}/download/{file_id}` | Tải một PDF để preview |
| `DELETE` | `/jobs/{job_id}` | Xóa đợt và các file runtime liên quan |

Chi tiết request/response và nút “Try it out” có trong Swagger tại `/docs`.

## Xử lý sự cố nhanh

- Trang `/` trả `404`: chạy `docker compose build --no-cache api` rồi
  `docker compose up -d` để build lại image có chứa `ui/`.
- Không upload được file: kiểm tra `docker compose logs api`, dung lượng file,
  giới hạn số file và policy đã chọn.
- Không kết nối được storage: kiểm tra `.env`, `docker compose ps` và log RustFS.
- Không truy cập trực tiếp `/runtime/...` từ trình duyệt; dùng nút tải trên UI
  hoặc endpoint download của API.
