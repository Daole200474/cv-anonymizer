# CV Anonymizer

## 1. What does this project do? / Dự án này làm gì?

This repository is an offline-first CV privacy and screening pipeline: it redacts direct identifiers, extracts structured data from anonymized CVs, scores candidates against a job description, and provides local review interfaces.

Repository này là pipeline bảo vệ và sàng lọc CV ưu tiên chạy offline: che thông tin định danh, trích xuất dữ liệu từ CV đã che, chấm điểm theo JD và cung cấp giao diện review local.

The overall flow is `raw CV → anonymize → extract → score with JD → UI`; requirements are in [docs/requirements/](docs/requirements/) and the technical design is in [docs/architecture/](docs/architecture/).

Luồng tổng thể là `CV gốc → anonymize → extract → chấm theo JD → UI`; yêu cầu nằm trong [docs/requirements/](docs/requirements/) và thiết kế kỹ thuật nằm trong [docs/architecture/](docs/architecture/).

## 2. What does this project contain? / Dự án này chứa những gì?

- [AGENTS.md](AGENTS.md) — mandatory instructions for AI agents / hướng dẫn bắt buộc cho AI.
- [CONTRIBUTING.md](CONTRIBUTING.md) — branch, PR, review workflow / quy trình branch, PR, review.
- [docs/](docs/README.md) — technical documentation map / bản đồ tài liệu kỹ thuật.
- [data/](data/README.md) — data locations and safety rules / vị trí và quy tắc dữ liệu.
- [deploy/](deploy/README.md) — deployment and container configurations / cấu hình triển khai và container.
- [scripts/](scripts/README.md) — structure checker and local launchers / kiểm tra cấu trúc và launcher local.
- [src/anonymize/](src/anonymize/README.md) — CV redaction module / module che CV.
- [src/extract/](src/extract/README.md) — structured extraction module / module trích xuất.
- [src/scoring/](src/scoring/README.md) — deterministic JD scoring / chấm điểm theo JD.
- [src/ui/](src/ui/README.md) — candidate and recruiter local UI / UI local.
- [src/ui/tests/](src/ui/tests/README.md) — recruiter UI regression tests / test UI recruiter.
- [.github/](.github/README.md) — CI and GitHub templates / CI và template GitHub.
- [report/](report/README.md) — local report, slides, and figures / báo cáo, slide, hình local.

## 3. How do I use it? / Sử dụng như thế nào?

Project setup and Git workflow / Thiết lập dự án và quy trình Git:

```powershell
# Lần đầu: clone repository
cd C:\Users\DaoLe\Documents\KLTN
git clone https://github.com/Daole200474/cv-anonymizer.git
cd cv-anonymizer

# Mỗi lần bắt đầu task: lấy main mới nhất và tạo branch riêng
git switch main
git pull --ff-only origin main
git switch -c feature/short-task-name

# Sau khi sửa code: kiểm tra, commit và đẩy branch lên GitHub
git status
git diff --check
git add <file-da-sua>
git commit -m "feat: mo ta ngan gon"
git push -u origin feature/short-task-name
```

Useful inspection commands / Các lệnh xem trạng thái thường dùng:

```powershell
git status                         # trạng thái file hiện tại
git branch                        # branch local
git branch -a                     # branch local và remote
git remote -v                     # repository GitHub đang kết nối
git log --oneline --decorate -10  # 10 commit gần nhất
git diff                          # thay đổi chưa stage
git diff --cached                 # thay đổi đã stage
```

When continuing an existing branch, update it from `main` before coding:

Khi tiếp tục một branch đã có, cập nhật branch từ `main` trước khi code:

```powershell
git switch main
git pull --ff-only origin main
git switch feature/short-task-name
git merge main
git push
```

After the Pull Request is merged, clean up the merged branch:

Sau khi Pull Request đã được merge, xóa branch đã hoàn thành:

```powershell
git switch main
git pull --ff-only origin main
git branch -d feature/short-task-name
git push origin --delete feature/short-task-name
git fetch --prune
```

Only run the delete commands after confirming the Pull Request is merged. Do not use `git branch -D` unless you intentionally want to discard an unmerged branch.

Chỉ chạy lệnh xóa sau khi xác nhận Pull Request đã merge. Không dùng `git branch -D` trừ khi Đạo cố ý bỏ một branch chưa merge.

After pushing, open a Pull Request to `main`; do not push directly to `main`. For module-specific commands, read the linked README files in section 2. Before committing, read [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md); never add real CVs, mappings, secrets, or `.env` files.

## 4. CI/CD Pipeline

- **GitHub Actions (Single Source of Truth):**
  - [`.github/workflows/tests.yml`](.github/workflows/tests.yml): Kiểm thử tự động (pytest + ruff) khi tạo PR hoặc push lên `main`.
  - [`.github/workflows/deploy-ui-aws.yml`](.github/workflows/deploy-ui-aws.yml): Triển khai tự động giao diện web và viewer lên máy chủ AWS.
- **GitLab Mirror:** Repository trên GitLab (`git.jcore.me`) đóng vai trò là mirror/backup nguồn code; không chạy CI riêng trên GitLab để tránh xung đột và nhầm lẫn pipeline.


Sau khi push, mở Pull Request vào `main`; không push trực tiếp vào `main`. Lệnh riêng của từng module nằm trong các README đã link ở mục 2. Trước khi commit, đọc [AGENTS.md](AGENTS.md) và [CONTRIBUTING.md](CONTRIBUTING.md); không thêm CV thật, mapping, secret hoặc file `.env`.
