# Tài liệu test che CV cho sếp (đợt test bước anonymize)
- Trang thai: accepted
- Ngay: 2026-10-29
- Doi tuong doc: Dao, AI implement, Nguoi review
- Pham vi: Tai lieu boss-test va lien ket den cac file chi tiet. File nay KHONG la runbook production.
- File lien quan: [API va storage](api-va-luu-tru.md), [UI spec](ui-spec.md), [Tracking plan](tracking-plan.md)

> Trạng thái: API và UI đã được implement trong `src/anonymize/`. Các file ở đây lưu yêu cầu, quyết định và đặc tả để tham khảo.

## Đọc theo thứ tự nào?

1. **tracking-plan.md** — đọc đầu tiên. Đây là nhiệm vụ giao cho team implement, gồm API, UI, storage, quy tắc Git/bảo mật và tiêu chí xong.
2. **api-va-luu-tru.md** — đề xuất API + so sánh lưu trữ.
3. **ui-spec.md** — đặc tả giao diện test: upload, policy, trạng thái job và ánh xạ sang API.
4. **UI đang chạy:** `../../src/anonymize/ui/index.html` — giao diện thật được FastAPI phục vụ tại `/`.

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
