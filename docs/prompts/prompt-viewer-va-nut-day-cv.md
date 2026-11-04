# Prompt giao việc: Viewer CV đã che + nút đẩy CV đã che lên server AWS

- Trạng thái: Prompt giao việc, chưa code. **Bản sửa ngày 2026-10-30 theo yêu cầu của Đạo:**
  viewer không tạo module riêng `src/viewer/` nữa, mà đặt chung trong `src/anonymize/ui/`,
  chia thư mục này thành 2 thư mục con: `anonymizer/` và `viewer/`.
- Đối tượng: Người code local trong VS Code (Đạo, hoặc AI Đạo dùng local).
- Repo: `Daole200474/cv-anonymizer`, nhánh gốc `main` (lúc viết prompt là commit `769e034`, Merge PR #56;
  lúc push prompt lên GitHub, `main` đã lên tới commit mới hơn sau PR #57, branch prompt được tạo từ `main` mới nhất,
  nội dung prompt vẫn áp dụng nguyên vẹn).
- Làm việc theo thứ tự: **Bước chuẩn bị đổi tên thư mục (mục 1.1) -> Gói 1 -> mở PR, chờ Đạo merge,
  lên EC2 `git pull` và test xong, rồi mới làm Gói 2.**
- Mỗi gói = 1 branch riêng, 1 PR riêng, không push trực tiếp lên `main`, không tự merge.

## 0. Bối cảnh đã chốt, không được đổi ý trong lúc code

Đạo có 2 máy, 2 vai trò khác nhau, không được nhập chung:

1. **Server công ty (nội bộ, LAN/VPN only):** đã có trang anonymize nội bộ. Trang này che CV gốc thành CV đã che. CV gốc và file mapping **không bao giờ** rời khỏi máy này.
2. **Server AWS của Đạo (EC2, Sydney, t3.micro 1 GiB):** chỉ để lưu và xem CV **đã che**. Máy này đã có sẵn:
   - Code ở `~/cv-anonymizer` (clone từ GitHub, `main` sạch, không sửa trực tiếp trên EC2).
   - Dữ liệu ở `~/data/anonymized` (ngoài repo, hiện đang trống).
   - Elastic IP cố định, SSH đã thông, Docker đã chạy, test nginx port 80 đã hiện trang Welcome.
   - `docker ps` hiện đang trống, port 80 đang trống.

Hướng dữ liệu chỉ có 1 chiều, không được đảo ngược:

```text
Server công ty: CV gốc -> che -> CV đã che (DONE)
      -- nút đẩy, backend công ty chủ động gửi -->
Server AWS: ~/data/anonymized/ -> viewer chỉ xem
```

AWS **không được** tự vào server công ty lấy file. Trình duyệt **không được** tự kết nối tới AWS.
Nút đẩy chỉ gọi backend của server công ty, backend công ty mới gửi file sang AWS.

Phạm vi của prompt này, chỉ 2 việc:

- **Gói 1:** Code giao diện viewer CV đã che trên AWS.
- **Gói 2:** Code nút đẩy CV đã che từ server công ty lên AWS.

Ngoài phạm vi, không làm trong prompt này: không sửa thuật toán che, không sửa trích xuất, không sửa chấm điểm,
không sửa giao diện recruiter, không làm HTTPS/domain, không làm S3 backup, không xóa file ở server công ty sau khi đẩy.

### Cấu trúc `src/anonymize/ui/` sau khi chia — đọc kỹ, chia thư mục không có nghĩa là gộp deployment

```text
src/anonymize/ui/
  README.md              # viết lại: giải thích 2 thư mục con, theo chuẩn README 3 câu hỏi, song ngữ EN-VI
  anonymizer/            # UI chuyển CV chưa che sang CV đã che (trang nội bộ, chỉ chạy ở server công ty)
    index.html           # chuyển từ ui/index.html cũ: upload, policy, preview, download
    storage.html         # chuyển từ ui/storage.html cũ: quản lý job, nút "Đẩy lên AWS" mới ở Gói 2
  viewer/                # UI xem CV đã che (chỉ xem, chỉ chạy ở server AWS)
    app.py               # FastAPI riêng của viewer, không phải API anonymize
    templates/           # login.html, list.html, detail.html
    static/              # style.css
    Dockerfile
    README.md
    tests/               # test_viewer.py
```

