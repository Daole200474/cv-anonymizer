# Contributing to CV Anonymizer

## Quy trình khuyến nghị

GitHub là nơi lưu code chuẩn. `main` chỉ nhận thay đổi qua Pull Request (PR) sau khi CI pass và được review.

1. Project Manager tạo GitHub Issue, ghi rõ mục tiêu và tiêu chí hoàn thành (acceptance criteria).
2. Developer hoặc AI tạo branch từ `main`.
3. Thực hiện đúng một task, bổ sung test khi thay đổi logic.
4. Chạy test local, đẩy branch và tạo PR vào `main`.
5. PM review mô tả, diff và trạng thái CI; chỉ merge khi đạt yêu cầu.

## Bắt đầu task

Các lệnh dưới đây thay đổi **local** và tạo branch tương ứng trên **remote GitHub** khi chạy `git push`.

```powershell
git switch main
git pull origin main
git switch -c feature/short-task-name
git push -u origin feature/short-task-name
```

## Kiểm tra trước khi commit

```powershell
git status
git diff --check
cd .\src\anonymize
python -m pytest
```

Sau đó kiểm tra chính xác file được stage trước khi commit:

```powershell
git add <file-da-sua>
git diff --cached
git commit -m "feat: mo ta ngan gon"
git push
```

> Cảnh báo: không stage CV thật, PII, secret, bất kỳ nội dung nào trong `data/private/`, output tạo tự động hoặc file `.env`. Các dữ liệu này không được đưa lên GitHub.

## Chuẩn PR

- Một PR giải quyết một Issue/task.
- PR phải có mô tả, test result và ghi rõ phần nào chưa test được.
- Không merge PR khi workflow **Tests** thất bại.
- Nếu thay đổi policy/anonymization, thêm hoặc sửa test regression (test chống lỗi tái diễn).

Xem thêm quy tắc làm việc cho AI tại [AGENTS.md](AGENTS.md).
