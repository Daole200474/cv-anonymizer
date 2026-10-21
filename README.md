# CV Anonymizer

An offline research project for privacy-preserving CV screening. It removes direct personal identifiers from a CV, extracts structured candidate information, compares it with a job description (JD), and presents explainable results for recruiters.

Đây là đề tài nghiên cứu chạy offline nhằm hỗ trợ sàng lọc CV bảo vệ quyền riêng tư. Hệ thống che thông tin định danh trực tiếp, trích xuất dữ liệu có cấu trúc, so khớp với Job Description (JD), rồi hiển thị kết quả có giải thích cho recruiter.

## Pipeline / Luồng xử lý

```text
Raw CV → Anonymize → Extract → Score with JD → Recruiter UI
```

Original CVs, generated anonymized files, and credentials must stay local. They are excluded by `.gitignore` and must never be committed.

CV gốc, file CV đã tạo ra và thông tin đăng nhập phải chỉ lưu ở máy local. Các file này đã bị chặn bởi `.gitignore` và tuyệt đối không được commit.

## Repository safety rules / Quy tắc an toàn repository

> **Before every commit:** run `git status` and `git diff --cached`. If you see a real CV, personal information, a secret, or a generated document, remove it from staging before committing.

> **Trước mỗi lần commit:** chạy `git status` và `git diff --cached`. Nếu thấy CV thật, thông tin cá nhân, secret hoặc file được tạo tự động, hãy bỏ nó khỏi staging trước khi commit.

### Never upload to GitHub / Tuyệt đối không upload lên GitHub

- Real CVs or any real personal information: name, phone number, email, address, CCCD/CMND, date of birth, portrait, QR code, or reference contact.
- Secrets: `.env`, API key, access token, password, connection string, or credentials file.
- Partner/client data covered by an NDA (non-disclosure agreement).

- CV thật hoặc bất kỳ thông tin cá nhân thật nào: tên, số điện thoại, email, địa chỉ, CCCD/CMND, ngày sinh, ảnh chân dung, QR code hoặc thông tin người tham chiếu.
- Secrets: `.env`, API key, access token, password, connection string hoặc file credentials.
- Dữ liệu đối tác/khách hàng có ràng buộc NDA (thỏa thuận bảo mật).

### Keep local because they are large or generated / Chỉ lưu local vì file lớn hoặc được tạo tự động

- `data/raw/`, `data/anonymized/`, `data/labeled/`
- `src/anonymize/private_inputs/`, `src/anonymize/private_outputs/`, `tmp/`, `models/`, `.venv/`
- PDF, Word, PowerPoint, Excel, image files, logs, caches, and build outputs.

- `data/raw/`, `data/anonymized/`, `data/labeled/`
- `src/anonymize/private_inputs/`, `src/anonymize/private_outputs/`, `tmp/`, `models/`, `.venv/`
- File PDF, Word, PowerPoint, Excel, ảnh, log, cache và build output.

`.gitignore` already blocks these paths. Do not use `git add -f` to bypass it.

`.gitignore` đã chặn các đường dẫn này. Không dùng `git add -f` để bỏ qua quy tắc chặn.

## Quick start / Chạy nhanh

The anonymization module is implemented in `src/anonymize`.

Module ẩn danh hóa hiện được cài đặt trong `src/anonymize`.

```powershell
cd .\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr]"
python -m pytest
```

To anonymize a local CV, place it in `src/anonymize/private_inputs/` and run:

Để ẩn danh hóa một CV local, đặt file vào `src/anonymize/private_inputs/` rồi chạy:

```powershell
cv-anonymize anonymize "your-cv-file-name"
```

The result is written to `src/anonymize/private_outputs/`; both folders are ignored by Git.

Kết quả được ghi vào `src/anonymize/private_outputs/`; cả hai thư mục đều bị Git bỏ qua.

## Project map / Sơ đồ thư mục

```text
cv-anonymizer/
├── README.md                     # Giới thiệu project và hướng dẫn sử dụng
├── .gitignore                    # Chặn dữ liệu nhạy cảm và file không cần commit
├── docs/                         # Tài liệu chi tiết của đề tài
│   ├── pipeline.md                # Luồng xử lý toàn bộ hệ thống
│   ├── architecture.md            # Cấu trúc và trách nhiệm các module
│   ├── anonymization-rules.md     # Quy tắc che/đổi thông tin cá nhân
│   ├── extraction-plan.md         # Kế hoạch trích xuất text và layout CV
│   ├── dataset.md                 # Quy tắc quản lý dữ liệu và nhãn
│   └── papers/                    # Bài báo, tài liệu tham khảo
├── src/                          # Source code của hệ thống
│   ├── anonymize/                # Ẩn danh hóa CV, che thông tin cá nhân
│   ├── extract/                  # Trích xuất text, layout và dữ liệu cấu trúc
│   ├── scoring/                  # Chấm điểm mức độ phù hợp với JD
│   └── ui/                       # Giao diện dành cho recruiter
├── data/                         # Dữ liệu local, không commit dữ liệu thật
│   ├── raw/                      # CV gốc chưa ẩn danh
│   ├── anonymized/               # CV đã ẩn danh
│   └── labeled/                  # Dữ liệu đã gán nhãn để đánh giá
├── report/                       # Báo cáo, slide và hình minh họa local
│   ├── slides/                   # File slide thuyết trình
│   └── figures/                  # Hình, biểu đồ dùng trong báo cáo
└── tests/                        # Test cho các module của project
```