- Ở **server công ty**, API anonymize chỉ phục vụ thư mục `anonymizer/`, không phục vụ `viewer/`.
  Trang nội bộ vẫn chỉ ở mạng nội bộ, vì nó có thể mở và xóa CV gốc.
- Ở **server AWS**, chỉ chạy app viewer trong `viewer/`, không chạy API anonymize, không phục vụ `anonymizer/`.
  Như vậy viewer trên AWS vẫn chỉ xem, dù code viewer và code anonymizer nằm chung trong 1 thư mục cha `ui/`.
- Không đặt code viewer vào `~/data/anonymized`, không đặt vào `src/ui` (recruiter UI).
  Code ở trong repo, dữ liệu ở ngoài repo, 2 thứ tách riêng thì sau này `git pull` trên EC2 mới không bị lẫn.

## 1. Đọc trước khi code — dùng đúng file thật, không bịa tên file

Trước khi viết code, mở và đọc các file thật sau trong repo local (đã có ở `main`):

- `README.md` — cấu trúc repo, quy trình branch/PR.
- `AGENTS.md` — quy tắc bảo mật bắt buộc.
- `CONTRIBUTING.md` — chuẩn PR, kiểm tra trước commit.
- `docker-compose.yml` — hiện có 3 service: `storage` (rustfs, chỉ `127.0.0.1:9000/9001`),
  `api` (anonymize, `8000:8000`), `web` (recruiter UI, chỉ `127.0.0.1:8001:8001`).
- `src/ui/README.md` và `src/ui/app.py` — giao diện recruiter hiện có.
  **Không sửa `src/ui` trong prompt này.** Đây là giao diện recruiter (đăng tuyển, JD, ranking, upload),
  không phải viewer. Viewer là module mới, riêng biệt.
- `src/anonymize/README.md` và `src/anonymize/ui/README.md` — module che và trang nội bộ.
  Trước khi chia, trang nội bộ gồm `src/anonymize/ui/index.html` (upload, policy, preview, download)
  và `src/anonymize/ui/storage.html` (quản lý job, xem/xóa file gốc hoặc đã che, gọi `/storage/jobs`).
  Sau khi chia (mục 1.1), 2 file này nằm ở `src/anonymize/ui/anonymizer/index.html`
  và `src/anonymize/ui/anonymizer/storage.html`.
  API anonymize chạy bằng `uvicorn cv_privacy_processor.api:app --host 127.0.0.1 --port 8000`,
  phục vụ các file HTML trên, runtime ở `data/private/`.
  **Trang nội bộ này chỉ ở mạng nội bộ, vì nó có thể mở và xóa CV gốc. Không public port này ra Internet.**
- `src/anonymize/README_SERVER.md` — vị trí thật trên server công ty:
  CV gốc ở `data/private/cv/raw/`, CV đã che ở `data/private/cv/anonymized/`,
  file mapping ở `data/private/cv/audit/anonymize-mapping.csv`.

Nếu tên route, tên hàm, tên biến trong code thật khác với ví dụ trong prompt này,
thì **theo code thật, không theo ví dụ**. Ví dụ chỉ để hiểu ý, không phải để copy mù.
Tìm file API thật bằng cách tìm chuỗi `/storage/jobs` trong `src/anonymize`, rồi đặt endpoint đẩy
cạnh endpoint đó, theo cùng phong cách code của file đó.

## 1.1. Bước chuẩn bị — đổi tên thư mục trước khi code Gói 1 (làm 1 lần, Đạo có thể làm trước)

Đạo sửa trước trong code local theo đúng tên sau, rồi mới code viewer và nút đẩy vào đúng chỗ:

- Thư mục 1: `anonymizer/` — UI chuyển CV chưa che sang CV đã che.
  Đường dẫn đầy đủ local: `C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize\ui\anonymizer\`
- Thư mục 2: `viewer/` — UI xem CV đã che.
  Đường dẫn đầy đủ local: `C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize\ui\viewer\`

Dùng `git mv` để giữ lịch sử file, không copy rồi xóa tay, không tạo bản sao trùng:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
git switch main
git pull --ff-only origin main
git switch -c feature/split-anonymize-ui
mkdir src\anonymize\ui\anonymizer
git mv src\anonymize\ui\index.html src\anonymize\ui\anonymizer\index.html
git mv src\anonymize\ui\storage.html src\anonymize\ui\anonymizer\storage.html
```

Sau khi dời file, bắt buộc sửa theo:

