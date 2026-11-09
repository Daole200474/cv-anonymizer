# Quy định che và giữ thông tin trên CV (CV Redaction Policy)

> [!IMPORTANT]
> **Phân định vai trò:** Đây là tài liệu **Thiết kế kiến trúc và Đặc tả quy tắc (Design & Specification)** cho module Anonymize.
> Để xem hướng dẫn cài đặt, thiết lập môi trường và lệnh chạy thực tế (**How-to-run / Operational Guide**), vui lòng xem tại [`src/anonymize/README.md`](../../src/anonymize/README.md).


## Các bước làm / Processing steps

1. Nhận CV dạng PDF/DOCX từ `data/private/cv/raw/`; ảnh rời (PNG/JPG/JPEG) không được chấp nhận.
2. Phát hiện PII bằng detector và semantic tags.
3. Thay PII bằng placeholder hoặc blackout theo policy.
4. Ghi PDF đã che vào `data/private/cv/anonymized/` và mapping hạn chế vào `data/private/cv/audit/`.
5. Chạy test rò rỉ trước khi chuyển output cho extraction.

Lệnh chạy và test chi tiết: [`src/anonymize/README.md`](../../src/anonymize/README.md).

Tài liệu quy định các trường thông tin cần che (ẩn danh) và các trường thông tin cần giữ lại nhằm đảm bảo tuân thủ **Nghị định 13/2023/NĐ-CP** và tiêu chuẩn **Tuyển dụng ẩn danh (Blind Hiring)**, trong khi vẫn bảo toàn đầy đủ dữ liệu chuyên môn để chấm điểm ứng viên.

---

## 1. Thông tin BẮT BUỘC CHE (Redact)

| Hạng mục | Dữ liệu cụ thể | Nhãn thay thế | Lý do |
| :--- | :--- | :---: | :--- |
| **Họ và tên** | Tên ứng viên | `[FULL_NAME]` | Định danh trực tiếp |
| **Liên hệ cá nhân** | Số điện thoại (VN / Quốc tế), Email | `[+84_PHONE]` (VN) / `[PHONE]` (Quốc tế), `[EMAIL]` | Định danh và liên hệ trực tiếp |
| **Địa chỉ, Quê quán & Địa bàn** | Số nhà, tên đường, thôn xóm, quê quán, nơi sinh, thành phố làm việc/học tập (`Da Nang`, `Hanoi`...) | `[ADDRESS]` | Dữ liệu đời tư cá nhân, chống suy đoán địa bàn cư trú |
| **Ảnh đại diện** | Ảnh chân dung trên CV | *(Xóa bỏ / Blackout)* | Tránh định kiến ngoại hình, sắc tộc, giới tính |
| **Liên kết cá nhân** | Facebook, LinkedIn, GitHub cá nhân, Portfolio | `[PROFILE_URL]` | Ngăn truy cập hồ sơ có ảnh/tên |
| **Link hệ thống & Tên miền công ty** | Website công ty, link hệ thống nội bộ (`mis.dts.com.vn`, `portal.fpt.vn`) | `[ORGANIZATION]` | Chống lộ công ty cũ và dự án mật |
| **Nhân khẩu học** | Ngày sinh, tuổi, giới tính, tình trạng hôn nhân | `[DOB]`, `[GEN]`, `[MARITAL_STATUS]` | Chống phân biệt tuổi tác, giới tính, tình trạng hôn nhân |
| **Định danh pháp lý** | Số CCCD, CMND, Số hộ chiếu | `[ID_NUMBER]` | Dữ liệu nhạy cảm cao theo NĐ 13 |
| **Tên công ty cũ** | Công ty, doanh nghiệp từng làm việc | `[ORGANIZATION]` | Tránh thiên vị danh tiếng công ty |
| **Tên trường học** | Tên trường Đại học, Cao đẳng | `[SCHOOL]` | Tránh thiên vị trường top / trường tư |
| **Khách hàng bảo mật** | Tên đối tác/khách hàng có thỏa thuận NDA | `[CLIENT]` | Bảo mật thương mại, chống tra cứu |
| **Tên mã nội bộ** | Codename dự án nội bộ, sản phẩm độc quyền | `[CODENAME]` | Tránh lộ bí mật kinh doanh |
| **Người tham chiếu** | Tên, chức vụ, SĐT/email người xác nhận | `[REFERENCE]` | Bảo vệ quyền riêng tư người thứ ba |
| **Tên bài báo / Patent** | Tên nghiên cứu khoa học, bằng sáng chế cụ thể | `[PUBLICATION]` | Tra Google tên bài sẽ ra tên ứng viên |
| **Giải thưởng duy nhất** | Danh hiệu độc nhất (Thủ khoa trường A năm X...) | `[AWARD]` | Tra Google tên giải + năm sẽ ra danh tính |

---

## 2. Thông tin BẮT BUỘC GIỮ (Retain)

| Hạng mục | Dữ liệu cụ thể | Mục đích giữ lại |
| :--- | :--- | :--- |
| **Kỹ năng kỹ thuật (Hard Skills)** | `Python`, `Java`, `Postman`, `Selenium`, `SQL`, `Docker`... | Cốt lõi để chấm điểm độ khớp kỹ năng |
| **Link tài liệu & Mã nguồn mở** | `python.org`, `w3schools.com`, `react.dev`, `docker.com`, `socket.io`... | Tài liệu tham khảo, thư viện công cộng, không chứa định danh |
| **Kỹ năng mềm & Quy trình** | `Agile/Scrum`, `Teamwork`, `Kỹ năng giải quyết vấn đề`... | Đánh giá phương pháp làm việc |
| **Vị trí / Chức danh** | `QA Engineer`, `Manual Tester`, `Backend Developer`... | Đánh giá level và sự thăng tiến |
| **Thời gian làm việc** | `06/2022 - 08/2024`, `2 năm` | Tính số năm kinh nghiệm thực tế |
| **Mô tả công việc & Thành tích** | Thiết kế testcase, tối ưu hóa query, tăng coverage lên 85%... | Đánh giá năng lực thực thi công việc |
| **Thể loại dự án chung** | `Hệ thống Thương mại điện tử`, `Ứng dụng đặt xe`... | Đánh giá mức độ hiểu biết ngành (Domain knowledge) |
| **Bậc học & Chuyên ngành** | `Cử nhân`, `Kỹ sư`, `Khoa học máy tính`, `Công nghệ thông tin` | Đánh giá nền tảng đào tạo chuyên môn |
| **Kết quả học tập** | `GPA: 3.5/4.0`, Xếp loại: `Giỏi` | Đánh giá sự nỗ lực và năng lực học thuật |
| **Giải thưởng & Thành tích thông thường** | `Giải Nhất Hackathon`, `Top 3 Tech Contest`, `Học bổng tài năng`, `Best performance QC`... | Minh chứng năng lực chuyên môn và thành tích thực tế |
| **Chứng chỉ quốc tế chuẩn hóa** | `ISTQB Foundation`, `AWS Certified SAA`, `IELTS 7.0` | Bằng chứng năng lực độc lập và uy tín |

---

## 3. Nguyên tắc thay thế (Replacement Principle)

1. **Bảo toàn ngữ cảnh (Context Preservation):** Dùng nhãn thay thế dạng `[LABEL]` thay vì xóa trắng để hệ thống AI/ATS sau này vẫn hiểu được câu văn và ngữ pháp.
2. **Không để rò rỉ vết định danh:** Tất cả các chuỗi có thể tìm kiếm ngược trên công cụ tìm kiếm (Google Search) để suy ra danh tính đều được coi là thông tin định danh gián tiếp và phải được che.
