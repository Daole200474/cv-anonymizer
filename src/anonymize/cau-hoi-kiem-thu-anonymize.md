# Câu hỏi cho AI làm bước che thông tin (anonymize)

*Dùng để hỏi AI đang implement bước anonymize, lấy đủ thông tin phục vụ kiểm thử.
Ngày tạo: 2026-10-24. Copy nguyên văn gửi cho AI đó.*

## Nhóm 1: Chính sách che — che cái gì, giữ cái gì

1. Liệt kê CHÍNH XÁC các loại thông tin bị che và các loại được giữ. Đối chiếu với
   policy đã chốt ngày 2026-10-21: che = họ tên, ngày sinh, SĐT, email, địa chỉ
   chi tiết, số CCCD/CMND, ảnh chân dung, link Facebook/LinkedIn cá nhân, tên
   người tham chiếu; giữ = trường học, ngành, năm tốt nghiệp, GPA, tên công ty,
   chức danh, thời gian làm việc, mô tả công việc, kỹ năng, chứng chỉ, ngoại ngữ.
   Hiện tại implement có đúng policy này không? Chỗ nào khác thì khác ở đâu, vì sao?
2. Với mỗi loại bị che, đang dùng kỹ thuật nào trong 4 kỹ thuật đã chọn
   (2026-10-21): (a) thay thế giả giữ định dạng (vd. tên → "Nguyễn Văn A",
   SĐT → "0900000000"), (b) token che (vd. CCCD → "************"),
   (c) khái quát hóa (vd. địa chỉ chi tiết → chỉ giữ tỉnh/thành),
   (d) xóa hẳn (vd. object ảnh, dòng người tham chiếu)?

## Nhóm 2: Quy trình — che bằng cách nào

3. Quy trình gồm mấy bước? Mỗi bước dùng phương pháp gì
   (regex / vietnamese_name_detector.py / LLM / review tay)? Thứ tự các bước?
4. Bước nào phụ thuộc kết quả bước nào? Ví dụ: có cần detect tên trước rồi mới
   xử lý email chứa tên không?
5. **Tính nhất quán**: cùng 1 tên / 1 SĐT xuất hiện nhiều lần trong CV thì có
   được map về cùng 1 giá trị giả không? Nếu không, bước trích xuất sau sẽ
   tưởng đó là 2 người khác nhau → lỗi liên kết thông tin.

## Nhóm 3: Output và truy vết

6. Output của bước che gồm những gì? (CV đã che ở định dạng gì + có file
   log/báo cáo che không?)
7. Log có ghi loại entity, số lượng đã che, vị trí không? Có lưu bảng mapping
   gốc→giả không — **lưu ở đâu, ai được xem, xóa khi nào?** (Bảng này chính là
   chìa khóa giải mã, rất nhạy cảm, không được đi kèm output production.)
8. Ảnh chân dung trong PDF xử lý thế nào: xóa object ảnh, hay chỉ che phủ?

## Nhóm 4: Kiểm thử và ca khó

9. Đã test trên bộ dữ liệu nào? Có test case cho ca khó không: tên dân tộc
   thiểu số, tên không dấu, tên viết tắt, địa chỉ lẫn trong câu văn,
   email/SĐT viết cách điệu (vd. "không chín không...")?
10. Khi không chắc một chuỗi có phải tên người không, chính sách là **che thừa
    hay bỏ sót**? (Khuyến nghị: che thừa — bỏ sót nghĩa là rò rỉ PII.)
11. Metric đánh giá là gì (precision/recall phát hiện PII)? Ngưỡng pass/fail?
12. **Sau khi che, CV còn trích xuất được không?** Email giả có còn đúng định
    dạng email không, SĐT giả có còn match pattern SĐT không, layout PDF có bị
    vỡ không? (Bước extract phía sau phụ thuộc vào điểm này.)

## Để tester kiểm thử được, cần AI cung cấp

- [ ] 2–3 cặp mẫu trước/sau che (dùng CV synthetic trong `cv-synthetic/`,
      TUYỆT ĐỐI không dùng CV thật của công ty)
- [ ] File log che tương ứng với từng mẫu
- [ ] Chính sách che đang áp dụng (nếu khác bản đã chốt ngày 2026-10-21)
- [ ] Danh sách ca khó đã test + kết quả
