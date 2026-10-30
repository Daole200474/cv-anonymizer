# Kế hoạch dự án — hạn cuối tháng 11/2026

## 1. Mục đích

File này là kế hoạch bàn giao trước hạn cuối tháng 11. Nó tách biệt với `pipeline.md` (luồng kỹ thuật), `architecture.md` (kiến trúc hệ thống) và `reports/` (kết quả thực tế).

## 2. Phạm vi bắt buộc

- **Anonymize:** nhận PDF/DOCX, che thông tin định danh, xuất PDF đã che, giữ mapping riêng và vượt qua test rò rỉ/regression.
- **Extract:** chỉ nhận CV đã che, xuất JSON schema v1.0, chạy được pipeline PyMuPDF + Gemini và tạo review HTML offline.
- **Scoring:** so sánh JSON với JD bằng rubric deterministic, có điểm, bằng chứng và phần thiếu. Không fine-tune trong giai đoạn này.
- **UI/API:** upload một hoặc nhiều CV, tạo/theo dõi job, xem preview, tải PDF/ZIP, có Swagger và hiển thị kết quả cho recruiter.
- **Triển khai:** chạy được trên server nội bộ hoặc AWS đã chuẩn bị bằng Docker; thêm Nginx/domain/HTTPS khi ổn định; storage phải private.

## 3. Phạm vi tạm hoãn

Không thêm các phần sau trước deadline nếu các phần bắt buộc chưa hoàn thành:

- Fine-tune hoặc train model.
- Mobile app, multi-tenant, billing hoặc matching nâng cao.
- Kubernetes/ECS hoặc tối ưu production cho 1.000 CV.
- Retention tự động phức tạp ngoài chính sách dọn dữ liệu tối thiểu.

## 4. Các mốc thực hiện

| Thời gian | Mốc | Tiêu chí hoàn thành |
|---|---|---|
| 29/10–02/11 | Chốt kiến trúc và schema | Pipeline, schema v1.0, ADR và tài liệu ổn định. |
| 03–09/11 | Hoàn thiện anonymize và extract | Chạy được batch CV tổng hợp; rà field thiếu; có report extraction. |
| 10–16/11 | Hoàn thiện scoring và UI/API | Rubric, upload nhiều file, preview, download, Swagger và smoke test hoạt động. |
| 17–21/11 | Deploy và kiểm tra bảo mật | Demo chạy trên server/AWS; domain/Nginx/HTTPS nếu sẵn sàng; không lộ raw CV/mapping. |
| 22–25/11 | Đóng băng code | Chỉ sửa bug nghiêm trọng; hoàn tất test, screenshot và video demo. |
| 26–30/11 | Báo cáo và slide | Hoàn tất báo cáo, slide, tài liệu tham khảo, hình minh họa và tập demo. |

## 5. Tiêu chí hoàn thành

1. Pipeline anonymize → extract → scoring → UI chạy được đầu-cuối trên CV tổng hợp/đã che.
2. Test tự động pass và extraction có báo cáo PASS/REVIEW/FAIL theo ngày.
3. Bản demo triển khai được cho người dùng nội bộ truy cập.
4. Raw CV, mapping, secret và API key không bị lộ hoặc commit.
5. Báo cáo, slide, tài liệu tham khảo, screenshot và giới hạn hệ thống sẵn sàng review.

## 6. Quy tắc từ nay đến deadline

- Không đổi schema v1.0 hoặc pipeline chính nếu chưa có quyết định accepted trong `docs/decisions/DECISIONS.md`.
- Ưu tiên sửa lỗi và tạo bằng chứng hơn thêm feature mới.
- Mỗi report ghi ngày, command, loại input, commit và kết quả PASS/REVIEW/FAIL.
- Chỉ dùng CV tổng hợp hoặc CV đã anonymize cho test chia sẻ.
