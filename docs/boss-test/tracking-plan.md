# Nhiệm vụ giao cho team implement: API + UI test che CV
- Trang thai: accepted
- Ngay: 2026-10-29
- Doi tuong doc: AI implement, Nguoi review
- Pham vi: Scope va acceptance checklist cho boss-test. File nay KHONG la implementation code.
- File lien quan: [Boss-test map](README.md), [UI spec](ui-spec.md)

- Ngày giao: 2026-10-26
- Người chốt: Đạo. Sếp test trong công ty, không test ở nhà.
- Đọc kỹ file này rồi mới code. Đừng tự đổi policy, storage hay phạm vi.

## 1. Bối cảnh — code đã có gì, chưa có gì

- Repo: `Daole200474/cv-anonymizer` (private). Chỉ bước anonymize là chạy được.
- Core hiện có, KHÔNG viết lại: CLI `cv-anonymize anonymize "<file>"` (1 CV) và `anonymize-all` (cả thư mục), input PDF/DOCX, output PDF đã che tên file UUID, che bằng semantic tag theo ADR-005 (`[FULL_NAME]`, `[+84_PHONE]`, ...).
- CV scan: OCR local, nếu độ tin cậy thấp hoặc chưa review thủ công thì fail-closed, không xuất file.
- Bản test local hiện đã có API/UI và storage S3-compatible (RustFS) trong Docker Compose; các mục triển khai production vẫn cần kiểm tra riêng trên server.

## 2. Server đã sẵn sàng tới đâu

- Server nội bộ công ty: `192.168.1.185`, user `devops`, host `cv-anonymizer`.
- Ubuntu 24.04.5 LTS x86_64, Docker 29.9.2, Compose v5.6.1 (đã test hello-world ok).
- Ổ `/` 30G (còn ~27G), RAM 3.8Gi, 2 CPU, không có swap → chạy job tuần tự / ít song song, lô nhỏ.
- Code cũ trên server đã xóa sạch, đã clone mới từ GitHub về `/home/devops/cv-anonymizer`.
- Truy cập: chỉ trong mạng công ty. Không cần Cloudflare Tunnel, không cần OVHcloud trong đợt này.

## 3. Làm API — FastAPI, bọc core, không sửa core

Endpoints (đúng tên này):

| Endpoint | Việc |
|---|---|
| `POST /jobs` (multipart, 1..1000 file) | Nhận PDF/DOCX (tối đa 20MB/file, tổng tối đa 1GB/đợt) + policy, trả `job_id`. Đổi tên file gốc thành UUID ngay khi nhận. |
| `GET /jobs/{job_id}` | Trạng thái job + policy đã dùng + trạng thái từng file. |
| `GET /jobs/{job_id}/files` | Liệt kê file đã che. |
| `GET /jobs/{job_id}/download` | Tải ZIP toàn bộ file đã che của job. |
| `GET /jobs/{job_id}/download/{file_id}` | Tải 1 file đã che. |
| `DELETE /jobs/{job_id}` | Xóa job + file đã che của job đó. |
| `GET /health` | Kiểm tra API sống. |

Trạng thái: `QUEUED / PROCESSING / DONE / REVIEW_REQUIRED / FAILED` (FAILED tính theo từng file, không làm hỏng cả lô).
Job chạy ngầm (async worker), UI poll trạng thái, người dùng đóng trang quay lại vẫn xem được.

Policy — bắt buộc, không dùng default ngầm:
- `redact_school`, `redact_company`, `redact_dob`, `redact_gender`: người upload chọn rõ từng cái, response job phải trả lại policy đã dùng.
- Lần test đầu mặc định trên UI: cả bốn policy đều bật (chế độ blind), nhưng người vận hành có thể tắt từng trường trước khi gửi.
- Luôn che: họ tên, SĐT, email, CCCD/CMND, địa chỉ chi tiết, ảnh chân dung, tên người tham chiếu. Ngày sinh và giới tính được điều khiển bằng `redact_dob` và `redact_gender`.
- Lưu ý: chế độ blind này chỉ để test độ sạch của che, CHƯA dùng để chấm điểm — vì chấm điểm cần tên trường + công ty (ADR-001). Đợt test scoring sau này phải chạy lại với chế độ giữ trường + công ty.

## 4. Làm UI — 1 trang, HTML/CSS/JS thuần, FastAPI phục vụ file tĩnh

