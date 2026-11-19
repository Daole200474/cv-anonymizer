# Deploy

Thư mục này chứa toàn bộ cấu hình phục vụ việc triển khai (deployment) và môi trường chạy container cho dự án.

## Cấu trúc thư mục

- `compose/`: Các file Docker Compose:
  - `docker-compose.yml`: Recruiter UI; chỉ gồm PostgreSQL và web. Production lưu artifact ở S3.
  - `docker-compose.local.yml`: Override local của Recruiter UI; vẫn dùng PostgreSQL nhưng lưu file ở filesystem.
  - `docker-compose.aws.yml`: Override AWS EC2 không dùng Vault; dùng PostgreSQL, S3 private và IAM role của EC2. Chỉ dùng `.env` local trên server với quyền file hạn chế.
  - `docker-compose.vault.yml`: Override production của Recruiter UI, dùng Vault Agent cho secret web/PostgreSQL.
  - `docker-compose.anonymizer.yml`: Stack nội bộ che CV gồm API và RustFS; không dùng cho Recruiter UI hoặc AWS.
  - `docker-compose.anonymizer.local.yml`: Secret local cho stack anonymizer nội bộ.
  - `docker-compose.anonymizer.vault.yml`: Vault Agent override cho stack anonymizer nội bộ.
  - `docker-compose.viewer.yml`: Khởi chạy giao diện PDF Viewer tách biệt (service `viewer` trên port `8002`, không xung đột với service `web` trên port `8001`).
- `nginx/`: File cấu hình mẫu Reverse Proxy và HTTPS (Certbot) cho domain triển khai.
- `vault/`: File cấu hình agent cho HashiCorp Vault (`api-agent.hcl`, `storage-agent.hcl`, `web-agent.hcl`). Chi tiết cấu trúc xem tại [deploy/vault/README.md](vault/README.md).

## Tài liệu kiến trúc bảo mật Vault

Chi tiết về thiết kế bảo mật, luồng cấp secret, unseal và chính sách phân quyền HashiCorp Vault được mô tả đầy đủ tại [docs/architecture/vault.md](../docs/architecture/vault.md).

## Cách chạy thông dụng

The Recruiter UI stores structured data in PostgreSQL and CV artifacts in a
private S3 bucket on AWS; its local Compose override uses PostgreSQL with
filesystem storage. RustFS belongs only to the separately-invoked internal
anonymizer stack and is never started by Recruiter UI commands.

The anonymization workspace is available on port `8000`; the recruiter and
evaluation UI is available on port `8001`. The recruiter UI Compose service is
bound to `127.0.0.1` by default. Do not expose these ports directly to the
public Internet; use an authenticated reverse proxy or VPN.

Chạy local với file `.env`:

```bash
docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.local.yml up -d
```

Chạy trên AWS EC2 khi chưa triển khai Vault:

```bash
docker compose --env-file .env \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.aws.yml up -d --build
```

File `.env` chỉ nằm trên EC2, không được commit. Nó cần có
`POSTGRES_PASSWORD`, `CONTACT_ENCRYPTION_KEY`, `RECRUITER_USERNAME`,
`RECRUITER_PASSWORD`, `S3_BUCKET`, `AWS_REGION` và `LLM_API_KEYS` (hoặc tên
key Gemini tương thích). AWS access key không được đặt trong file này: EC2
instance role lấy temporary credentials để truy cập S3.

Chạy trên server với Vault:

```bash
sudo docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.vault.yml up -d
```

Chạy thêm giao diện PDF Viewer (AWS / nội bộ):

```bash
docker compose -f deploy/compose/docker-compose.viewer.yml up -d
```

Chạy server che CV nội bộ riêng (chỉ dùng khi xử lý CV do công ty cung cấp):

```bash
docker compose -f deploy/compose/docker-compose.anonymizer.yml -f deploy/compose/docker-compose.anonymizer.local.yml up -d
```

Trên server công ty có Vault, thay file `local` bằng
`docker-compose.anonymizer.vault.yml`.