1. Đường dẫn phục vụ HTML trong API anonymize: từ `ui/index.html` và `ui/storage.html`
   sang `ui/anonymizer/index.html` và `ui/anonymizer/storage.html`
   (tìm đúng chỗ code thật đang trỏ tới 2 file cũ, sửa đúng chỗ đó, không tạo API mới).
2. Link nội bộ giữa 2 trang (ví dụ link từ trang upload sang trang quản lý, và ngược lại)
   sang đường dẫn mới trong cùng thư mục `anonymizer/`.
3. Viết lại `src/anonymize/ui/README.md`: giải thích 2 thư mục con, theo chuẩn README 3 câu hỏi,
   song ngữ EN-VI, mỗi thư mục con mô tả tối đa 1 dòng + link, không đi sâu vào chức năng con.
4. Chạy lại trang nội bộ local theo `src/anonymize/ui/README.md` cũ (API port 8000),
   kiểm tra trang upload và trang quản lý vẫn mở được, nút cũ vẫn hoạt động.
   Trang nội bộ vẫn chạy được thì bước chuẩn bị mới xong.

Bước chuẩn bị này có thể gộp vào PR Gói 1 nếu Đạo chưa làm trước, nhưng không được gộp vào PR Gói 2.
Sau bước này, trong `src/anonymize/ui/` không còn `index.html` và `storage.html` ở gốc nữa,
chỉ còn `README.md`, `anonymizer/` và (sau Gói 1) `viewer/`.

## 2. Gói 1 — Viewer CV đã che (làm trước)

### 2.1. Viewer là gì, không phải là gì

Viewer là giao diện **chỉ xem** cho riêng Đạo (sau này có thể thêm Ninh, nhưng bản này chỉ cần 1 tài khoản Đạo),
để trả lời 2 câu hỏi: trên AWS có file đã che nào chưa, và mở ra xem có đúng là đã che sạch không.

Viewer **không có**: nút Upload, nút Anonymize, nút Scoring, nút tạo JD, nút xem CV gốc,
nút xóa file, nút đăng ký tài khoản, trang public không cần đăng nhập.

### 2.2. Đặt code ở đâu

Tạo viewer trong thư mục con `viewer/` của `src/anonymize/ui/`, không tạo module riêng `src/viewer/`:

```text
src/anonymize/ui/
  README.md          # đã viết lại ở mục 1.1: giải thích 2 thư mục con
  anonymizer/
    index.html       # đã dời từ ui/index.html ở mục 1.1, không sửa nội dung ở Gói 1
    storage.html     # đã dời từ ui/storage.html ở mục 1.1, nút đẩy thêm ở Gói 2
  viewer/            # code mới của Gói 1, chỉ xem
    README.md        # theo đúng chuẩn README 3 câu hỏi, song ngữ EN-VI của repo
    app.py           # FastAPI riêng của viewer, theo phong cách src/ui/app.py
    templates/
      login.html
      list.html
      detail.html    # trang xem 1 file, nhúng PDF inline
    static/
      style.css
    Dockerfile       # chạy uvicorn, không cần Node
    tests/
      test_viewer.py # xem mục 2.6
```

Không đặt code viewer vào `~/data/anonymized`, không đặt vào `src/ui`.
Ở Gói 1, chỉ tạo và sửa trong `viewer/`, không sửa nội dung trong `anonymizer/`
(trừ khi cần sửa link do đổi tên ở mục 1.1, và việc đó đã làm ở bước chuẩn bị).

### 2.3. Công nghệ — dùng lại stack đã có trong repo, không thêm stack mới

- Python 3.12, FastAPI, Jinja2, Uvicorn, bcrypt — đúng phiên bản và cách cài trong `src/ui/README.md`.
- Không dùng React, Next.js, Node ở production.
- Chạy local lần đầu theo đúng mẫu `src/ui/README.md`, nhưng đứng trong thư mục viewer:
  tạo venv riêng cho viewer, cài dependency, rồi chạy
  ```powershell
  cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize\ui\viewer
  uvicorn app:app --reload --host 127.0.0.1 --port 8002
  ```
  Port 8002 là để không đụng port 8000 (anonymize API) và 8001 (recruiter UI).
  Viewer là app FastAPI riêng, không import API anonymize, không dùng chung database với recruiter UI.

### 2.4. Cấu hình — chỉ qua biến môi trường, không hardcode, không commit secret