`src/anonymize/` contains the current CV anonymization module. `src/extract/`, `src/scoring/`, `src/ui/`, and `tests/` are planned modules. `data/` and `report/` are local-only folders for private data and generated artifacts.

`src/anonymize/` chứa module ẩn danh hóa CV hiện tại. `src/extract/`, `src/scoring/`, `src/ui/` và `tests/` là các module dự kiến phát triển. `data/` và `report/` chỉ dùng ở local để lưu dữ liệu riêng tư và file được tạo ra.

## Documentation / Tài liệu

- [Project pipeline](docs/pipeline.md)  
  [Luồng toàn bộ dự án](docs/pipeline.md)
- [Architecture](docs/architecture.md)  
  [Cấu trúc và trách nhiệm các module](docs/architecture.md)
- [Anonymization rules](docs/anonymization-rules.md)  
  [Quy tắc ẩn danh hóa](docs/anonymization-rules.md)
- [Extraction plan](docs/extraction-plan.md)  
  [Kế hoạch trích xuất](docs/extraction-plan.md)
- [Dataset policy](docs/dataset.md)  
  [Quy tắc dữ liệu](docs/dataset.md)

## Collaboration workflow / Quy trình cộng tác

The GitHub repository is private. Work on a feature branch and open a pull request (PR) to merge into `main`; do not push directly to `main`.

Repository GitHub là private. Mỗi người làm việc trên feature branch riêng và tạo Pull Request (PR) để merge vào `main`; không push thẳng vào `main`.

Before every commit, run `git status` and check that no real CV, personal information, `.env`, token, or generated document is staged.

Trước mỗi lần commit, chạy `git status` và kiểm tra rằng staging không có CV thật, thông tin cá nhân, `.env`, token hoặc file được tạo tự động.

## Git workflow for contributors / Quy trình Git cho thành viên

`main` contains the shared and latest version of the code. Each contributor creates a separate feature branch, then opens a Pull Request (PR) to merge it into `main`.

`main` chứa phiên bản code chung và mới nhất. Mỗi thành viên tạo một feature branch riêng, sau đó tạo Pull Request (PR) để merge vào `main`.

### Start a new task / Bắt đầu một task mới

Run these commands from the project folder. They update local `main` from GitHub, create a new branch from the latest code, and create the matching branch on GitHub.

Chạy các lệnh sau từ thư mục project. Các lệnh này cập nhật `main` local từ GitHub, tạo branch mới từ bản code mới nhất, rồi tạo branch tương ứng trên GitHub.

```powershell
git switch main
git pull origin main
git switch -c feature/ten-task-moi
git push -u origin feature/ten-task-moi
```

Replace `ten-task-moi` with a short task name, for example `feature/extract-skills` or `feature/ui-upload`.

Thay `ten-task-moi` bằng tên ngắn mô tả công việc, ví dụ: `feature/extract-skills` hoặc `feature/ui-upload`.

### Finish a task and create a Pull Request / Hoàn thành task và tạo Pull Request

```powershell
git status
git add <file-da-sua>
git commit -m "Mô tả ngắn thay đổi"
git push
```

Then open a Pull Request on GitHub from your branch into `main`. A PR (Pull Request) on GitHub has the same purpose as an MR (Merge Request) on GitLab: it requests merging code from one branch into `main`.

Sau đó tạo Pull Request trên GitHub từ branch của bạn vào `main`. PR (Pull Request) trên GitHub có cùng mục đích với MR (Merge Request) trên GitLab: yêu cầu gộp code từ một branch vào `main`.

> Do not run `git push origin main`. The `main` branch is protected and accepts changes only through Pull Requests.

> Không chạy `git push origin main`. Branch `main` được bảo vệ và chỉ nhận thay đổi qua Pull Request.

### After a Pull Request is merged / Sau khi Pull Request đã merge

Switch to `main`, get the latest shared code, then delete the old local branch if it is no longer needed:

Chuyển về `main`, lấy code chung mới nhất, rồi xóa branch cũ ở local nếu không còn dùng:

```powershell
git switch main
git pull origin main
git branch -d feature/ten-task-da-xong
git fetch --prune
```

- `git branch -d ...` deletes the old branch on the local computer.
- `git fetch --prune` removes references to remote branches that were deleted on GitHub.
- For the next task, return to **Start a new task**. You do not need to create the branch on GitHub first.

- `git branch -d ...` xóa branch cũ trên máy local.
- `git fetch --prune` xóa các remote branch đã bị xóa trên GitHub khỏi danh sách local.
- Khi làm task tiếp theo, quay lại phần **Start a new task / Bắt đầu một task mới**. Không cần tạo branch trước trên GitHub.
