# Deploy

Thư mục này chứa toàn bộ cấu hình phục vụ việc triển khai (deployment) và môi trường chạy container cho dự án.

## Cấu trúc thư mục

- `compose/`: Các file Docker Compose:
  - `docker-compose.yml`: Recruiter UI; chỉ gồm PostgreSQL và web. Production lưu artifact ở S3.
  - `docker-compose.local.yml`: Override local của Recruiter UI; vẫn dùng PostgreSQL nhưng lưu file ở filesystem.
  - `docker-compose.aws.yml`: Override AWS EC2; dùng PostgreSQL, S3 private và IAM role của EC2. Chỉ dùng `.env.aws` local trên server với quyền file hạn chế.
  - `docker-compose.anonymizer.yml`: Stack nội bộ che CV gồm API và RustFS; không dùng cho Recruiter UI hoặc AWS.
  - `docker-compose.anonymizer.local.yml`: Secret local cho stack anonymizer nội bộ.
  - `docker-compose.viewer.yml`: Khởi chạy giao diện PDF Viewer tách biệt (service `viewer` trên port `8002`, không xung đột với service `web` trên port `8001`).
- `nginx/`: File cấu hình Reverse Proxy và HTTPS (Certbot) cho domain triển khai.

## Phân tách file cấu hình bí mật

- `.env` là file local bị Git ignore, dùng cho stack anonymizer nội bộ và PDF Viewer. Không dùng file này để chạy Recruiter UI trên EC2.
- `.env.aws` là file chỉ có trên EC2, bị Git ignore và chỉ dùng cho Recruiter UI cùng PostgreSQL/S3. Workflow deploy production luôn truyền file này bằng `--env-file .env.aws`.

Không truyền đồng thời hai file vào cùng một lệnh Docker Compose: mỗi stack chỉ dùng file cấu hình của chính nó.

## Cách chạy thông dụng

The Recruiter UI stores structured data in PostgreSQL and CV artifacts in a
private S3 bucket on AWS; its local Compose override uses PostgreSQL with
filesystem storage. RustFS belongs only to the separately-invoked internal
anonymizer stack and is never started by Recruiter UI commands.

The anonymization workspace is available on port `8000`; the recruiter UI is available on port `8001`. The recruiter UI Compose service is
bound to `127.0.0.1` by default. Do not expose these ports directly to the
public Internet; use an authenticated reverse proxy or VPN.

Chạy local với file `.env`:

```bash
docker compose --env-file .env \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.local.yml up -d
```

Chạy trên AWS EC2:

```bash
docker compose --env-file .env.aws \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.aws.yml up -d --build
```

File `.env.aws` chỉ nằm trên EC2, không được commit. Nó cần có
`POSTGRES_PASSWORD`, `CONTACT_ENCRYPTION_KEY`, `S3_BUCKET`, `AWS_REGION` và
`LLM_API_KEYS` (hoặc tên key Gemini tương thích). Tùy chọn thêm `APP_BASE_URL`
và nhóm `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`,
`SMTP_USE_TLS` cho chức năng Quên mật khẩu, cùng `REGISTRATION_INVITE_CODE` để
giới hạn quyền đăng ký. Tài khoản nhà tuyển dụng được tạo từ trang
`/recruiter/register`, không cần khai báo `RECRUITER_USERNAME` hay
`RECRUITER_PASSWORD` trong file này. AWS access key không được đặt trong file
này: EC2 instance role lấy temporary credentials để truy cập S3.

## So khớp ngữ nghĩa trên AWS

