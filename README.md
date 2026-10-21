# CV Anonymizer

An offline research project for privacy-preserving CV screening. It removes direct personal identifiers from a CV, extracts structured candidate information, compares it with a job description (JD), and presents explainable results for recruiters.

## Pipeline

```text
Raw CV → Anonymize → Extract → Score with JD → Recruiter UI
```

Original CVs, generated anonymized files, and credentials must stay local. They are excluded by `.gitignore` and must never be committed.

## Repository safety rules

> **Before every commit:** run `git status` and `git diff --cached`. If you see a real CV, personal information, a secret, or a generated document, remove it from staging before committing.

### Never upload to GitHub

- Real CVs or any real personal information: name, phone number, email, address, CCCD/CMND, date of birth, portrait, QR code, or reference contact.
- Secrets: `.env`, API key, access token, password, connection string, or credentials file.
- Partner/client data covered by an NDA (non-disclosure agreement).

### Keep local because they are large or generated

- `data/raw/`, `data/anonymized/`, `data/labeled/`
- `src/anonymize/private_inputs/`, `src/anonymize/private_outputs/`, `tmp/`, `models/`, `.venv/`
- PDF, Word, PowerPoint, Excel, image files, logs, caches, and build outputs.

`.gitignore` already blocks these paths. Do not use `git add -f` to bypass it.

## Quick start

The anonymization module is implemented in `src/anonymize`.

```powershell
cd .\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr]"
python -m pytest
```

To anonymize a local CV, place it in `src/anonymize/private_inputs/` and run:

```powershell
cv-anonymize anonymize "your-cv-file-name"
```

The result is written to `src/anonymize/private_outputs/`; both folders are ignored by Git.

## Project map

```text
cv-anonymizer/
├── README.md                     # Project overview and safety rules
├── .gitignore                    # Blocks private/generated files
├── docs/                         # Detailed project documentation
│   ├── pipeline.md
│   ├── architecture.md
│   ├── anonymization-rules.md
│   ├── extraction-plan.md
│   ├── dataset.md
│   └── papers/
├── src/
│   ├── anonymize/                # Existing CV anonymization module
│   ├── extract/                  # Text/layout extraction (planned)
│   ├── scoring/                  # JD matching and scoring (planned)
│   └── ui/                       # Recruiter UI (planned)
├── data/                         # Local only: never commit real datasets
│   ├── raw/                      # Original CVs — ignored
│   ├── anonymized/               # Generated anonymized CVs — ignored
│   └── labeled/                  # Labeled datasets — ignored
├── report/                       # Local report/slides/figures — ignored
│   ├── slides/
│   └── figures/
└── tests/                        # Cross-module tests (planned)
```

## Documentation

- [Project pipeline](docs/pipeline.md)
- [Architecture](docs/architecture.md)
- [Anonymization rules](docs/anonymization-rules.md)
- [Extraction plan](docs/extraction-plan.md)
- [Dataset policy](docs/dataset.md)

## Collaboration workflow

The GitHub repository is private. Work on a feature branch and open a pull request (PR) to merge into `main`; do not push directly to `main`.

Before every commit, run `git status` and check that no real CV, personal information, `.env`, token, or generated document is staged.

## Git workflow for contributors / Quy trình Git cho thành viên

`main` chứa phiên bản code chung và mới nhất. Mỗi người tạo một feature branch riêng, sau đó tạo Pull Request (PR) để merge vào `main`.

### Bắt đầu một task mới

Chạy các lệnh sau từ thư mục project. Các lệnh này cập nhật `main` local từ GitHub, tạo branch mới từ bản code mới nhất, rồi tạo branch tương ứng trên GitHub.

```powershell
git switch main
git pull origin main
git switch -c feature/ten-task-moi
git push -u origin feature/ten-task-moi
```

Thay `ten-task-moi` bằng tên ngắn mô tả công việc, ví dụ: `feature/extract-skills` hoặc `feature/ui-upload`.

### Hoàn thành task và tạo Pull Request

```powershell
git status
git add <file-da-sua>
git commit -m "Mô tả ngắn thay đổi"
git push
```

Sau đó vào GitHub và tạo Pull Request từ branch của bạn vào `main`. PR (Pull Request) trên GitHub có cùng mục đích với MR (Merge Request) trên GitLab: yêu cầu gộp code từ một branch vào `main`.

> Không chạy `git push origin main`. Branch `main` được bảo vệ và chỉ nhận thay đổi qua Pull Request.

### Sau khi Pull Request đã merge

Chuyển về `main`, lấy code chung mới nhất, rồi xóa branch cũ ở local nếu không còn dùng:

```powershell
git switch main
git pull origin main
git branch -d feature/ten-task-da-xong
git fetch --prune
```

- `git branch -d ...` xóa branch cũ trên máy local.
- `git fetch --prune` xóa các remote branch đã bị xóa trên GitHub khỏi danh sách local.
- Khi làm task tiếp theo, quay lại phần **Bắt đầu một task mới**. Không cần tạo branch trước trên GitHub.
