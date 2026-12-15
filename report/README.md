# Báo cáo và tài liệu nghiên cứu (Report & Academic Materials)

Thư mục này quản lý toàn bộ báo cáo nghiên cứu, slide thuyết trình, biểu đồ minh họa và danh mục tài liệu tham khảo cho đề tài Khóa luận tốt nghiệp: **"Hệ thống hỗ trợ tuyển dụng công bằng bằng phương pháp ẩn danh và so khớp CV–JD"**.

## Cấu trúc thư mục

- **Báo cáo Word (`.docx`) và bản thảo báo cáo:** Chỉ lưu trữ cục bộ (local-only) và bị loại trừ trong [`.gitignore`](../.gitignore), không đưa lên GitHub.
- [`information/`](information/project_info.md): Thông tin chi tiết đề tài, tác giả (Lê Thành Đạo, Ngô Văn Ninh), GVHD (ThS. Nguyễn Ngọc Lễ) và chuyên ngành.
- [`slides/`](slides/): Slide thuyết trình các giai đoạn báo cáo khóa luận (file `.pptx` lưu cục bộ).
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

## Cập nhật thực nghiệm so khớp ngày 14/12/2026

Báo cáo Word nguồn đã đồng bộ ngưỡng tầng 5 là **0,70** tại tóm tắt, mô tả phương pháp và bảng cấu hình; mục 4.3.4 mô tả đầu vào/đối chiếu, mục 4.7 trình bày chín ngưỡng 0,50–0,90 (bước 0,05) trong Bảng 4.13; cấu hình 5 tầng được chọn tại 0,70 đạt: **Precision 90,77%, Recall 76,22%, F1 micro 82,86%** trên 330 cặp/5.880 lượt yêu cầu từ 30 CV Gold và 11 JD Gold. Đây là khảo sát trên tập hiệu chỉnh, sử dụng bộ tham chiếu dựa trên quy tắc đối chiếu bằng chứng; giới hạn và yêu cầu kiểm chứng độc lập được trình bày tại mục 5.2. Phương pháp và dấu vết local được mô tả tại [thực nghiệm so khớp](../docs/modules/scoring-evaluation.md#10-thực-nghiệm-5-tầng-và-lựa-chọn-ngưỡng-trên-330-cặp).

Mục lục và danh mục bảng là Word fields; cập nhật toàn bộ fields khi mở báo cáo để nhận mục 4.3.4, 4.7 và Bảng 4.13 cùng số trang mới.

## Khảo sát mở rộng ngưỡng tầng 5

Báo cáo đã thay Bảng 4.13 bằng bảng so sánh đủ chín ngưỡng từ 0,50 đến 0,90 (bước 0,05), cập nhật mô tả khảo sát, kết quả, tóm tắt và kết luận. Ngưỡng đạt F1 cao nhất trong lưới này là **0,70**, với Precision **90,77%**, Recall **76,22%**, F1 **82,86%**. Mục lục và thiết lập fields được giữ nguyên; mã nguồn vẫn dùng mặc định 0,70. Xem [khảo sát mở rộng](../docs/modules/scoring-evaluation.md#11-khảo-sát-mở-rộng-ngưỡng-050090).
