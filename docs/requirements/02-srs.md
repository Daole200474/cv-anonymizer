# Đặc tả yêu cầu phần mềm

*(Giải thích các thuật ngữ kỹ thuật và từ viết tắt xem tại [Từ điển dữ liệu](../architecture/04-data-dictionary.md)).*

## Yêu cầu chức năng

| Mã | Yêu cầu | Mức độ |
|---|---|---|
| FR-01 | Nhà tuyển dụng nhập trực tiếp nội dung JD dạng văn bản tự do; hệ thống tự động chuẩn hóa về schema JD chuẩn gồm 6 tiêu chí chấm điểm (`experience`, `skills`, `tools`, `education`, `certifications`, `languages`). | Bắt buộc |
| FR-02 | JD lỗi chuẩn hóa không được mở tuyển. Job tạo ở `DRAFT` phải được nhà tuyển dụng xem và xác nhận JD chuẩn hóa trước khi chuyển sang `OPEN`; khi tạo mới với JD hợp lệ, nhà tuyển dụng có thể chọn mở ngay `OPEN` hoặc lưu `DRAFT`. | Bắt buộc |
| FR-03 | Job có trạng thái riêng `DRAFT`, `OPEN`, `CLOSED`, `ARCHIVED`, lưu thời gian UTC và hiển thị chi tiết ngày giờ theo giờ Việt Nam (UTC+07:00). | Bắt buộc |
| FR-04 | Ứng viên chỉ nộp khi job đang mở, còn trong thời gian nhận CV và chưa vượt quota. | Bắt buộc |
| FR-05 | Chỉ nhận file PDF/DOCX thật, tối đa 10 MB; phải kiểm tra nội dung file chứ không chỉ kiểm tra phần mở rộng. | Bắt buộc |
| FR-06 | Mỗi phiên bản CV chỉ được che và trích xuất một lần. JSON đã trích được dùng lại cho nhiều lần chấm với các JD khác nhau. | Bắt buộc |
| FR-07 | Mỗi cặp CV và phiên bản JD tạo một kết quả chấm độc lập. | Bắt buộc |
| FR-08 | Nhà tuyển dụng xem được CV đã che, bằng chứng trích xuất, điểm chi tiết, thông tin thiếu và xếp hạng trong cùng phiên bản JD. | Bắt buộc |
| FR-09 | Ứng viên chỉ xem kết quả của mình, không xem xếp hạng, dữ liệu nhà tuyển dụng hoặc CV của ứng viên khác. | Bắt buộc |
| FR-10 | Thông tin liên hệ chỉ hiện sau thao tác rõ ràng của nhà tuyển dụng sau khi shortlist; thao tác này tạo audit record. | Bắt buộc |
| FR-11 | Confidence do recruiter chỉnh được lưu riêng với confidence của model và chỉ ảnh hưởng điểm qua `effective_confidence`. | Bắt buộc |
| FR-12 | Quy tắc nộp lại dùng SHA-256, email hash và định danh JD; bản cũ vẫn được lưu để audit nhưng bị loại khỏi xếp hạng hiện tại. | Bắt buộc |
| FR-13 | Sửa JD đồng thời dùng optimistic locking và trả `409 Conflict` nếu version đã cũ. | Bắt buộc |
| FR-14 | JD đã có application khi sửa phải tạo version mới, không ghi đè version cũ. | Bắt buộc |
| FR-15 | Lỗi xử lý dừng tại module bị lỗi và cho phép thử lại tối đa ba lần tại đúng bước đó. | Bắt buộc |
| FR-16 | Nhà tuyển dụng có thể đăng ký tài khoản (hỗ trợ mã mời tùy chọn), đăng nhập bằng tên đăng nhập hoặc email, đổi mật khẩu (thu hồi phiên thiết bị khác), đặt lại mật khẩu qua email SMTP (token dùng 1 lần, hiệu lực 15 phút) và xem nhật ký hoạt động bảo mật. | Bắt buộc |

## Yêu cầu phi chức năng

- **Riêng tư:** CV gốc ở vùng riêng tư, không hiển thị cho recruiter và lưu tối đa 14 ngày tính từ lúc xử lý thành công hoặc phát hiện lỗi.
- **Bảo mật:** mật khẩu băm bằng `bcrypt`, chống dò mật khẩu (khóa 15 phút sau 5 lần đăng nhập sai liên tiếp); session dùng cookie HttpOnly, Secure, SameSite; token đặt lại mật khẩu băm SHA-256; thông tin định danh được mã hóa riêng (Fernet); token công khai ngẫu nhiên và có hạn sử dụng.
- **Giải thích được:** mỗi điểm có điểm theo tiêu chí, phương pháp so khớp, bằng chứng, thông tin thiếu và trạng thái không chắc chắn.
- **Deterministic:** module chấm không giao việc quyết định điểm hoặc xếp hạng cuối cho LLM.
- **Audit:** hành động ghi actor, session, IP, thời gian, đối tượng và kết quả.
- **Khả năng phục hồi:** lỗi phải tạo trạng thái có thể xử lý lại; lỗi trích xuất không được âm thầm biến thành điểm 0.
- **Tối thiểu hóa dữ liệu:** contact, giới tính, tuổi, ảnh và địa điểm không tham gia chấm điểm; các mục `awards` và `publications` được khử nhận dạng thành nhãn an toàn gộp trùng trước khi gửi Gemini, chỉ hiển thị tham khảo (“Không tính điểm”) và không tham gia tính điểm hay xếp hạng.
