# HashiCorp Vault Agent Configurations

Thư mục này chứa các file cấu hình HashiCorp Vault Agent chạy dưới dạng sidecar container trong môi trường production (máy chủ công ty/production server).

## Cấu trúc các file cấu hình Agent

- `api-agent.hcl`: Cấu hình Vault Agent cho service API (`cv-anonymizer-api` AppRole).
  - Đọc secret từ path `kv/cv-anonymizer/api`.
  - Kết xuất secret vào file `/vault/secrets/api.json` trước khi tiến trình Uvicorn khởi động.
- `storage-agent.hcl`: Cấu hình Vault Agent cho service Object Storage RustFS/MinIO (`cv-anonymizer-storage` AppRole).
  - Đọc secret từ path `kv/cv-anonymizer/storage`.
  - Kết xuất các file `access_key` và `secret_key` vào volume chia sẻ riêng với RustFS, đọc qua biến môi trường `RUSTFS_*_KEY_FILE`.
- `web-agent.hcl`: Cấu hình Vault Agent cho service Recruiter Web (`cv-anonymizer-web` AppRole).
  - Đọc secret từ path `kv/cv-anonymizer/web`.
  - Kết xuất secret vào file `/vault/secrets/web.json`.

## Liên kết tài liệu và file liên quan

- **Tài liệu kiến trúc và vận hành Vault:** Xem chi tiết tại [docs/architecture/vault.md](../../docs/architecture/vault.md) (mô hình bảo mật, cơ chế AppRole, phân quyền KV, Shamir unseal và backup).
- **Docker Compose Production Override:** [deploy/compose/docker-compose.vault.yml](../compose/docker-compose.vault.yml) (khai báo các container sidecar tương ứng).
- **Hướng dẫn triển khai tổng thể:** [deploy/README.md](../README.md).
