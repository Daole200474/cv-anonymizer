# ADR-001: Không dùng tên trường học và tên công ty để chấm điểm

**Trạng thái:** superseded (quyết định ban đầu đã được cập nhật theo nguyên tắc tuyển dụng công bằng)

## Quyết định hiện tại

- **Tên trường học, tên công ty và thông tin liên hệ không phải đầu vào của thuật toán chấm điểm (`scoring`).**
- Khi đánh giá **Học vấn (`education`)**, hệ thống chỉ đối chiếu bằng cấp và chuyên ngành (`degree`, `major`).
- Khi đánh giá **Kinh nghiệm (`experience`)**, hệ thống chỉ đối chiếu vị trí công việc, thời gian làm việc và mô tả trách nhiệm (`role`, `start_date`, `end_date`, `responsibilities`).
- Mục tiêu là loại bỏ thiên vị theo tên trường hoặc thương hiệu công ty cũ, giữ đúng nguyên tắc tuyển dụng công bằng dựa trên năng lực thực tế.