| Biến | Ý nghĩa | Ví dụ local |
|---|---|---|
| `VIEWER_DATA_DIR` | Thư mục chứa CV đã che mà viewer được đọc | `C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\data\test-viewer` local, `/data/anonymized` trong Docker |
| `VIEWER_USERNAME` | Tài khoản đăng nhập duy nhất | Lấy từ `.env`, không ghi vào code |
| `VIEWER_PASSWORD_HASH` | Mật khẩu đã hash bằng bcrypt | Tạo bằng script hash 1 lần, chỉ lưu hash vào `.env`, không lưu mật khẩu gốc |
| `VIEWER_SESSION_SECRET` | Khóa ký session cookie | Chuỗi ngẫu nhiên dài, chỉ trong `.env` |

Không commit `.env`, không commit hash kèm mật khẩu gốc, không commit key, token.
File `.env` mẫu (nếu cần) chỉ ghi tên biến, để trống giá trị, và đặt tên là `.env.example`.

### 2.5. Route và hành vi — bắt buộc

1. `GET /login` — form đăng nhập, chưa đăng nhập thì mọi route dưới đều redirect về đây.
2. `POST /login` — kiểm tra bcrypt, đúng thì tạo session cookie `HttpOnly`, `SameSite=Lax`
   (bật `Secure` sau khi có HTTPS, bản này chưa có HTTPS nên chưa bật, nhưng code phải có chỗ bật bằng biến môi trường).
   Sai thì báo lỗi chung, không tiết lộ là sai tài khoản hay sai mật khẩu.
3. `POST /logout` — xóa session.
4. `GET /` — danh sách file đã che, chỉ khi đã đăng nhập. Mỗi dòng hiện:
   tên file (UUID), dung lượng, ngày giờ file được đẩy lên (lấy từ thời gian sửa file `mtime`),
   nút Xem và nút Tải xuống. Nếu thư mục trống thì hiện rõ "Chưa có file đã che nào",
   đó là trạng thái đúng, không phải lỗi.
   Chỉ hiện mode blind/normal hoặc kết quả leak-test nếu thông tin đó có sẵn trong tên file
   hoặc file metadata kèm theo. Nếu không có, thì bỏ cột đó, **không bịa** mode hay kết quả.
5. `GET /cv/{filename}` — xem inline 1 file PDF, chỉ khi đã đăng nhập.
6. `GET /cv/{filename}/download` — tải file đã che về, chỉ khi đã đăng nhập.
7. `GET /health` — trả về `{"status": "ok"}`, không lộ danh sách file, không cần đăng nhập cũng được,
   chỉ để kiểm tra service còn sống.

Bảo vệ bắt buộc cho route 5 và 6, thiếu 1 cái là không đạt:

- Chỉ chấp nhận tên file là basename, chỉ file `.pdf` (và các đuôi file đã che mà module anonymize
  thật sự sinh ra, nếu có — kiểm tra trong `src/anonymize`, không tự thêm đuôi lạ).
- Dùng đường dẫn đã resolve rồi kiểm tra `is_relative_to(VIEWER_DATA_DIR)`.
  `../`, đường dẫn tuyệt đối, symlink trỏ ra ngoài đều phải bị chặn, trả 404 chung, không lộ đường dẫn thật.
- File không được phục vụ bằng thư mục static public. Phải qua route đã kiểm tra đăng nhập,
  rồi mới trả file bằng `FileResponse`. Không mount `VIEWER_DATA_DIR` thành static public.
- Không có route liệt kê thư mục, không có route upload, không có route xóa, không có route xem CV gốc.
- Log chỉ ghi tên file UUID, thời gian, kết quả, không ghi nội dung CV, không ghi PII.

Ví dụ luồng đúng, dùng để test tay:

```text
Mở http://127.0.0.1:8002/ khi chưa đăng nhập -> redirect về /login
Đăng nhập sai -> báo lỗi chung, vẫn ở /login
Đăng nhập đúng -> danh sách trống -> "Chưa có file đã che nào"
Copy 1 file PDF đã che tổng hợp (xem mục 4) vào thư mục test -> refresh -> danh sách hiện 1 dòng
Bấm Xem -> PDF hiện inline trong trang detail
Bấm Tải xuống -> file tải về, mở ra vẫn là bản đã che
Gõ tay URL /cv/../secret.pdf -> bị chặn, không lộ file ngoài thư mục
Đăng xuất -> mở lại / -> redirect về /login
```

