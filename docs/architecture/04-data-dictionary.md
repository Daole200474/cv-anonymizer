# Data Dictionary / Từ điển dữ liệu

## Mục đích

Tài liệu này thống nhất tên viết tắt, tên chính thức tiếng Việt, tên chính thức tiếng Anh và ý nghĩa của các khái niệm, thuật ngữ dùng trong dự án `cv-anonymizer`.

Khi thêm trường dữ liệu, trạng thái mới hoặc thuật ngữ kỹ thuật, bổ sung vào nhóm phù hợp bên dưới trước khi dùng trong tài liệu, mã nguồn, schema hoặc giao diện.

---

## 1. Nghiệp vụ Tuyển dụng và Riêng tư (Business & Privacy)

| Tên viết tắt | Tên chính thức tiếng Việt | Official English name | Mô tả | Phạm vi sử dụng |
|---|---|---|---|---|
| CV | Hồ sơ ứng viên | Curriculum Vitae | Tài liệu trình bày kỹ năng, kinh nghiệm, học vấn và năng lực của ứng viên. | Anonymize, Extract, Scoring |
| JD | Mô tả công việc | Job Description | Tài liệu mô tả vị trí tuyển dụng, yêu cầu kỹ năng, trách nhiệm và tiêu chí đánh giá. | Extract, Scoring |
| PII | Thông tin định danh cá nhân | Personally Identifiable Information | Dữ liệu có thể xác định trực tiếp hoặc gián tiếp một cá nhân (tên, email, số điện thoại, địa chỉ...). | Anonymize, Policy |
| ATS | Hệ thống quản lý tuyển dụng | Applicant Tracking System | Phần mềm quản lý toàn bộ quy trình tuyển dụng và ứng viên của doanh nghiệp. | Tích hợp hệ thống |
| DEI | Đa dạng, Công bằng và Hòa nhập | Diversity, Equity, and Inclusion | Nguyên tắc tuyển dụng công bằng, hạn chế thiên vị vô thức về giới tính, độ tuổi, trường học hay ngoại hình. | Định hướng đề tài |

---

## 2. Trí tuệ Nhân tạo và Xử lý Ngôn ngữ (AI & NLP)

| Tên viết tắt | Tên chính thức tiếng Việt | Official English name | Mô tả | Phạm vi sử dụng |
|---|---|---|---|---|
| OCR | Nhận dạng ký tự quang học | Optical Character Recognition | Kỹ thuật đọc và trích xuất văn bản từ ảnh, PDF dạng scan hoặc vùng không có text layer. | Anonymize, Extract |
| NLP | Xử lý ngôn ngữ tự nhiên | Natural Language Processing | Lĩnh vực trí tuệ nhân tạo chuyên xử lý, phân tích và hiểu ngôn ngữ của con người. | Extract, Scoring |
| NER | Nhận dạng thực thể tên riêng | Named Entity Recognition | Nhiệm vụ NLP nhằm định vị và phân loại các thực thể trong văn bản thành các nhóm định sẵn (người, địa danh, tổ chức...). | Anonymize |
| LLM | Mô hình ngôn ngữ lớn | Large Language Model | Mô hình học sâu được huấn luyện trên lượng dữ liệu khổng lồ phục vụ đọc hiểu, tóm tắt và sinh nội dung. | Extract, Scoring |
| Regex | Biểu thức chính quy | Regular Expression | Chuỗi ký tự định nghĩa một khuôn mẫu tìm kiếm (pattern) dùng để bắt email, số điện thoại, ngày tháng. | Anonymize, Extract |

---

## 3. Kiến trúc Hệ thống, Dữ liệu và Bảo mật (System & Security)