Tham khảo UI hiện hành tại `../../src/anonymize/ui/index.html` và đặc tả `ui-spec.md`.
- 1 trang, tiếng Việt, 3 khối: Upload → Danh sách job → Ghi chú.
- Upload kéo-thả, chọn nhiều file, hiện tên + dung lượng, xóa từng file trước khi gửi.
- Checkbox policy như mục 3 (`school`, `company`, `dob`, `gender`), ghi rõ chú thích blind vs scoring ngay dưới checkbox.
- Job list: mã job, số file, thời gian, policy đã dùng, trạng thái, nút tải ZIP / từng file, nút xóa job.
- KHÔNG có: nút tải CV gốc, tên file gốc, bảng mapping, nội dung CV hiển thị trong trình duyệt.
- Thông báo lỗi bằng tiếng Việt, nói rõ cách sửa (sai loại file, quá 20MB, quá 50 file, scan cần review).

## 5. Làm MinIO — kho lưu trữ cho đợt test

- Chạy bằng Docker Compose cùng với API: 2 service `api` + `minio` trên cùng server.
- Tạo 2 bucket, tách hẳn nhau:
  - `cv-raw`: CV gốc, private tuyệt đối, không public, không đưa link này cho sếp.
  - `cv-anonymized`: CV đã che, chỉ tải qua API (presigned URL ngắn hạn hoặc qua API download).
- Đặt tài khoản/mật khẩu MinIO mạnh, không để mặc định. Chỉ mở console MinIO (cổng 9001) cho người quản trị trong nội bộ.
- API khởi động phải tự tạo bucket nếu chưa có, hoặc ghi rõ bước tạo bucket thủ công lần đầu.
- Tên file trong bucket đều là UUID. Không lưu tên file gốc dạng lộ tên vào chỗ tải về.
- `.env` chứa key MinIO, API key: chỉ để trên server, KHÔNG commit lên GitHub. Trong repo chỉ có `.env.example`.

## 6. Quy tắc Git và bảo mật — vi phạm là dừng lại

- Làm trên branch riêng, mở Pull Request vào `main`, không push thẳng `main`.
- Không commit: CV thật, file output, `mapping.csv`, `.env`, token, key, file zip cũ.
- Không log nội dung CV hay PII. Log chỉ có `job_id`, `file_id` (UUID), trạng thái, thời gian.
- API không public internet. Chạy trong mạng công ty, có API key riêng cho sếp.
- Sau khi chạy xong, theo dõi ổ đĩa — MinIO + dữ liệu ăn chung ổ `/` 30G.

## 7. Domain nội bộ (song song, nhờ IT, không chờ code xong mới làm)

- Nhờ IT trỏ subdomain (VD: `che-cv.tencongty.vn`) tới `192.168.1.185` trong DNS nội bộ.
- Sếp mở subdomain đó trong công ty là vào UI. Vì chỉ dùng nội bộ nên chưa cần HTTPS qua Cloudflare; `http://` trong LAN cho đợt test là chấp nhận được.

## 8. Tiêu chí xong (Definition of Done)

- [ ] Chạy `docker compose up` trên server là có cả API + MinIO + UI.
- [ ] Sếp upload 1 file và upload nhiều file đều chạy được, tải ZIP về mở được.
- [ ] Job scan OCR thấp trả `REVIEW_REQUIRED` và không xuất file.
- [ ] 1 file lỗi không làm hỏng cả lô.
- [ ] Kiểm tra rò rỉ trên 2–3 CV thật: tìm tên, SĐT, email, CCCD trong text layer của PDF đã che, không còn sót.
- [ ] Test với policy blind (che trường + công ty) đúng như lần test đầu đã chốt.
- [ ] Xóa job thì file đã che của job đó cũng mất.
- [ ] Không có CV thật, key hay `.env` nào lọt vào Git.

## 9. Để sau — đừng làm trong nhiệm vụ này

- Cloudflare Tunnel, OVHcloud, "japc" (chưa xác định là gì).
- Scoring theo JD, UI recruiter đầy đủ (bước 5 của pipeline).
- S3 production (sau này chuyển từ MinIO sang S3 gần như không đổi code vì cùng API S3).
- Retention CV gốc: đề xuất xóa khi sếp xác nhận đã tải xong, tối đa 7 ngày — chờ Đạo/sếp chốt cuối, nhưng code phải có cơ chế xóa theo hạn, đừng hard-code giữ vĩnh viễn.