### 2.6. Test bắt buộc cho Gói 1

Viết test trong `src/anonymize/ui/viewer/tests/test_viewer.py`, dùng file tổng hợp, không dùng CV thật:

- Chưa đăng nhập mà mở `/` thì redirect về `/login`.
- Đăng nhập sai thì không vào được.
- Đăng nhập đúng thì xem được danh sách.
- `../`, đường dẫn tuyệt đối, file ngoài thư mục đều bị chặn.
- File không phải PDF (ví dụ `.csv`, đặt tên mapping giả) bị từ chối, không phục vụ.
- File trong thư mục thì xem inline và tải xuống được, nội dung trả về đúng file đó.

Chạy test local và ghi kết quả vào mô tả PR. Không merge khi test đỏ.

### 2.7. Deploy lên EC2 — chỉ làm sau khi PR Gói 1 đã merge

Không deploy bằng cách copy code tay lên EC2. Chỉ deploy bằng `git pull`:

```bash
# Trên EC2, trong ~/cv-anonymizer
git switch main
git pull --ff-only origin main
ls src/anonymize/ui/viewer
```

Tạo file compose riêng cho viewer trên EC2, không sửa compose local mặc định một cách bừa bãi.
Ví dụ `docker-compose.viewer.yml` (đặt cạnh `docker-compose.yml`, commit vào repo nếu nó không chứa secret):

```yaml
services:
  viewer:
    build:
      context: src/anonymize/ui/viewer
      dockerfile: Dockerfile
    restart: unless-stopped
    env_file: .env
    environment:
      VIEWER_DATA_DIR: /data/anonymized
    volumes:
      - /home/ec2-user/data/anonymized:/data/anonymized:ro
    ports:
      - "8002:8002"
```

Lưu ý: mount dữ liệu ở chế độ chỉ đọc `:ro`. Viewer không có quyền ghi vào `~/data/anonymized`.

Tạo `.env` trên EC2 bằng tay (không commit, không gửi qua chat):

- `VIEWER_USERNAME`, `VIEWER_PASSWORD_HASH`, `VIEWER_SESSION_SECRET`, `VIEWER_DATA_DIR=/data/anonymized`.
- Tạo hash bằng script bcrypt local, chỉ copy hash sang EC2, không copy mật khẩu gốc qua chat.

Chạy và kiểm tra trên EC2:

```bash
docker compose -f docker-compose.viewer.yml up -d --build
docker compose -f docker-compose.viewer.yml ps
docker compose -f docker-compose.viewer.yml logs --tail 50 viewer
```

Mở security group AWS: thêm rule TCP port 8002, **chỉ từ IP nhà Đạo (`My IP`, dạng `/32`)**,
không mở `0.0.0.0/0` trong bản test này. Sau này có Nginx + HTTPS thì đóng port trực tiếp này lại.

Test trên EC2 bằng 1 file tổng hợp trước, chưa dùng file thật:

```bash
# Từ laptop, copy 1 file PDF đã che TỔNG HỢP (không phải CV thật) lên EC2 để test viewer
scp -i .\cv-key.pem .\cv-da-che-tong-hop.pdf ec2-user@<Elastic-IP-EC2>:~/data/anonymized/
```

Rồi mở `http://<Elastic-IP-EC2>:8002/`, đăng nhập, kiểm tra danh sách, xem inline, tải xuống.
Test xong thì xóa file tổng hợp test đó khỏi `~/data/anonymized` nếu không muốn giữ lại làm mẫu.
Ghi rõ trong PR hoặc báo cáo: viewer đã test trên EC2 chưa, bằng file gì, kết quả gì.

## 3. Gói 2 — Nút đẩy CV đã che từ server công ty lên AWS (làm sau Gói 1)

### 3.1. Nút nằm ở đâu

Nút nằm trên trang quản lý nội bộ của server công ty, tức là
`src/anonymize/ui/anonymizer/storage.html` (sau khi dời ở mục 1.1),
cạnh các nút quản lý job đã có. Trang này hiện gọi `/storage/jobs` để liệt kê job,
có nút xóa riêng cho file gốc, file đã che, hoặc cả job.

Thêm 1 nút duy nhất: **"Đẩy lên AWS"**, đặt ở mỗi dòng job (hoặc mỗi dòng file đã che,
tùy theo cấu trúc dòng mà `storage.html` thật sự đang render — theo cấu trúc thật, không tạo trang mới).

