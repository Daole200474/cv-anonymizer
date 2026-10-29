# Đề xuất: API che CV cho sếp test + nơi lưu trữ
- Trang thai: proposed
- Ngay: 2026-10-29
- Doi tuong doc: Dao, Nguoi review
- Pham vi: De xuat API va storage cho dot boss-test. File nay KHONG la ADR accepted.
- File lien quan: [Boss-test map](README.md), [Tracking plan](tracking-plan.md)

- Ngày: 2026-10-26
- Repo: `Daole200474/cv-anonymizer` (private, đã kiểm tra ngày 2026-10-26)
- Phạm vi bản này: **chỉ bước anonymize**. Chưa làm extract, chưa làm scoring, chưa làm UI recruiter.
- Cơ sở hiện có trong repo (không viết lại core):
  - CLI: `cv-anonymize anonymize "<ten-file>"` cho 1 CV, `cv-anonymize anonymize-all` cho toàn bộ thư mục.
  - Input: PDF hoặc DOCX trong `data/private/raw/`; output: PDF đã che trong `data/private/anonymized/`, tên file là UUID.
  - Mặc định che: tên, email, SĐT, URL cá nhân, địa chỉ, ngày sinh, giới tính, CCCD/CMND, vùng ảnh/QR, tên người tham chiếu — theo tag ngữ nghĩa ADR-005 (`[FULL_NAME]`, `[+84_PHONE]`, ...). Ngày sinh và giới tính có thể điều chỉnh bằng policy.
  - CV scan (ảnh): OCR local, nếu độ tin cậy thấp hoặc chưa review thủ công thì **fail-closed, không xuất file**.

## 1. Luồng sếp test (đơn giản nhất)

```text
Sếp upload 1 hoặc nhiều CV (PDF/DOCX)
  → API tạo job, đổi tên file gốc thành UUID ngay khi nhận
  → Chạy anonymize (giữ nguyên core hiện tại, chỉ bọc API bên ngoài)
  → Sếp / Đạo / Ninh tải về CV đã che (PDF, tên UUID) hoặc tải 1 file ZIP
  → Đem file đã che sang bước extract sau này
```

CV gốc **không** đi sang bước extract, **không** commit lên Git, **không** trả lại qua API download chung với file đã che.

## 2. API v1 tối thiểu (đề xuất FastAPI — Python, hợp với repo hiện tại)

| Endpoint | Dùng để làm gì |
|---|---|
| `POST /jobs` (multipart, 1..N file) | Upload CV + chọn policy che. Trả về `job_id`. |
| `GET /jobs/{job_id}` | Xem trạng thái: `QUEUED / PROCESSING / DONE / REVIEW_REQUIRED / FAILED`, kèm số file thành công / lỗi. |
| `GET /jobs/{job_id}/files` | Liệt kê file đã che (tên UUID, dung lượng). |
| `GET /jobs/{job_id}/download` | Tải ZIP toàn bộ file đã che của job. |
| `GET /jobs/{job_id}/download/{file_id}` | Tải 1 file đã che. |
| `DELETE /jobs/{job_id}` | Xóa job + CV gốc + file đã che (dọn sau khi test xong). |
| `GET /health` | Kiểm tra API sống hay không. |

Vì sao cần job bất đồng bộ thay vì trả file ngay trong 1 request:
- Upload nhiều CV + PDF scan OCR có thể chạy lâu, request HTTP sẽ timeout.
- Sếp upload xong có thể đóng tab, quay lại tải sau.
- File nào lỗi (VD: scan chưa đủ tin cậy) không làm hỏng cả lô — job báo riêng từng file.

Ví dụ `POST /jobs` (form-data):
- `files`: 1..N file PDF/DOCX, giới hạn đề xuất: mỗi file ≤ 20MB, mỗi job ≤ 50 file cho bản test.
- `redact_school`: true/false — **bắt buộc chọn rõ, không dùng default ngầm** (xem mục 5).
- `redact_company`: true/false — **bắt buộc chọn rõ**.

