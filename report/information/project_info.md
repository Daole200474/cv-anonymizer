# Thông tin Đề tài Khóa Luận Tốt Nghiệp

Tài liệu này lưu trữ thông tin chính thức của đề tài để các thành viên và công cụ phát triển sử dụng xuyên suốt dự án.

---

## 1. Thông tin chung về đề tài
- **Tên đề tài chính thức:** Hệ thống hỗ trợ tuyển dụng công bằng bằng phương pháp ẩn danh và so khớp CV–JD
- **Tên tiếng Anh (dự kiến):** Fair Hiring System via CV–JD Anonymization and Semantic Matching
- **Câu slogan định vị:** *An toàn riêng tư, an tâm ứng tuyển* (Privacy-safe, worry-free hiring)
- **Năm thực hiện / Khóa học:** 2022 – 2027

---

## 2. Đơn vị đào tạo & Chuyên ngành
- **Trường:** Đại học Công Nghiệp Thành phố Hồ Chí Minh (IUH - Industrial University of Ho Chi Minh City)
- **Khoa:** Công nghệ Thông tin (Faculty of Information Technology)
- **Chuyên ngành:** Khoa học Máy tính (Computer Science)

---

## 3. Ban hướng dẫn & Nhóm sinh viên thực hiện
- **Giảng viên hướng dẫn (GVHD):** ThS. Nguyễn Ngọc Lễ
- **Nhóm sinh viên thực hiện:**
  1. **Lê Thành Đạo** (Trưởng nhóm / Leader)
     - Mã số sinh viên (MSSV): `22722571`
     - Email liên hệ: `emailcuadao@gmail.com`
  2. **Ngô Văn Ninh** (Thành viên / Member)
     - Mã số sinh viên (MSSV): `22699421`

---

## 4. Mục tiêu & Nguyên lý cốt lõi của đề tài
1. **Tuyển dụng không thiên vị (Fair & Blind Hiring):**
   - Đánh giá ứng viên hoàn toàn dựa trên năng lực thực tế, kỹ năng và kinh nghiệm đối chiếu với tiêu chí JD.
   - Loại bỏ định kiến vô thức (Unconscious bias) về giới tính, độ tuổi, ngoại hình, quê quán hoặc trường học ở giai đoạn sơ tuyển.
2. **Bảo vệ toàn diện dữ liệu định danh (PII Protection - Offline-First):**
   - 100% quá trình nhận diện thực thể (NER), che thông tin định danh (PII Masking) được thực hiện cục bộ offline.
   - Tuyệt đối không gửi CV thô hay thông tin nhạy cảm của ứng viên lên các dịch vụ đám mây công cộng.
3. **Nhật ký kiểm toán minh bạch (Audit Trail):**
   - Thao tác mở liên hệ được ghi nhật ký kèm người thực hiện, phiên, IP và thời gian. Lý do có thể để trống và được thay bằng nội dung mặc định; nhật ký mở liên hệ có thể bị xóa cùng hồ sơ.