Quy tắc hiển thị nút, bắt buộc:

- Chỉ bật nút khi job/file đã ở trạng thái DONE (đã che xong).
- Job chưa DONE, đang chạy, hoặc FAILED thì nút bị disable, không bấm được.
- Nút này khác với nút "Đẩy lên Drive" đã có trong `storage.html` và đang bị disable
  vì chưa có tích hợp Drive. Không sửa, không bật nút Drive. Nút AWS là nút mới, riêng biệt.

Frontend chỉ làm 1 việc: khi bấm nút, gọi backend của server công ty.
Frontend **không được** giữ key AWS, token AWS, mật khẩu, đường dẫn key.
Frontend **không được** gọi trực tiếp sang AWS từ trình duyệt.

### 3.2. Backend — endpoint mới, đặt cạnh code storage thật

Tìm file API thật bằng chuỗi `/storage/jobs` trong `src/anonymize`, rồi thêm endpoint mới cạnh đó,
theo cùng phong cách code của file đó. Ví dụ tên route (nếu route thật dùng tiền tố khác thì theo route thật):

```text
POST /storage/push
Body: { "job_id": "<job-id-thật>" }
```

Backend làm theo đúng thứ tự sau, thiếu bước là không đạt:

1. Tìm job theo `job_id`. Job không tồn tại thì trả lỗi, không đẩy gì.
2. Chỉ lấy file trong thư mục CV đã che của job đó, tức là dưới `data/private/cv/anonymized/`
   (đường dẫn thật trên server công ty, theo `README_SERVER.md`).
   Dùng đường dẫn resolve + `is_relative_to` để chặn file ngoài thư mục.
3. Chỉ đẩy file khi job đã DONE. Job chưa DONE thì từ chối, không đẩy file dở dang.
4. Từ chối tuyệt đối, không có ngoại lệ: file CV gốc (`data/private/cv/raw/`), file mapping
   (`data/private/cv/audit/anonymize-mapping.csv` và mọi file `*mapping*.csv`), mọi file ngoài
   thư mục đã che, mọi file không phải là output đã che của module anonymize.
5. Với mỗi file đã che, gửi sang AWS bằng SCP, do backend chạy (xem mục 3.3).
6. Sau khi gửi, kiểm tra checksum: tính `sha256` ở server công ty, chạy `sha256sum` ở AWS qua SSH,
   so sánh 2 giá trị. Chỉ khi khớp thì mới đánh dấu file đó là đã đẩy thành công.
7. Trả về kết quả theo từng file, không gộp chung thành 1 chữ "thành công" mơ hồ:

```json
{
  "job_id": "job-123",
  "results": [
    { "filename": "a1b2c3d4-uuid.pdf", "status": "pushed", "sha256": "abc..." },
    { "filename": "e5f6g7h8-uuid.pdf", "status": "skipped_already_pushed", "sha256": "def..." },
    { "filename": "i9j0k1l2-uuid.pdf", "status": "failed", "error": "checksum mismatch" }
  ]
}
```

8. File lỗi không chặn file khác. Nút đẩy lại chỉ đẩy lại các file `failed`, không đẩy lại toàn bộ.
9. Ghi audit log cho mỗi lần đẩy, vào file log runtime (ví dụ `push_log.jsonl` trong thư mục runtime,
   hoặc bảng log nếu hệ thống job đã có bảng log — theo hệ thống thật, không tạo bảng mới nếu không cần):
   `job_id`, tên file UUID, `sha256`, thời gian đẩy, người bấm, kết quả từng file.
   Log không chứa nội dung CV, không chứa PII, không chứa key, không chứa token.
10. **Không xóa file ở server công ty sau khi đẩy, trong bản này.**
    Chỉ xóa sau khi Đạo đã mở viewer trên AWS và xác nhận bằng mắt là đủ file, và Đạo ra lệnh xóa riêng.
    Việc xóa là 1 task khác, không nằm trong Gói 2.

### 3.3. Cách gửi file — SCP, backend chạy, không qua trình duyệt

Dùng SCP làm phương án v1, vì nó dễ hiểu và tách biệt với viewer (viewer vẫn chỉ đọc, không nhận upload):

- Backend chạy lệnh `scp` bằng subprocess, với key và host lấy từ biến môi trường của server công ty,
  không hardcode trong code, không để trong frontend.