| Tên viết tắt | Tên chính thức tiếng Việt | Official English name | Mô tả | Phạm vi sử dụng |
|---|---|---|---|---|
| UUID | Mã định danh duy nhất | Universally Unique Identifier | Mã ngẫu nhiên 128-bit dùng làm ID định danh và đặt tên file CV đã che, ngăn rò rỉ tên file gốc. | Toàn hệ thống |
| API | Giao diện lập trình ứng dụng | Application Programming Interface | Tập hợp các định nghĩa và giao thức cho phép các module phần mềm trao đổi dữ liệu với nhau. | Backend, Deploy |
| HMAC | Mã xác thực thông điệp dựa trên băm | Hash-based Message Authentication Code | Kỹ thuật băm có kèm khóa bí mật nhằm kiểm tra tính toàn vẹn và xác thực nguồn gốc dữ liệu. | Security |
| RBAC | Kiểm soát truy cập dựa trên vai trò | Role-Based Access Control | Cơ chế phân quyền người dùng (quản trị viên, chuyên viên tuyển dụng) dựa trên vai trò được chỉ định. | UI, Backend |
| SMTP | Giao thức gửi thư điện tử | Simple Mail Transfer Protocol | Giao thức dùng để gửi email đặt lại mật khẩu từ máy chủ ứng dụng. | UI, Deploy |
| SHA-256 | Hàm băm mật mã một chiều 256-bit | Secure Hash Algorithm 256-bit | Thuật toán băm một chiều dùng để băm token đặt lại mật khẩu, email chống trùng và kiểm tra tệp CV. | Security, UI |
| bcrypt | Thuật toán băm mật khẩu | bcrypt | Thuật toán băm mật khẩu chậm kèm muối ngẫu nhiên (salt), dùng để lưu trữ an toàn mật khẩu nhà tuyển dụng. | Security, UI |
| Fernet | Mã hóa đối xứng xác thực | Fernet Symmetric Encryption | Cơ chế mã hóa dùng khóa bí mật (`CONTACT_ENCRYPTION_KEY`) để bảo vệ thông tin liên hệ ứng viên trong cơ sở dữ liệu. | Security, UI |
| Session | Phiên đăng nhập | Session | Trạng thái đăng nhập của nhà tuyển dụng, định danh bằng cookie `HttpOnly` và hết hạn sau 8 giờ không hoạt động. | UI, Security |
| Token | Mã xác thực tạm thời | Token | Chuỗi ngẫu nhiên có thời hạn dùng cho việc tra cứu kết quả ứng viên hoặc đặt lại mật khẩu dùng 1 lần. | UI, Security |
| Audit Log | Nhật ký kiểm toán | Audit Log | Bản ghi lịch sử các thao tác quan trọng (đăng nhập, đổi mật khẩu, mở thông tin liên hệ) gồm người thực hiện, thời gian và IP. | UI, Security |
| Snapshot | Bản chụp cố định theo phiên bản | Snapshot | Bản lưu giữ nguyên trạng dữ liệu JD tại thời điểm ứng viên nộp hồ sơ để điểm số cũ không bị thay đổi khi JD được chỉnh sửa. | UI, Scoring |
| Optimistic Locking | Khóa lạc quan chống ghi đè | Optimistic Locking | Kỹ thuật kiểm tra số phiên bản (`version`) khi cập nhật dữ liệu; trả về lỗi `409 Conflict` nếu dữ liệu đã bị sửa bởi phiên khác. | UI, Database |
| Multi-tenant | Kiến trúc đa tổ chức | Multi-tenant | Mô hình cho phép nhiều doanh nghiệp dùng chung hệ thống với không gian làm việc nhóm và phân quyền nội bộ riêng biệt. | Architecture |

---

## 4. Quy trình Phần mềm và Tài liệu Kỹ thuật (Software Engineering & Specs)

| Tên viết tắt | Tên chính thức tiếng Việt | Official English name | Mô tả | Phạm vi sử dụng |
|---|---|---|---|---|
| BRD | Tài liệu yêu cầu nghiệp vụ | Business Requirements Document | Tài liệu xác định mục tiêu, phạm vi và yêu cầu nghiệp vụ cấp cao của hệ thống. | Requirements |
| SRS | Đặc tả yêu cầu phần mềm | Software Requirements Specification | Tài liệu mô tả chi tiết chức năng, phi chức năng và hành vi của hệ thống phần mềm. | Requirements |
| ADR | Bản ghi quyết định kiến trúc | Architecture Decision Record | Tài liệu ngắn gọn ghi lại các quyết định kỹ thuật quan trọng kèm bối cảnh và hệ quả lựa chọn. | Architecture |
| CLI | Giao diện dòng lệnh | Command Line Interface | Giao diện điều khiển chương trình bằng cách nhập các câu lệnh văn bản trong terminal. | Anonymize, Pipeline |
| CI/CD | Tích hợp và Triển khai liên tục | Continuous Integration / Continuous Deployment | Quy trình tự động hóa kiểm thử mã nguồn và triển khai phần mềm lên môi trường chạy. | GitHub Actions, DevOps |
| PR | Yêu cầu gộp nhánh mã nguồn | Pull Request | Đề xuất gộp các thay đổi từ một nhánh tính năng vào nhánh chính sau khi được kiểm duyệt code. | Git Workflow |

---

## Quy ước sử dụng

- Viết tắt được dùng nhất quán trong source code, schema dữ liệu, audit log và tài liệu học thuật.
- Tên tiếng Anh là tên chuẩn cho API, JSON key, biến mã nguồn và tên cấu hình kỹ thuật.
- Tên tiếng Việt dùng cho nhãn giao diện (UI label), báo cáo Khóa luận tốt nghiệp và tài liệu giải thích.
- Tuyệt đối không ghi dữ liệu CV thật, PII, tên file gốc, token bí mật hoặc output runtime vào tài liệu này.