Image UI cài FastEmbed 0.7.4 và tải sẵn mô hình
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` trong lúc build.
Khi chạy, mô hình chỉ đọc cache trong image, suy luận trên CPU, không gửi nội
dung CV/JD ra dịch vụ nhúng. Gemini vẫn phục vụ trích xuất CV và chuẩn hóa JD.

AWS bắt buộc tầng ngữ nghĩa sẵn sàng bằng `SCORING_REQUIRE_SEMANTIC=1`.
Nếu mô hình không nạp/chạy được, ứng dụng dừng khởi động; không âm thầm giảm
xuống bốn tầng. Khi khởi động thành công, log có dòng `Semantic matching ready`.
Ngưỡng mặc định là 0,50 để test thủ công sau pilot local; chưa phải ngưỡng tối ưu
đã được xác nhận độc lập. Cấu hình ngưỡng hoặc tắt ngữ nghĩa riêng trong JD vẫn
có hiệu lực. Khởi động lại backend (build lại image nếu dùng Docker) và chạy lại
scoring để áp dụng; kết quả đã lưu không tự thay đổi.

Container dùng một luồng ONNX, batch 8, cache tối đa 1.024 vector và một worker
Uvicorn. Kiểm tra image Linux không có mạng, giới hạn 1 CPU: nạp mô hình đạt
đỉnh khoảng 658 MiB RAM; kiểm tra 80 cặp tổng hợp và khởi động ứng dụng đạt
khoảng 709 MiB. Giới hạn container 768 MiB chạy thành công; giới hạn 512 MiB
bị OOM khi nạp mô hình. Đây là phép đo trong môi trường kiểm tra, chưa phải
kết quả đo trên EC2 hay bảo đảm cho tải đồng thời thực tế.

Với EC2 t3.micro 1 GB đang chạy cả PostgreSQL, khuyến nghị nâng RAM lên ít
nhất 2 GB trước khi bật cấu hình này và kiểm tra `docker stats` sau deploy.
Không tăng số worker trên máy nhỏ vì mỗi tiến trình nạp một bản mô hình.

Build lần đầu cần mạng để tải thư viện và trọng số công khai, có thể mất vài phút.
Trọng số nằm ngoài volume dữ liệu ứng viên nên rebuild/restart không sửa hồ sơ.
Để triển khai lại sau khi mã đã được đưa lên Git, dùng quy trình bên dưới hoặc
workflow GitHub Actions hiện có. Việc bật tầng 5 áp dụng cho các lần chấm mới;
điểm đã lưu không tự thay đổi. Muốn đánh giá lại hồ sơ cũ, thực hiện xử lý lại
theo chức năng của ứng dụng.

## Quy trình triển khai thủ công lên AWS EC2 qua SSH

Quy trình chuẩn từng bước khi người quản trị hoặc nhóm phát triển deploy phiên bản mới lên máy chủ AWS EC2:

### Bước 1: Kết nối SSH vào máy chủ EC2
Sử dụng khóa cá nhân (private key `.pem`) để đăng nhập:
```bash
ssh -i /duong/dan/key-pair.pem ubuntu@<ip-server-ec2>
```

### Bước 2: Chuyển vào thư mục dự án và kéo mã nguồn mới nhất
```bash
cd ~/cv-anonymizer
git fetch origin main
git checkout main
git pull --ff-only origin main
```

### Bước 3: Xác nhận file cấu hình bí mật .env.aws
Đảm bảo file `.env.aws` đã tồn tại và được cấp quyền bảo mật thích hợp (ví dụ: `chmod 600 .env.aws`):
```bash
test -f .env.aws && echo "File .env.aws da san sang"
```

### Bước 4: Rebuild và khởi chạy container
Thực hiện build lại image và chạy ngầm dịch vụ:
```bash
docker compose \
  --env-file .env.aws \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.aws.yml \
  up -d --build
```

### Bước 5: Kiểm tra trạng thái và nhật ký hoạt động (Health check)
Kiểm tra danh sách container và cổng lắng nghe:
```bash
docker compose \
  --env-file .env.aws \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.aws.yml \
  ps
```

Kiểm tra phản hồi của web service tại cổng cục bộ 8001:
```bash
curl -I http://127.0.0.1:8001/
```

Theo dõi log của dịch vụ ứng dụng:
```bash
docker compose \
  --env-file .env.aws \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.aws.yml \
  logs -f --tail=100 web
```

### Bước 6: Khởi chạy dịch vụ PDF Viewer (tùy chọn)
Nếu cần giao diện xem PDF độc lập (AWS hoặc nội bộ trên cổng `8002`):
```bash
docker compose -f deploy/compose/docker-compose.viewer.yml up -d --build
```

Chạy server che CV nội bộ riêng (chỉ dùng khi xử lý CV do công ty cung cấp):

```bash
docker compose --env-file .env \
  -f deploy/compose/docker-compose.anonymizer.yml \
  -f deploy/compose/docker-compose.anonymizer.local.yml up -d
```

Trên server công ty, secrets lấy từ file `.env` (bị Git ignore) thay vì Vault.