Ví dụ response `GET /jobs/{job_id}`:
```json
{
  "job_id": "uuid",
  "status": "DONE",
  "policy": {"redact_school": false, "redact_company": false, "redact_dob": true, "redact_gender": true},
  "files": [
    {"file_id": "uuid", "status": "DONE"},
    {"file_id": "uuid", "status": "REVIEW_REQUIRED", "reason": "scan OCR confidence thấp, cần review thủ công"}
  ]
}
```

Trạng thái `REVIEW_REQUIRED` là bắt buộc giữ lại từ CLI hiện tại: CV scan không được tự động xuất file khi chưa review.

## 3. So sánh nơi lưu trữ sếp gợi ý

### MinIO — KHUYẾN NGHỊ CHO BẢN TEST
- Là object storage tự host, **tương thích API S3** (dùng thư viện S3 là chạy được).
- Ưu: miễn phí bản open-source, dữ liệu ở trong máy chủ của công ty/nhóm, không tính phí theo GB, presigned URL để tải có hạn, dễ chạy bằng Docker 1 lệnh, sau này chuyển sang S3 gần như không đổi code.
- Nhược: nhóm phải tự vận hành: backup, cập nhật, phân quyền, giám sát ổ đĩa. Không có sẵn độ bền 11 số 9 như cloud.
- Phù hợp nhất khi: sếp test nội bộ, CV là dữ liệu nhạy cảm, chưa muốn đưa lên cloud, số lượng test chưa lớn.

### Amazon S3 — KHUYẾN NGHỊ CHO BẢN CHÍNH THỨC NẾU ĐI XA
- Ưu: managed, bền, IAM + bucket policy + mã hóa SSE-S3/KMS chặt, presigned URL, lifecycle tự xóa, CloudTrail audit, scale không cần lo ổ đĩa.
- Nhược: tốn phí lưu trữ + request + egress, dữ liệu ra khỏi mạng nội bộ (chọn region `ap-southeast-1` Singapore cho gần VN), cần tài khoản AWS + quy trình duyệt chi phí/bảo mật của công ty.
- Phù hợp khi: đã qua test, lượng CV lớn, nhiều người dùng, cần audit và SLA.

### Google Drive — KHÔNG DÙNG LÀM BACKEND CHO API
- Ưu duy nhất: sếp quen dùng, upload/tải thủ công rất dễ, chia sẻ link nhanh.
- Nhược quyết định: không phải object storage cho hệ thống — quota API, quản lý file ID/version rối, khó phân quyền theo job, khó lifecycle tự xóa, khó audit ai tải file nào, dễ lẫn CV gốc và CV đã che trong cùng 1 folder, link share sai 1 click là lộ.
- Kết luận: chỉ dùng Drive làm **cách đưa file thủ công tạm thời** (VD: sếp gửi CV qua Drive rồi nhóm nạp vào API), không để API đọc/ghi trực tiếp Drive làm kho chính.

### Kết luận chọn
1. **Test ngay: MinIO** (chạy local/Docker trong mạng công ty hoặc 1 VPS riêng của nhóm).
2. **Nếu sau test mà đi production: chuyển sang S3** — vì API MinIO đã tương thích S3, code upload/download gần như giữ nguyên, chỉ đổi endpoint + credential.
3. Drive chỉ là phương tiện gửi file thủ công, không phải kho hệ thống.

## 4. Cách chia bucket / thư mục (áp dụng cho cả MinIO lẫn S3)

```text
cv-raw/         CV gốc, private tuyệt đối, KHÔNG public, KHÔNG presigned dài hạn
cv-anonymized/  CV đã che, chỉ tải qua presigned URL ngắn hạn, theo job
cv-review/      (nếu có) artifact review CV scan, nội bộ nhóm, không chia cho sếp
```

