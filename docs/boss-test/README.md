# Tài liệu test che CV cho sếp (đợt test bước anonymize)

> Trạng thái: ĐỀ XUẤT, chưa phải code đã chạy. Đọc theo thứ tự dưới đây rồi mới làm.

## Đọc theo thứ tự nào?

1. **NHIEM_VU_API_UI.md** — đọc đầu tiên. Đây là nhiệm vụ giao cho team implement, gồm API, UI, MinIO, quy tắc Git/bảo mật và tiêu chí xong.
2. **DE_XUAT_API_VA_LUU_TRU.md** — đề xuất API + so sánh lưu trữ (MinIO cho test, S3 cho production sau, Drive không làm backend).
3. **GIAO_DIEN_CHE_CV_SPEC.md** — đặc tả giao diện test: 1 trang, upload, policy, trạng thái job, ánh xạ sang API.
4. **giao-dien-che-cv-demo.html** — bản demo giao diện bấm được, dữ liệu giả, chưa nối API thật. Mở bằng trình duyệt để xem luồng, không phải bản chạy thật.

## Quyết định đã chốt cho đợt test này (2026-10-26)

- Sếp test trong công ty, không test ở nhà. Server nội bộ, CV thật không rời khỏi mạng công ty.
- Test bằng CV thật luôn, lô nhỏ trước rồi mới lô lớn.
- Lần test đầu: che cả tên trường + tên công ty (chế độ blind). Chế độ này chỉ để kiểm tra độ sạch của che, chưa dùng để chấm điểm.
- Lưu trữ test: MinIO trên cùng server. API: FastAPI bọc core anonymize hiện có, không viết lại core.
- Giao diện: HTML/CSS/JS thuần, FastAPI phục vụ file tĩnh.

## Chưa làm trong đợt này — đừng tự thêm vào

- Cloudflare Tunnel, OVHcloud, scoring theo JD, giao diện recruiter đầy đủ, S3 production.
- Retention CV gốc: đề xuất xóa khi sếp xác nhận đã tải xong, tối đa 7 ngày — chờ chốt cuối, nhưng code phải có cơ chế xóa theo hạn.

## Quy tắc khi làm theo tài liệu này

- Làm trên branch riêng, mở Pull Request vào `main`, không push thẳng `main`.
- Không commit CV thật, file output, `mapping.csv`, `.env`, token, key.
- Không hiển thị hay cho tải CV gốc qua UI/API download.
