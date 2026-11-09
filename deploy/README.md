# Deploy

Thư mục này chứa toàn bộ cấu hình phục vụ việc triển khai (deployment) và môi trường chạy container cho dự án.

## Cấu trúc thư mục

- `compose/`: Các file Docker Compose:
  - `docker-compose.yml`: File Compose cơ sở khai báo các service chính (`storage`, `api`, `web`).
  - `docker-compose.local.yml`: Override dành cho môi trường phát triển local (đọc biến môi trường từ file `.env`).
  - `docker-compose.vault.yml`: Override môi trường server sản xuất (dùng Vault Agent sidecar để cấp credential).
  - `docker-compose.viewer.yml`: Khởi chạy giao diện PDF Viewer tách biệt.
- `nginx/`: File cấu hình mẫu Reverse Proxy và HTTPS (Certbot) cho domain triển khai.
- `vault/`: File cấu hình agent cho HashiCorp Vault (`api-agent.hcl`, `storage-agent.hcl`, `web-agent.hcl`).

## Cách chạy thông dụng

Chạy local với file `.env`:

```bash
docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.local.yml up -d
```

Chạy trên server với Vault:

```bash
sudo docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.vault.yml up -d
```