Quy tắc bắt buộc:
- Tên file trong mọi bucket đều là UUID. Tên file gốc (VD: `CV_NguyenVanA.pdf`) có thể tự nó lộ tên → chỉ lưu tên gốc trong metadata nội bộ có kiểm soát, hoặc không lưu.
- `mapping.csv` / bảng map UUID ↔ thông tin gốc (nếu có) **không nằm chung bucket tải về**, không trả qua API download, có thời hạn tự hủy (theo tinh thần Điều 16 NĐ 13/2023 đã ghi trong QA vòng 1).
- Bucket `cv-raw` và `cv-anonymized` tách hẳn nhau. API download chỉ được trỏ vào `cv-anonymized`.
- Bật versioning + mã hóa at-rest (MinIO: SSE-S3; S3: SSE-S3/KMS) và chặn public access ở cấp bucket.
- Retention đề xuất cho bản test: CV gốc tự xóa sau 7 ngày hoặc ngay khi sếp xác nhận đã tải file đã che; file đã che giữ theo thỏa thuận với sếp, mặc định 30 ngày rồi xóa nếu job đã DONE và đã tải.

## 5. Điểm chưa chốt — API không được giấu

ADR-006 vẫn đang `proposed`, chưa có quyết định của Đạo:
- ADR-001 (đã chốt): giữ tên trường + tên công ty để phục vụ scoring.
- Implement hiện tại: mặc định `redact_school=true`, `redact_company=true`.

Vì vậy API v1 **không được chọn ngầm 1 default rồi giấu đi**. Mỗi job phải:
- Bắt buộc người upload chọn `redact_school` / `redact_company` rõ ràng.
- Trả lại policy đã dùng trong response job, để kết quả test đọc được là "che theo cấu hình nào".
- Gợi ý cho bản test che thuần túy: nếu sếp chỉ test độ sạch của che (không test scoring), chọn che hết cũng được; nếu sau đó muốn test scoring, phải chạy lại job với `redact_school=false, redact_company=false`, vì điểm sẽ khác nhau nếu chấm trên bản đã che (đúng vấn đề ADR-006 cảnh báo).

## 6. Bảo mật tối thiểu trước khi đưa sếp dùng

- [ ] API không public internet nếu chưa cần — chạy trong mạng nội bộ/VPN, hoặc ít nhất có API key riêng cho sếp, không dùng chung key nhóm.
- [ ] Không log nội dung CV, không log PII; log chỉ có `job_id`, `file_id` (UUID), trạng thái, thời gian.
- [ ] Giới hạn loại file (chỉ PDF/DOCX), dung lượng, số file/job để tránh upload file lạ làm nghẽn server.
- [ ] Sau khi test: chạy checklist rò rỉ trên 2–3 CV thật — tìm lại tên, SĐT, email, địa chỉ, CCCD trong text layer của PDF đã che (không chỉ nhìn bằng mắt).
- [ ] Test trước bằng CV synthetic, rồi mới đưa CV thật của công ty vào.

## 7. Triển khai gợi ý (bản test, 1 máy Docker)

```text
docker-compose: api (FastAPI + worker anonymize) + minio (1 bucket set như mục 4)
API gọi thẳng hàm anonymize hiện có trong src/anonymize, không copy code sang chỗ khác.
```

Thứ tự làm đề xuất cho team implement:
1. Tách hàm anonymize hiện tại thành hàm gọi được từ Python (nếu CLI đang gắn chặt vào lệnh) — API chỉ gọi hàm đó.
2. Làm `POST /jobs` + worker + `GET /jobs` + download ZIP, chạy với MinIO local.
3. Thêm auth API key + retention/xóa + checklist rò rỉ.
4. Ghi ADR mới (VD: ADR-007: API + storage) vào `docs/decisions/` của repo, ghi rõ: chọn MinIO cho test, S3 cho production, Drive không làm backend.

## 8. Câu hỏi cần sếp / Đạo chốt trước khi code

