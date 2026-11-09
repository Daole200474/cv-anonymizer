# Báo cáo và tài liệu nghiên cứu (Report & Academic Materials)

Thư mục này quản lý toàn bộ báo cáo nghiên cứu, slide thuyết trình, biểu đồ minh họa và danh mục tài liệu tham khảo cho đề tài Khóa luận tốt nghiệp: **"Hệ thống hỗ trợ tuyển dụng công bằng bằng phương pháp ẩn danh và so khớp CV–JD"**.

## Cấu trúc thư mục

- [`information/`](information/project_info.md): Thông tin chi tiết đề tài, tác giả (Lê Thành Đạo, Ngô Văn Ninh), GVHD (ThS. Nguyễn Ngọc Lễ) và chuyên ngành.
- [`slides/`](slides/): Slide thuyết trình các giai đoạn báo cáo khóa luận.
- [`papers/`](papers/README.md): Danh mục tài liệu tham khảo và bài báo khoa học chuyên ngành, tổng hợp chi tiết trong workbook [`papers/references.xlsx`](papers/references.xlsx) qua 4 module (`anonymize`, `extract`, `scoring`, `ui`).
- [`image/`](image/): Logo dự án (bản chính thức và rút gọn), sơ đồ kiến trúc hệ thống phục vụ báo cáo.

## Quy tắc dữ liệu báo cáo

1. **Bảo mật PII:** Không đưa CV thật, thông tin cá nhân của ứng viên hoặc dữ liệu runtime nhạy cảm vào các slide hay tài liệu báo cáo.
2. **Tài liệu học thuật:** Các file PDF bài báo nghiên cứu chỉ lưu trữ cục bộ (local) trên máy cá nhân theo quy định bản quyền học thuật; Git chỉ lưu trữ file phân tích tổng hợp metadata [`papers/references.xlsx`](papers/references.xlsx).
3. **Thực nghiệm mẫu:** Đánh giá độ chính xác (Precision, Recall, F1) trên dữ liệu tổng hợp (synthetic) có thể chạy kiểm chứng lại bất kỳ lúc nào bằng lệnh:
   ```powershell
   .\src\anonymize\.venv\Scripts\python.exe .\src\anonymize\scripts\evaluate_synthetic.py
   ```