- Các biến môi trường trên server công ty (tạo bằng tay, không commit, không gửi qua chat):

```text
PUSH_AWS_HOST=<Elastic-IP-EC2>
PUSH_AWS_USER=ec2-user
PUSH_AWS_DIR=/home/ec2-user/data/anonymized
PUSH_KEY_PATH=/home/devops/.ssh/company-push-key
```

- Lệnh SCP tương đương (backend chạy, không phải Đạo gõ tay mỗi lần):

```bash
scp -i /home/devops/.ssh/company-push-key \
  data/private/cv/anonymized/<uuid>.pdf \
  ec2-user@<Elastic-IP-EC2>:/home/ec2-user/data/anonymized/
```

- Tính idempotent (đẩy trùng không nhân đôi, không ghi đè bừa):
  Trước khi gửi, kiểm tra ở AWS xem file cùng tên đã có chưa và `sha256` có khớp không.
  Nếu đã có và khớp thì bỏ qua, trả `skipped_already_pushed`, không gửi lại.
  Nếu đã có nhưng `sha256` khác thì không ghi đè im lặng, trả `failed` với lỗi rõ ràng,
  để Đạo kiểm tra tay xem file nào mới là đúng.
- Lỗi host key: lần đầu SSH tới IP mới sẽ hỏi host key. Người vận hành thêm host key bằng tay 1 lần
  bằng lệnh SSH thường, code không tự động chấp nhận host key lạ một cách mù quáng.
  Nếu host key chưa có, backend trả lỗi rõ ràng, không đẩy lén.

### 3.4. Chuẩn bị 1 lần trước khi test nút — làm tay, không code tự làm

Làm đúng thứ tự này, trên đúng máy được ghi:

1. Trên server công ty, tạo key đẩy **riêng**, không copy key laptop sang:
   ```bash
   ssh-keygen -t ed25519 -C "company-push"
   # Bấm Enter để dùng đường dẫn mặc định, đặt tên riêng cho key đẩy, ví dụ company-push-key
   ```
   Key laptop `cv-key.pem` **không bao giờ** được copy lên server công ty.
2. Trên EC2, thêm public key của key đẩy vào `~/.ssh/authorized_keys` của user `ec2-user`
   (chỉ thêm dòng `.pub`, không gửi private key qua chat, không commit key).
3. Trên server công ty, tìm IP công khai chiều ra của nó:
   ```bash
   curl ifconfig.me
   ```
   Lấy IP đó, vào AWS Security Group của EC2, thêm rule SSH port 22 cho IP đó dạng `/32`,
   **giữ nguyên** rule SSH từ IP nhà Đạo. Không mở SSH `0.0.0.0/0`.
4. Test SCP bằng tay với 1 file đã che **tổng hợp** trước, chưa dùng file thật:
   ```bash
   scp -i ~/.ssh/company-push-key data/private/cv/anonymized/<file-tong-hop>.pdf ec2-user@<Elastic-IP-EC2>:~/data/anonymized/
   ```
   Mở viewer trên AWS, thấy file đó thì mới bật nút cho file thật.
   Test tay thành công thì mới test nút trên giao diện.

### 3.5. Test bắt buộc cho Gói 2

Dùng file tổng hợp và mock SCP/SSH trong unit test, không dùng AWS thật trong unit test:

- Job DONE thì đẩy được, checksum khớp thì đánh dấu pushed.
- Job chưa DONE thì bị từ chối, không có file nào được gửi.
- File gốc, file mapping, file ngoài thư mục đã che đều bị từ chối, không được gửi.
- File đã có sẵn ở AWS với cùng `sha256` thì bị bỏ qua, trả `skipped_already_pushed`, không gửi lại.
- File gửi lỗi hoặc checksum lệch thì trả `failed`, không đánh dấu pushed, các file khác vẫn đẩy được.
- Frontend: nút disable khi job chưa DONE, frontend không chứa key/token (kiểm tra bằng `git grep` cho
  tên biến key/token trong file HTML/JS, phải không có).
- Test tay cuối: bấm nút trên `anonymizer/storage.html` với 1 job tổng hợp, mở viewer trên AWS, thấy file,
  kiểm tra audit log có đủ `job_id`, tên file, `sha256`, thời gian, kết quả.

## 4. Dữ liệu test — chỉ dùng file tổng hợp, không bao giờ dùng CV thật trong code/test

