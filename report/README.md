# Báo cáo và tài liệu nghiên cứu (Report & Academic Materials)

Thư mục này quản lý toàn bộ báo cáo nghiên cứu, slide thuyết trình, biểu đồ minh họa và danh mục tài liệu tham khảo cho đề tài Khóa luận tốt nghiệp: **"Hệ thống hỗ trợ tuyển dụng công bằng bằng phương pháp ẩn danh và so khớp CV–JD"**.

## Cấu trúc thư mục

- [`Bao_Cao_Khoa_Luan_LTD_NVN_v1_cap_nhat_danh_gia_trich_xuat_cv_jd_bo_sung_ket_luan.docx`](Bao_Cao_Khoa_Luan_LTD_NVN_v1_cap_nhat_danh_gia_trich_xuat_cv_jd_bo_sung_ket_luan.docx): Bản báo cáo Word nguồn mới nhất đang sử dụng (đã đồng bộ 14 use case, 9 bảng dữ liệu thực tế gồm `recruitment_round_groups`, bỏ `field_reviews`/`contact_reveal_audits`, cập nhật đầy đủ sơ đồ tuần tự BCE, ERD, vòng đời hồ sơ, luồng màn hình, mục 4.2, 4.5–4.6 và Chương 5).
- [`Bao_Cao_Khoa_Luan_LTD_NVN_v1.docx`](Bao_Cao_Khoa_Luan_LTD_NVN_v1.docx): Bản lịch sử nền v1 (trước khi bổ sung mục 4.5–4.6 đánh giá trích xuất CV/JD); giữ nguyên để đối chiếu, không sửa chồng trực tiếp.
- [`bao_cao_khoa_luan_v5.docx`](bao_cao_khoa_luan_v5.docx): Viết lại Chương 2 theo tám nhóm cơ sở lý thuyết, kiểm chứng và đồng bộ tài liệu tham khảo; giữ nguyên v4 để đối chiếu.
- [`bao_cao_khoa_luan_v4.docx`](bao_cao_khoa_luan_v4.docx): Bản cập nhật từ v3, chuyển chỉ số đánh giá từ Chương 2 sang mục 4.3 và trình bày mục 5.2–5.3 bằng đoạn văn; giữ nguyên v3 để đối chiếu.
- [`bao_cao_khoa_luan_chinh_thuat_ngu.docx`](bao_cao_khoa_luan_chinh_thuat_ngu.docx): Bản đã bỏ các cụm diễn giải tiếng Anh trong ngoặc không cần thiết; giữ thuật ngữ, chữ viết tắt và tên kỹ thuật cần tra cứu.
- [`bao_cao_khoa_luan.docx`](bao_cao_khoa_luan.docx): Bản thảo đầy đủ theo khung QuyLong, có mục lục và danh mục hình/bảng tự động. Các mục `[CẦN ĐIỀN]` cần chốt trước khi nộp.
- [`bao_cao_khoa_luan.md`](bao_cao_khoa_luan.md): Bản nguồn nội dung, gồm năm chương, đặc tả, mô tả dữ liệu và tài liệu tham khảo. Số liệu lấy từ báo cáo tổng hợp hiện có, chưa được chạy lại khi soạn bản thảo.
- [`information/`](information/project_info.md): Thông tin chi tiết đề tài, tác giả (Lê Thành Đạo, Ngô Văn Ninh), GVHD (ThS. Nguyễn Ngọc Lễ) và chuyên ngành.
- [`slides/`](slides/): Slide thuyết trình các giai đoạn báo cáo khóa luận.
- [`papers/`](papers/README.md): Danh mục tài liệu tham khảo và bài báo khoa học chuyên ngành, tổng hợp chi tiết trong workbook [`papers/references.xlsx`](papers/references.xlsx) qua 4 module (`anonymize`, `extract`, `scoring`, `ui`).
- [`image/`](image/): Logo, hình minh họa và ảnh giao diện dùng trong báo cáo. Hai ảnh tại mục 4.2.6 là [`4_8_ui_tai_khoan_bao_mat.png`](image/4_8_ui_tai_khoan_bao_mat.png) và [`4_9_ui_doi_mat_khau_nhat_ky.png`](image/4_9_ui_doi_mat_khau_nhat_ky.png).
- [`diagrams/`](diagrams/): Sơ đồ chỉnh sửa được; file tuần tự có thể gồm nhiều trang theo mã use case.

## Quy tắc dữ liệu báo cáo

1. **Bảo mật PII:** Không đưa CV thật, thông tin cá nhân của ứng viên hoặc dữ liệu runtime nhạy cảm vào các slide hay tài liệu báo cáo.
2. **Tài liệu học thuật:** Các file PDF bài báo nghiên cứu chỉ lưu trữ cục bộ (local) trên máy cá nhân theo quy định bản quyền học thuật; Git chỉ lưu trữ file phân tích tổng hợp metadata [`papers/references.xlsx`](papers/references.xlsx).
3. **Thực nghiệm mẫu:** Đánh giá độ chính xác (Precision, Recall, F1) trên dữ liệu tổng hợp (synthetic) có thể chạy kiểm chứng lại bất kỳ lúc nào bằng lệnh:
   ```powershell
   .\src\anonymize\.venv\Scripts\python.exe .\src\anonymize\scripts\evaluate_synthetic.py
   ```