1. Chạy API ở đâu: máy trong mạng công ty, VPS riêng, hay máy của Đạo? — Lưu ý: đây là câu hỏi về **máy chạy chương trình API**, khác với câu hỏi **chỗ lưu file** (MinIO/S3/Drive). MinIO cũng cần 1 máy để chạy; S3 là kho trên cloud, API ở máy khác vẫn gọi tới được. — **CẬP NHẬT 2026-10-26: sếp cấp SSH tới server nội bộ 192.168.1.185 (IP LAN, chỉ vào được từ trong mạng công ty/VPN). Đây chính là phương án "máy trong công ty sếp", phù hợp nhất cho CV thật. Đã có tài khoản + mật khẩu SSH (user `devops`, host `cv-anonymizer`). Kiểm tra máy ngày 2026-10-26: Ubuntu 24.04.5 LTS x86_64, CHƯA có Docker, ổ `/` 30G (còn trống 27G), RAM 3.8Gi (còn 3.4Gi, không có swap), 2 CPU. Kết luận: đủ cho bản test lô nhỏ, nhưng phải cài Docker trước, chạy job tuần tự/ít song song, và theo dõi ổ đĩa vì MinIO + dữ liệu sẽ ăn chung ổ `/` 30G này.**
2. Sếp test bằng CV thật luôn hay test CV synthetic trước rồi mới CV thật? — **ĐÃ CHỐT 2026-10-26: sếp cho CV thật vào test luôn.**
3. CV gốc giữ bao lâu sau khi đã có file đã che (đề xuất: xóa ngay khi sếp xác nhận đã tải + kiểm tra file đã che xong, tối đa 7 ngày)? — "Giữ bao lâu" = thời hạn hệ thống tự động xóa CV gốc. Giữ gốc chỉ để chạy lại khi che sai/đổi policy; giữ càng lâu càng rủi ro rò rỉ và càng trái tinh thần ẩn danh.
4. Policy mặc định sếp muốn test trước: che cả trường + công ty (blind), hay giữ trường + công ty (để sau này scoring)? — **ĐÃ CHỐT 2026-10-26 cho lần test đầu: che cả trường + công ty.** Đây là test độ sạch của che, chưa phải test scoring — vì chấm điểm trên bản đã che trường/công ty sẽ mất đúng input theo ADR-001.

## 9. Bổ sung 2026-10-26: UI, Cloudflare, OVHcloud, "japc"

- **API có cần giao diện hiển thị không? Có.** API chỉ là "bếp", không có mặt tiền. Sếp không chuyên kỹ thuật sẽ khó test bằng curl/Postman. Bản test chỉ cần UI tối thiểu: form upload, chọn policy che, xem trạng thái job, nút tải ZIP/từng file. FastAPI tự sinh sẵn Swagger UI ở `/docs` để test API, nhưng đó là giao diện kỹ thuật, không thay cho UI cho sếp. UI recruiter đầy đủ (xem CV + điểm + lọc) là bước 5 của pipeline luận văn, làm sau.
- **Cloudflare — liên quan có điều kiện.** Cloudflare Tunnel (free) giúp đưa server nội bộ 192.168.1.185 ra internet an toàn mà không cần mở port hay có IP public, kèm HTTPS/DNS miễn phí. Chỉ cần nếu sếp muốn test từ ngoài mạng công ty (VD: ở nhà). Nếu chỉ test trong công ty thì không cần.
- **OVHcloud — thay thế cho server, không cần thêm.** OVHcloud là nhà cung cấp cloud (VPS/máy chủ) như AWS, có gói rẻ/trial "free" nhưng giới hạn và thường đặt ở châu Âu. Vì đã có server nội bộ của công ty, đưa CV thật lên OVH lúc này là thừa và còn thêm rủi ro dữ liệu ra nước ngoài. Chỉ cân nhắc nếu sau này muốn chạy public 24/7 ngoài công ty.
- **"japc" — chưa xác định được.** Không phải tên công cụ chuẩn trong stack API/lưu trữ/hosting này. Cần hỏi lại sếp chính tả/tên đầy đủ/link, có thể là nghe nhầm hoặc tên hệ thống nội bộ của công ty. Đừng đoán rồi đưa vào kiến trúc.
