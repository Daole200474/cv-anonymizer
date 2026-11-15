# Hướng dẫn làm việc cho AI agents

## Mục tiêu repository

Đây là project nghiên cứu chạy offline để ẩn danh CV. GitHub là **single source of truth** (nguồn code chuẩn) cho source code, test, tài liệu kỹ thuật và cấu hình mẫu; không phải nơi lưu CV thật hoặc dữ liệu nhạy cảm.

## Đọc trước khi sửa

1. Đọc `README.md` để hiểu cấu trúc và quy tắc dữ liệu.
2. Đọc tài liệu liên quan trong `docs/` và `src/anonymize/README.md`.
3. Khi sửa module anonymize, làm việc trong `src/anonymize/` và giữ nguyên public CLI nếu task không yêu cầu đổi nó.

## Cấu trúc chuẩn và rule đặt file

Đây là cấu trúc chuẩn hiện tại. Trước khi tạo hoặc chuyển file, xác định **loại file**, **module sở hữu** và **nơi chạy/nơi tiêu thụ file**; đặt file theo bảng sau. Không chọn vị trí chỉ vì tiện hoặc vì file đang nằm gần chỗ sửa.

| Loại nội dung | Vị trí chuẩn | Quy tắc |
| --- | --- | --- |
| Anonymization | `src/anonymize/` | Code, tests, cấu hình mẫu và UI chỉ phục vụ anonymize/viewer thuộc module này. |
| Extraction | `src/extract/` | Code, tests, schema và script chỉ phục vụ extraction/JD parsing thuộc module này. Các stage nằm trong `src/extract/src/cv_extraction/stages/stage_NN_<name>/`. |
| Scoring | `src/scoring/` | Code, tests, rubric thuật toán và fixture scoring thuộc module này. |
| Recruiter/candidate UI | `src/ui/` | App, template, static asset và UI tests của sản phẩm recruiter/candidate. |
| Hạ tầng code dùng chung | `src/common/` | Chỉ đặt helper được dùng bởi từ hai module trở lên; không đặt nghiệp vụ riêng của một module ở đây. |
| CV/JD runtime | `data/private/cv/`, `data/private/jd/` | Local-only. CV raw, anonymized, extracted và review vẫn theo cùng cây `cv/`; JD raw/normalized theo `jd/`. Không đọc nếu chưa được cho phép cụ thể, không commit và không đưa vào log. |
| Import staging | `data/private/inputs/import_staging/` | Chỉ import staging đã được cho phép theo quy tắc dữ liệu; không đưa file ra ngoài local. |
| Output kết quả | `data/private/results/scoring/`, `data/private/results/evaluation/` | Kết quả scoring/evaluation local-only; không commit. |
| Service runtime | `data/private/services/` | API state, SQLite database, upload và service artifacts; local-only. |
| Fixture kiểm thử/evaluation | `<module>/tests/fixtures/` | Fixture thuộc module nào đặt trong module đó; chỉ dùng dữ liệu synthetic an toàn, không thể liên kết với người thật. |
| Rubric/config dữ liệu dùng chung | `data/rubrics/` hoặc thư mục config của module sở hữu | Chỉ dữ liệu không nhạy cảm; rubric riêng của một module nên ở module đó. Không tự đưa tài liệu nội bộ/doanh nghiệp vào Git nếu chưa rõ quyền chia sẻ. |
| Tài liệu kỹ thuật | `docs/` | Requirements, architecture, ADR, chính sách và hướng dẫn liên module. README đặt cạnh module mô tả cách dùng module đó. |
| Báo cáo khóa luận | `report/` | Báo cáo, slide, hình và metadata tài liệu tham khảo; không chứa dữ liệu ứng viên thật. |
| Hạ tầng triển khai | `deploy/` | Docker Compose, Docker/Nginx/Vault và cấu hình triển khai. |
| Script local dùng nhiều module | `scripts/local/` | Launcher phục vụ phát triển local. Script riêng một module đặt tại `<module>/scripts/`. |
| GitHub automation | `.github/` | Workflow, issue/PR templates và cấu hình riêng GitHub. |
| Cấu hình cấp repository | Root | Chỉ README, AGENTS, CONTRIBUTING, `.gitignore`, `.env.example`, `pyproject.toml` và metadata/cấu hình thực sự áp dụng toàn repository. Không đặt source, rubric, dữ liệu chạy hoặc launcher mới ở root. `.env` chỉ là file local bị ignore, không được đọc/commit. |

### Bắt buộc kiểm tra vị trí khi làm việc

Trước khi tạo, đổi tên, di chuyển hoặc xóa file/thư mục:

1. Đọc README của khu vực nguồn và khu vực đích; kiểm tra quy tắc trong bảng trên.
2. Xem `git status --short` để giữ nguyên thay đổi có sẵn của người dùng.
3. Dùng `rg` tìm import, đường dẫn, lệnh chạy, Docker/CI và tài liệu đang tham chiếu đến file.
4. Không di chuyển chỉ dựa vào tên file. Nếu quyền sở hữu hoặc độ nhạy dữ liệu chưa rõ, giữ nguyên và báo Đạo vị trí đề xuất cùng lý do.
5. Khi di chuyển, cập nhật đồng bộ import, cấu hình, Docker, scripts, README/docs và mọi tham chiếu tìm được.
6. Sau thay đổi, chạy `scripts/check-structure.ps1`; xử lý các lỗi nó báo hoặc nêu rõ lỗi nào bị chặn và vì sao. Không tự xóa cache/dữ liệu chỉ vì checker phát hiện.

Checker chỉ kiểm tra quy ước cấu trúc có thể xác định bằng đường dẫn; AI vẫn phải đánh giá ngữ nghĩa của file và đưa ra **đường dẫn hiện tại, đường dẫn đề xuất, lý do, các tham chiếu cần cập nhật**. Không tuyên bố checker chứng minh toàn bộ repository đã tối ưu.

### Các thư mục code sinh tự động

`.venv/`, `models/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `*.egg-info/` và output runtime không phải source. Giữ chúng ngoài Git bằng `.gitignore`; chỉ xóa khi task yêu cầu dọn dẹp và đã xác nhận chính xác target. Không nhầm thư mục cache với source bị đặt sai vị trí.

## Quy tắc bảo mật bắt buộc

- Không đọc, thêm, commit hoặc đưa vào log: CV gốc chưa che, PII (thông tin định danh), mapping file, `.env`, token, hay credentials.
- Cho phép đọc và dùng file trong `data/private/cv/anonymized/` và `data/private/inputs/import_staging/company_anonymized_pdf/candidates/` để kiểm thử và phát triển local vì các file này đã được che thông tin định danh. Không được commit, đưa vào log, hoặc gửi các file này ra ngoài máy local.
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
