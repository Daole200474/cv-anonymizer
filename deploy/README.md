# Deploy

Thư mục này chứa toàn bộ cấu hình phục vụ việc triển khai (deployment) và môi trường chạy container cho dự án.

## Cấu trúc thư mục

- `compose/`: Các file Docker Compose:
  - `docker-compose.yml`: File Compose cơ sở khai báo các service chính (`storage`, `api`, `web`).
  - `docker-compose.local.yml`: Override dành cho môi trường phát triển local (đọc biến môi trường từ file `.env`).
  - `docker-compose.vault.yml`: Override môi trường server sản xuất (dùng Vault Agent sidecar để cấp credential).
  - `docker-compose.viewer.yml`: Khởi chạy giao diện PDF Viewer tách biệt (service `viewer` trên port `8002`, không xung đột với service `web` trên port `8001`).
- `nginx/`: File cấu hình mẫu Reverse Proxy và HTTPS (Certbot) cho domain triển khai.
- `vault/`: File cấu hình agent cho HashiCorp Vault (`api-agent.hcl`, `storage-agent.hcl`, `web-agent.hcl`). Chi tiết cấu trúc xem tại [deploy/vault/README.md](vault/README.md).

## Tài liệu kiến trúc bảo mật Vault

Chi tiết về thiết kế bảo mật, luồng cấp secret, unseal và chính sách phân quyền HashiCorp Vault được mô tả đầy đủ tại [docs/architecture/vault.md](../docs/architecture/vault.md).

## Cách chạy thông dụng

Compose uses the fixed project name `cv-anonymizer`, so repeated deployments
update the same containers and do not create a second storage service that
competes for the local ports.

The anonymization workspace is available on port `8000`; the recruiter and
evaluation UI is available to the company LAN/VPN on port `8001`. Do not expose
either port directly to the public Internet; restrict them at the firewall or
place them behind an authenticated reverse proxy.

Chạy local với file `.env`:

```bash
docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.local.yml up -d
```

Chạy trên server với Vault:

```bash
sudo docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.vault.yml up -d
```

Chạy thêm giao diện PDF Viewer (AWS / nội bộ):

```bash
docker compose -f deploy/compose/docker-compose.viewer.yml up -d
```