- Tạo 1 file PDF đã che tổng hợp để test viewer và test nút đẩy, ví dụ nội dung chỉ có các tag
  `[FULL_NAME]`, `[EMAIL]`, `[PHONE]`, không có tên, số, email thật của ai.
- Đặt file test tổng hợp trong thư mục test/fixture của repo, hoặc tạo bằng script test, không đặt trong `data/private/`.
- Không commit, không đưa lên GitHub, không đưa vào log: CV thật, PII thật, `data/private/`,
  file mapping, `.env`, private key, token, mật khẩu.
- Trước khi commit, chạy và kiểm tra tay:
  ```powershell
  git status
  git diff --check
  git diff --cached
  ```
  Chỉ stage đúng file code đã sửa. Nếu `git status` hiện file dữ liệu, file `.env`, file key thì dừng lại,
  bỏ stage file đó, không commit.

## 5. Quy trình làm việc và nộp bài — theo đúng repo

Làm theo đúng `README.md`, `AGENTS.md`, `CONTRIBUTING.md`:

```powershell
# Bắt đầu Gói 1
git switch main
git pull --ff-only origin main
git switch -c feature/aws-viewer

# ... code Gói 1, chạy test ...

git status
git diff --check
git add <file-da-sua>
git commit -m "feat: viewer CV da che chi xem tren AWS"
git push -u origin feature/aws-viewer
```

Mở PR vào `main`, trong mô tả PR ghi đủ 4 mục theo `AGENTS.md`:

1. Vấn đề/task đã xử lý (Gói 1 hay Gói 2).
2. File và hành vi đã thay đổi.
3. Lệnh test đã chạy và kết quả.
4. Rủi ro hoặc việc Đạo cần kiểm tra tay (ví dụ: cần tạo `.env` trên EC2, cần mở SG port 8002, cần test SCP tay).

Chờ Đạo review và merge. **Không tự merge.** Sau khi merge, Đạo lên EC2 chạy `git pull` và test theo mục 2.7.
Test EC2 xong thì mới bắt đầu Gói 2, với branch mới từ `main` mới nhất:

```powershell
git switch main
git pull --ff-only origin main
git switch -c feature/aws-push-from-company
```

Tương tự, mở PR Gói 2, chờ merge, rồi mới test nút trên server công ty theo mục 3.4 và 3.5.

## 6. Checklist nghiệm thu — cả 2 gói đều phải đạt mới coi là xong

### Gói 1 — Viewer

- [ ] Chưa đăng nhập thì không xem được danh sách hay file nào.
- [ ] Đăng nhập đúng thì xem được danh sách, xem inline, tải xuống.
- [ ] Thư mục trống thì hiện "Chưa có file đã che nào", không báo lỗi.
- [ ] `../`, đường dẫn tuyệt đối, symlink ra ngoài, file mapping đều bị chặn.
- [ ] Không có route upload, anonymize, scoring, xóa, đăng ký.
- [ ] Dữ liệu mount chỉ đọc `:ro`, viewer không ghi vào `~/data/anonymized`.
- [ ] Test viewer chạy xanh, PR có đủ 4 mục mô tả, Đạo merge xong, EC2 `git pull` thấy `src/anonymize/ui/viewer`, mở bằng Elastic IP port 8002 xem được file tổng hợp.
- [ ] Trên AWS chỉ chạy viewer, không chạy API anonymize, không phục vụ thư mục `anonymizer/`.

### Gói 2 — Nút đẩy

- [ ] Nút "Đẩy lên AWS" chỉ bật khi job DONE, nằm trên `anonymizer/storage.html`, không động vào nút Drive.
- [ ] Frontend không chứa key/token, không gọi trực tiếp sang AWS.
- [ ] Backend chỉ đẩy file đã che dưới `data/private/cv/anonymized/`, từ chối file gốc và mapping.
- [ ] Checksum khớp mới đánh dấu pushed, file trùng thì skip, file lỗi thì báo riêng, không chặn file khác.
- [ ] Audit log đủ `job_id`, tên file UUID, `sha256`, thời gian, kết quả, không có PII/key.
- [ ] Không xóa file ở server công ty sau khi đẩy.
- [ ] Test tay: bấm nút với job tổng hợp, mở viewer trên AWS thấy file, checksum khớp, log đủ.

Nếu 1 mục trong checklist chưa đạt, ghi rõ trong PR là chưa đạt và vì sao, không ghi là đã xong.
