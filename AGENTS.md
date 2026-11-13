# Hướng dẫn làm việc cho AI agents

## Mục tiêu repository

Đây là project nghiên cứu chạy offline để ẩn danh CV. GitHub là **single source of truth** (nguồn code chuẩn) cho source code, test, tài liệu kỹ thuật và cấu hình mẫu; không phải nơi lưu CV thật hoặc dữ liệu nhạy cảm.

## Đọc trước khi sửa

1. Đọc `README.md` để hiểu cấu trúc và quy tắc dữ liệu.
2. Đọc tài liệu liên quan trong `docs/` và `src/anonymize/README.md`.
3. Khi sửa module anonymize, làm việc trong `src/anonymize/` và giữ nguyên public CLI nếu task không yêu cầu đổi nó.

## Cấu trúc hiện tại

- `src/anonymize/`: module Python đang hoạt động, package, tests và cấu hình.
- `docs/`: kiến trúc, pipeline, quy tắc anonymization và chính sách dataset.
- `data/private/`: runtime local-only cho toàn pipeline; dữ liệu thật luôn local.
- `data/samples/`: chỉ dành cho dữ liệu synthetic an toàn để chia sẻ, nếu cần.
- `.vscode/settings.json`: chỉ ẩn cache tự sinh trong VS Code; không ẩn dữ liệu runtime cần người vận hành kiểm tra.
- `src/extract/`, `src/scoring/`: module dự kiến phát triển.
- `src/anonymize/ui/`: UI riêng cho bước anonymize/boss-test; không phải recruiter UI.
- `deploy/`: cấu hình triển khai, Nginx, HashiCorp Vault và Docker Compose.
- `.github/`: CI và templates cho workflow trên GitHub.

## Quy tắc bảo mật bắt buộc

- Không đọc, thêm, commit hoặc đưa vào log: CV gốc chưa che, PII (thông tin định danh), mapping file, `.env`, token, hay credentials.
- Cho phép đọc và dùng file trong `data/private/cv/anonymized/` và `data/private/import_staging/company_anonymized_pdf/candidates/` để kiểm thử và phát triển local vì các file này đã được che thông tin định danh. Không được commit, đưa vào log, hoặc gửi các file này ra ngoài máy local.
- Các thư mục khác trong `data/private/` vẫn không được đọc nếu không có chỉ đạo cụ thể từ Đạo.
- Không dùng `git add -f` để vượt qua `.gitignore`.
- Chỉ dùng fixture/test data tổng hợp, không thể liên kết với người thật.
- Nếu task cần dữ liệu thật để xác minh, dừng lại và yêu cầu Project Manager chạy local; không upload dữ liệu lên GitHub.

## Quy tắc thiết kế giao diện (UI / Frontend)

- **Tuyệt đối không sử dụng icon hoặc emoji** (ví dụ: ⚠️, 🎯, 📑, 💼, 🛡️, ❌, ✅, ⚖️, 🔒, 🎓, 🤝, 💻, 💡...).
- **Tuyệt đối không sử dụng các ký tự mũi tên** (ví dụ: ➔, ↓, ↗, →, ←...).
- Giữ phong cách giao diện chuẩn nghiên cứu khoa học, tối giản và trang nhã (Clean Academic UI): phân cấp thông tin rõ ràng bằng cấu trúc chữ (typography), đường viền, khoảng cách (spacing), số thứ tự và nhãn chuẩn mực; không trang trí rườm rà bằng biểu tượng cảm xúc hay mũi tên.

## Cách làm việc

- Một task = một branch: `feature/<ten-ngan-gon>` hoặc `fix/<ten-ngan-gon>`.
- Không push trực tiếp lên `main`; hoàn thành qua Pull Request.
- Giữ thay đổi nhỏ, đúng phạm vi task; không sửa hoặc xóa thay đổi local không liên quan.
- Cập nhật tài liệu khi thay đổi hành vi, CLI, policy hoặc cấu trúc project.

## Cài đặt và test

Chạy từ repository root trên Windows PowerShell:

```powershell
cd .\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr]"
python -m pytest
```

Test bắt buộc trước khi tạo PR:

```powershell
cd .\src\anonymize
python -m pytest
```

CI trên GitHub chạy test không cần CV thật. Test liên quan đến OCR hoặc file thật phải dùng dữ liệu tổng hợp hoặc mock.

## Kết quả khi hoàn thành task

Trong mô tả PR, nêu ngắn gọn:

1. Vấn đề/ticket đã xử lý.
2. File và hành vi đã thay đổi.
3. Lệnh test đã chạy và kết quả.
4. Rủi ro hoặc việc PM cần kiểm tra thủ công, nếu có.
