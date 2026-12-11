# 3.6 Các Use Case chi tiết và Đặc tả chức năng

Danh mục gồm 14 chức năng của Ứng viên và Nhà tuyển dụng, trình bày theo bố cục chuẩn mẫu khóa luận Khoa CNTT IUH (mỗi mục gồm `3.6.N.1 Đặc tả chức năng` với bảng 2 cột `Tác nhân | Hệ thống` và `3.6.N.2 Sơ đồ tuần tự`). `INT-01` là tương tác xử lý nền thuộc `UC-03`, không phải use case độc lập.

---

## 3.6.1 Đặc tả chức năng xem tin tuyển dụng

### 3.6.1.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-01 – Xem tin tuyển dụng** |
| **Mục đích:** | Cho phép ứng viên lọc, tìm kiếm vị trí đang mở và xem chi tiết yêu cầu JD trước khi nộp CV. |
| **Mô tả:** | Use case này hiển thị danh sách tin tuyển dụng công khai còn hạn và còn hạn mức (hỗ trợ lọc theo nhóm `Tất cả`, `Mới đăng`, `Sắp hết hạn` và tìm kiếm theo tên vị trí, vai trò, kỹ năng), cùng trang chi tiết yêu cầu của từng vị trí. |
| **Tác nhân:** | Ứng viên |
| **Điều kiện trước:** | Cổng ứng viên đang hoạt động. |
| **Điều kiện sau:** | Ứng viên xem được thông tin tuyển dụng công khai; không truy cập được dữ liệu hồ sơ của người khác. |

**Luồng sự kiện chính (Basic flows)**

| Ứng viên | Hệ thống |
| :--- | :--- |
| 1. Ứng viên truy cập trang danh sách vị trí tuyển dụng đang mở (`/jobs/open`). | |
| | 2. Hệ thống lọc và hiển thị các tin công khai đang trong thời hạn nhận hồ sơ, còn hạn mức kèm nhãn `Mới đăng`/`Sắp hết hạn` và ngày công khai lần đầu. |
| 3. Ứng viên lọc theo nhóm hoặc nhập từ khóa tìm kiếm, sau đó chọn một vị trí để xem chi tiết. | |
| | 4. Hệ thống hiển thị đầy đủ yêu cầu JD (6 nhóm tiêu chí) và điều kiện ứng tuyển của vị trí. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Không có tin tuyển dụng nào đang mở phù hợp bộ lọc/từ khóa: hệ thống hiển thị trạng thái trống và kết thúc. |
| | 4.1. Tin đã đóng, hết hạn hoặc đủ hạn mức: hệ thống hiển thị thông báo không còn nhận hồ sơ và kết thúc. |

### 3.6.1.2 Sơ đồ tuần tự
*(Xem Hình 3.7 — tệp `report/diagrams/3_7_seq_uc01_xem_tin.drawio`)*

---

## 3.6.2 Đặc tả chức năng nộp CV

### 3.6.2.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-02 – Nộp CV** |
| **Mục đích:** | Tiếp nhận hồ sơ ứng tuyển hợp lệ từ ứng viên kèm xác nhận quyền riêng tư. |
| **Mô tả:** | Use case này cho phép ứng viên tải lên tệp CV (PDF/DOCX, tối đa 10 MB), cung cấp thông tin liên hệ và đồng ý xử lý dữ liệu. |
| **Tác nhân:** | Ứng viên |
| **Điều kiện trước:** | Ứng viên đã chọn một vị trí tuyển dụng đang mở.<br>Hệ thống đang hoạt động. |
| **Điều kiện sau:** | Thành công: tạo hồ sơ ở trạng thái `RECEIVED`, mã hóa liên hệ bằng Fernet, cấp mã truy cập (hiệu lực 30 ngày) và đăng ký tác vụ xử lý nền.<br>Thất bại: không tiếp nhận hồ sơ không hợp lệ. |

**Luồng sự kiện chính (Basic flows)**

| Ứng viên | Hệ thống |
| :--- | :--- |
| 1. Ứng viên nhập họ tên, email, số điện thoại, chọn tệp CV và tích đồng ý xử lý dữ liệu. | |
| 2. Ứng viên nhấn nút nộp hồ sơ. | |
| | 3. Hệ thống kiểm tra tin đang nhận hồ sơ, dữ liệu liên hệ, xác nhận đồng ý và định dạng thực của tệp (PyMuPDF/ZIP XML). |
| | 4. Hệ thống kiểm tra trùng lặp nguyên tử, lưu tệp CV theo mã UUID và mã hóa thông tin liên hệ. |
| | 5. Hệ thống tạo bản ghi hồ sơ `RECEIVED`, cấp mã truy cập (lưu dạng băm SHA-256) và đăng ký tác vụ nền (`INT-01`). |
| | 6. Hệ thống hiển thị trang xác nhận tiếp nhận hồ sơ. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 3.1. Tệp sai định dạng, vượt quá 10 MB, thiếu đồng ý xử lý hoặc thông tin liên hệ không hợp lệ: hệ thống báo lỗi, không tạo hồ sơ và kết thúc. |
| | 3.2. Tin đã hết hạn, đủ hạn mức hoặc tệp bị từ chối do trùng lặp trong 24 giờ: hệ thống báo lỗi (`409`) và kết thúc. |
| | 4.1. Hệ thống phát hiện cùng email nộp tệp CV khác cho cùng tin tuyển dụng, đánh dấu bản nộp trước `is_superseded = 1` (vẫn lưu để kiểm toán, loại khỏi xếp hạng) và tiếp tục bước 5. |

### 3.6.2.2 Sơ đồ tuần tự
*(Xem Hình 3.8 — tệp `report/diagrams/3_8_3_9_seq_nop_ho_so.drawio`, trang `UC-02`; luồng nền xem tệp `report/diagrams/3_17_seq_pipeline_ngam.drawio`, trang `INT-01`)*

---

## 3.6.3 Đặc tả chức năng theo dõi tiến trình và xem kết quả cá nhân

### 3.6.3.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-03 – Theo dõi tiến trình và xem kết quả cá nhân** |
| **Mục đích:** | Cho phép ứng viên theo dõi tiến trình xử lý, xem điểm số, khung đối chiếu chi tiết CV–JD và PDF đã ẩn danh của riêng hồ sơ vừa nộp. |
| **Mô tả:** | Use case này sử dụng mã truy cập riêng tư (`candidate_access_token`) gắn ngầm vào trang xác nhận sau khi nộp CV để tự động cập nhật trạng thái xử lý, hiển thị điểm phù hợp, khung đối chiếu CV–JD đầy đủ và cho phép mở/tải PDF đã khử nhận dạng của chính mình. |
| **Tác nhân:** | Ứng viên |
| **Điều kiện trước:** | Ứng viên vừa nộp CV thành công và đang mở trang xác nhận tiếp nhận có gắn mã truy cập còn hiệu lực (hạn 30 ngày). |
| **Điều kiện sau:** | Thành công: ứng viên chỉ xem được trạng thái, điểm, khung đối chiếu CV–JD và PDF đã ẩn danh của đúng hồ sơ gắn mã (không lộ xếp hạng nội bộ, nhận xét tuyển dụng hay thông tin ứng viên khác).<br>Thất bại: không trả dữ liệu riêng tư. |

**Luồng sự kiện chính (Basic flows)**

| Ứng viên | Hệ thống |
| :--- | :--- |
| 1. Sau khi nộp CV, ứng viên giữ mở trang xác nhận để theo dõi tiến trình xử lý. | |
| | 2. Trang xác nhận tự động gửi mã truy cập đến API `/applications/{id}/status`; hệ thống xác thực mã và trả trạng thái hiện tại của đúng hồ sơ. |
| | 3. Khi hồ sơ đạt `DONE`, trang xác nhận gọi API `/applications/{id}/result` để hiển thị điểm số và nhúng khung đối chiếu chi tiết `/applications/{id}/comparison` (dùng chung giao diện 3 trạng thái CV–JD, không lộ dữ liệu nội bộ). |
| 4. Ứng viên xem đối chiếu năng lực hoặc mở/tải tệp PDF CV đã khử nhận dạng (`/applications/{id}/anonymized`). | |
| | 5. Hệ thống xác thực lại mã truy cập và trả tệp PDF đã khử nhận dạng của đúng hồ sơ với header `Cache-Control: no-store`. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Mã truy cập không hợp lệ hoặc đã hết hạn: hệ thống trả lỗi `401` và kết thúc. |
| | 2.2. Hồ sơ đang trong quá trình xử lý: trang tiếp tục tự động cập nhật định kỳ (quay lại bước 2). |
| | 2.3. Hồ sơ ở trạng thái lỗi hoặc `REVIEW_REQUIRED`: hiển thị trạng thái chưa thể hoàn tất / cần kiểm tra thêm và dừng theo dõi. |
| | 3.1. Kết quả chưa sẵn sàng: hệ thống trả lỗi `409`, giữ trang theo dõi và quay lại bước 2. |

*(Lưu ý hiện trạng: Mã truy cập hiện chỉ gắn ngầm trong trang xác nhận ngay sau khi nộp CV; hệ thống chưa gửi email hoặc hiển thị liên kết lưu lại để ứng viên mở xem lại sau khi đã đóng trình duyệt).*

### 3.6.3.2 Sơ đồ tuần tự
*(Xem Hình 3.9 — tệp `report/diagrams/3_8_3_9_seq_nop_ho_so.drawio`, trang `UC-03`)*

---

## 3.6.4 Đặc tả chức năng đăng ký tài khoản

### 3.6.4.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-04 – Đăng ký tài khoản** |
| **Mục đích:** | Tạo mới tài khoản nhà tuyển dụng để sử dụng cổng quản trị tuyển dụng. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng đăng ký tài khoản mới; hỗ trợ kiểm tra mã mời tùy chọn theo cấu hình môi trường (`REGISTRATION_INVITE_CODE`) nhằm hạn chế tạo tài khoản rác khi triển khai. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Chức năng đăng ký tài khoản đang hoạt động; nếu môi trường cấu hình mã mời thì nhà tuyển dụng đã được cấp mã mời hợp lệ. |
| **Điều kiện sau:** | Thành công: tài khoản mới được lưu trong cơ sở dữ liệu (chưa tự cấp phiên đăng nhập) và chuyển về trang đăng nhập.<br>Thất bại: không tạo tài khoản mới. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập họ tên, tên đăng nhập, email, mật khẩu (8–128 ký tự gồm chữ hoa, chữ thường, chữ số), xác nhận mật khẩu và mã mời (nếu hệ thống yêu cầu). | |
| 2. Nhà tuyển dụng nhấn đăng ký. | |
| | 3. Hệ thống kiểm tra hợp lệ dữ liệu, xác thực mã mời (nếu cấu hình `REGISTRATION_INVITE_CODE` được bật) và kiểm tra trùng tên đăng nhập/email. |
| | 4. Hệ thống băm mật khẩu bằng bcrypt, tạo bản ghi tài khoản mới và ghi nhật ký `register` vào `audit_events`. |
| | 5. Hệ thống chuyển hướng đến trang đăng nhập kèm thông báo tạo tài khoản thành công. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 3.1. Sai mã mời (khi bật chế độ mã mời), dữ liệu không hợp lệ, mật khẩu không đạt quy tắc hoặc trùng tên đăng nhập/email: hệ thống trả lỗi `400`, không tạo tài khoản và kết thúc. |

### 3.6.4.2 Sơ đồ tuần tự
*(Xem Hình 3.10 — tệp `report/diagrams/3_10_3_11_3_12_3_14_seq_xac_thuc.drawio`, trang `UC-04`)*

---

## 3.6.5 Đặc tả chức năng đăng nhập

### 3.6.5.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-05 – Đăng nhập** |
| **Mục đích:** | Xác thực tài khoản nhà tuyển dụng để truy cập cổng quản lý tuyển dụng. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng đăng nhập bằng tên đăng nhập hoặc email và mật khẩu. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Tài khoản nhà tuyển dụng đã tồn tại trong hệ thống.<br>Hệ thống và dịch vụ xác thực đã đi vào hoạt động. |
| **Điều kiện sau:** | Thành công: hệ thống tạo phiên đăng nhập mới, cấp cookie phiên và hiển thị danh sách tin tuyển dụng.<br>Thất bại: không cấp phiên đăng nhập mới. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập tên đăng nhập hoặc email và mật khẩu. | |
| 2. Nhà tuyển dụng nhấn nút đăng nhập. | |
| | 3. Hệ thống đọc thông tin tài khoản, kiểm tra trạng thái khóa tạm thời và đối chiếu mật khẩu. |
| | 4. Hệ thống tạo phiên đăng nhập (tối đa 5 phiên, hiệu lực 8 giờ), ghi nhật ký vào `audit_events` và cấp cookie phiên HttpOnly. |
| | 5. Hệ thống chuyển hướng đến trang danh sách tin tuyển dụng. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 3.1. Tài khoản đang bị khóa tạm thời (do sai 5 lần liên tiếp trong 15 phút): hệ thống thông báo tài khoản đang bị khóa và kết thúc. |
| | 3.2. Thông tin đăng nhập không hợp lệ: hệ thống báo lỗi, tăng số lần đăng nhập sai cho tài khoản tìm thấy và kết thúc. |

### 3.6.5.2 Sơ đồ tuần tự
*(Xem Hình 3.11 — tệp `report/diagrams/3_10_3_11_3_12_3_14_seq_xac_thuc.drawio`, trang `UC-05`)*

---

## 3.6.6 Đặc tả chức năng đặt lại mật khẩu

### 3.6.6.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-06 – Đặt lại mật khẩu** |
| **Mục đích:** | Khôi phục quyền truy cập cho nhà tuyển dụng khi quên mật khẩu thông qua liên kết email dùng một lần. |
| **Mô tả:** | Use case này tạo mã đặt lại mật khẩu lưu dạng băm SHA-256 (hiệu lực 15 phút), gửi qua email SMTP và thu hồi toàn bộ phiên cũ sau khi đổi mật khẩu. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Tài khoản có địa chỉ email đã đăng ký.<br>Dịch vụ email SMTP đã được cấu hình sẵn sàng. |
| **Điều kiện sau:** | Thành công: mật khẩu mới có hiệu lực, mã đặt lại bị vô hiệu và toàn bộ phiên cũ bị thu hồi.<br>Thất bại: mật khẩu không thay đổi. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập email đã đăng ký và gửi yêu cầu quên mật khẩu. | |
| | 2. Hệ thống tạo mã dùng một lần (hạn 15 phút), lưu bản băm SHA-256 vào `password_reset_tokens` và gửi liên kết đặt lại qua email. |
| 3. Nhà tuyển dụng mở liên kết từ email, nhập mật khẩu mới kèm xác nhận và gửi biểu mẫu. | |
| | 4. Hệ thống xác thực mã, cập nhật mật khẩu mới, vô hiệu hóa mã đã dùng (`used_at`), thu hồi toàn bộ phiên cũ và yêu cầu đăng nhập lại. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Email không tồn tại trong hệ thống: trả thông báo chung, không tạo mã hay gửi email và kết thúc. |
| | 2.2. Dịch vụ email thiếu cấu hình hoặc gửi lỗi: trả lỗi `503` và kết thúc. |
| | 4.1. Mã sai, hết hạn, đã sử dụng hoặc mật khẩu mới không hợp lệ: trả lỗi `400`, không đổi mật khẩu và kết thúc. |

### 3.6.6.2 Sơ đồ tuần tự
*(Xem Hình 3.12 — tệp `report/diagrams/3_10_3_11_3_12_3_14_seq_xac_thuc.drawio`, trang `UC-06`)*

---

## 3.6.7 Đặc tả chức năng quản lý tài khoản và nhật ký bảo mật

### 3.6.7.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-07 – Quản lý tài khoản và nhật ký bảo mật** |
| **Mục đích:** | Cho phép nhà tuyển dụng xem, cập nhật thông tin cá nhân, kiểm tra nhật ký hoạt động bảo mật và đăng xuất an toàn. |
| **Mô tả:** | Use case này cung cấp trang tài khoản (`/account`) hiển thị thông tin tài khoản, số phiên đăng nhập đang hoạt động, 20 sự kiện kiểm toán gần nhất từ `audit_events`, cho phép cập nhật họ tên/email và đăng xuất khỏi phiên hiện tại. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập bằng phiên làm việc hợp lệ. |
| **Điều kiện sau:** | Thành công: thông tin cá nhân mới được lưu (hoặc phiên hiện tại bị thu hồi khi đăng xuất) và ghi nhận vào `audit_events`.<br>Thất bại: giữ nguyên thông tin cũ và hiển thị thông báo lỗi. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng truy cập trang `Tài khoản & Bảo mật` (`/account`). | |
| | 2. Hệ thống xác thực phiên đăng nhập, đọc thông tin tài khoản, đếm số phiên đang hoạt động (`sessions`) và truy vấn 20 sự kiện gần nhất trong `audit_events`. |
| | 3. Hệ thống hiển thị hồ sơ cá nhân, thống kê phiên hoạt động và bảng nhật ký hoạt động bảo mật. |
| 4. Nhà tuyển dụng chỉnh sửa họ tên hoặc email và nhấn lưu thông tin. | |
| | 5. Hệ thống kiểm tra họ tên khác rỗng, định dạng email và tính duy nhất của email trong bảng `recruiters`. |
| | 6. Hệ thống cập nhật `full_name`, `email`, `updated_at`, ghi sự kiện `profile_update` vào `audit_events` và hiển thị thông báo đã lưu. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Phiên hết hạn hoặc không hợp lệ: hệ thống chuyển hướng về trang đăng nhập (`/recruiter/login`) và kết thúc. |
| | 5.1. Họ tên trống, email sai định dạng hoặc email đã thuộc tài khoản khác: trả lỗi `400`, giữ nguyên dữ liệu cũ và hiển thị thông báo lỗi. |
| 4.1. Nhà tuyển dụng chọn nút `Đăng xuất` (`/logout`). | |
| | 4.1.1. Hệ thống xóa phiên hiện tại trong bảng `sessions`, xóa cookie `session_id`, ghi sự kiện `logout` vào `audit_events` và chuyển về trang đăng nhập. |

### 3.6.7.2 Sơ đồ tuần tự
*(Xem Hình 3.13 — tệp `report/diagrams/3_13_3_16_seq_dot_tuyen_va_tai_khoan.drawio`, trang `UC-07`)*

---

## 3.6.8 Đặc tả chức năng đổi mật khẩu

### 3.6.8.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-08 – Đổi mật khẩu** |
| **Mục đích:** | Cho phép nhà tuyển dụng thay đổi mật khẩu hiện tại và thu hồi các phiên đăng nhập khác. |
| **Mô tả:** | Use case này xác thực mật khẩu hiện tại trước khi cập nhật mật khẩu mới và đăng xuất các thiết bị khác. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập bằng phiên làm việc hợp lệ. |
| **Điều kiện sau:** | Thành công: mật khẩu mới có hiệu lực, giữ nguyên phiên hiện tại và thu hồi các phiên khác.<br>Thất bại: mật khẩu giữ nguyên. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập mật khẩu hiện tại, mật khẩu mới và xác nhận mật khẩu mới. | |
| 2. Nhà tuyển dụng nhấn lưu thay đổi. | |
| | 3. Hệ thống đối chiếu mật khẩu hiện tại và kiểm tra quy tắc mật khẩu mới (khác mật khẩu cũ, đạt quy tắc bảo mật). |
| | 4. Hệ thống cập nhật mật khẩu đã băm, thu hồi toàn bộ các phiên đăng nhập khác và ghi nhật ký `password_change`. |
| | 5. Hệ thống hiển thị thông báo đổi mật khẩu thành công trên trang tài khoản. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 1.1. Nhà tuyển dụng hủy hoặc không gửi yêu cầu: mật khẩu giữ nguyên và kết thúc. | |
| | 3.1. Mật khẩu hiện tại sai, mật khẩu mới trùng mật khẩu cũ hoặc không đạt quy tắc bảo mật: hệ thống báo lỗi `400` và kết thúc. |

### 3.6.8.2 Sơ đồ tuần tự
*(Xem Hình 3.14 — tệp `report/diagrams/3_10_3_11_3_12_3_14_seq_xac_thuc.drawio`, trang `UC-08`)*

---

## 3.6.9 Đặc tả chức năng quản lý tin tuyển dụng

### 3.6.9.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-09 – Quản lý tin tuyển dụng** |
| **Mục đích:** | Tạo mới, chỉnh sửa, chuyển trạng thái hoặc xóa tin tuyển dụng, chuẩn hóa JD và quản lý phiên bản JD. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng dán nội dung JD dạng văn bản tự do để chuẩn hóa tự động, cấu hình thời gian nhận hồ sơ (UTC+07:00), hạn mức (1–100), trạng thái tin (`draft`, `open`, `closed`, `archived`), điều chỉnh tỷ trọng khi chỉnh sửa và xóa tin khi đủ điều kiện. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập thành công.<br>Khi chỉnh sửa, chuyển trạng thái hoặc xóa, tin tuyển dụng phải thuộc quyền sở hữu của nhà tuyển dụng hiện tại. |
| **Điều kiện sau:** | Thành công: tin tuyển dụng và bản chụp phiên bản JD hợp lệ được lưu (hoặc cập nhật trạng thái/xóa sạch).<br>Thất bại: tin không được mở tuyển từ JD lỗi; xung đột phiên bản không ghi đè dữ liệu mới. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập tên vị trí (tùy chọn), dán nội dung JD dạng văn bản, thiết lập thời gian nhận hồ sơ, hạn mức và trạng thái phát hành. | |
| 2. Nhà tuyển dụng nhấn lưu tin tuyển dụng. | |
| | 3. Hệ thống kiểm tra dữ liệu đầu vào, lọc bỏ nội dung không dùng để chấm điểm, chuẩn hóa JD và tự động chia đều tỷ trọng cho các nhóm tiêu chí có trong JD. |
| | 4. Hệ thống lưu tin tuyển dụng, ghi mốc công khai lần đầu (`first_published_at` nếu mở ngay) và tạo bản chụp phiên bản JD hợp lệ (`jd_versions`). |
| | 5. Hệ thống ghi nhật ký vào `audit_events` và hiển thị trang chi tiết tin tuyển dụng. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 2.1. Nhà tuyển dụng chỉnh sửa tin tuyển dụng hiện có (nội dung JD, tỷ trọng nhóm tiêu chí, lịch nhận CV, hạn mức). | |
| | 2.1.1. Hệ thống kiểm tra phiên bản bản ghi (`jobs.version`, khóa lạc quan) trước khi lưu; nếu phiên bản cũ thì trả lỗi `409`, không ghi đè và kết thúc. Nếu tin đã có hồ sơ, hệ thống tạo bản chụp `jd_versions` mới để bảo toàn phiên bản JD cũ. |
| 2.2. Nhà tuyển dụng chọn lưu bản nháp khi tạo mới, sau đó xác nhận JD chuẩn hóa trước khi mở tuyển. | |
| | 2.2.1. Hệ thống lưu trạng thái `draft` với `jd_confirmed = 0`; chỉ cho chuyển sang `open` sau khi nhà tuyển dụng bấm xác nhận JD hợp lệ. |
| 2.3. Nhà tuyển dụng chuyển nhanh trạng thái tin (`Đang tuyển`, `Bản nháp`, `Đã đóng`, `Lưu trữ`) hoặc chọn xóa tin tuyển dụng. | |
| | 2.3.1. Khi đổi trạng thái sang `open`, hệ thống kiểm tra JD đã xác nhận và hạn nộp còn hiệu lực (nếu không hợp lệ trả `409`). Khi xóa tin, hệ thống chặn xóa nếu tin đang có hồ sơ ứng viên (`409`, trừ khi bật chế độ xóa dây chuyền cục bộ), nếu hợp lệ thì xóa tin cùng phiên bản JD và ghi `job_delete`. |
| | 3.1. JD không chuẩn hóa được hoặc có cảnh báo chặn: hệ thống lưu trạng thái nháp kèm thông báo lỗi, không mở tuyển và cung cấp nút thử lại chuẩn hóa JD (`retry-jd`). |

### 3.6.9.2 Sơ đồ tuần tự
*(Xem Hình 3.15 — tệp `report/diagrams/3_15_seq_uc09_quan_ly_tin.drawio`)*

---

## 3.6.10 Đặc tả chức năng tạo đợt tuyển dụng mới

### 3.6.10.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-10 – Tạo đợt tuyển dụng mới** |
| **Mục đích:** | Nhân bản nhanh một tin tuyển dụng đã có JD chuẩn hóa sang đợt tuyển dụng mới với lịch nhận hồ sơ, hạn mức và tỷ trọng riêng. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng tạo đợt tuyển kế tiếp (`Đợt 2`, `Đợt 3`...) dùng lại bản chụp JD chuẩn hóa của tin nguồn trong cùng nhóm `recruitment_round_groups` mà không cần dán hay chuẩn hóa lại JD. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng nguồn.<br>Tin tuyển dụng nguồn đã có JD chuẩn hóa hợp lệ. |
| **Điều kiện sau:** | Thành công: tạo tin tuyển dụng đợt mới với số đợt tăng dần duy nhất (`recruitment_group_id`, `round_number`), bản chụp `jd_versions` `v1`, ghi nhật ký `job_round_create` và mở trang chi tiết đợt mới.<br>Thất bại: không tạo đợt mới khi dữ liệu lỗi hoặc xung đột số đợt/phiên bản. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Từ trang chi tiết tin nguồn, nhà tuyển dụng chọn chức năng `Tạo đợt mới` (`/jobs/{id}/new-round`). | |
| | 2. Hệ thống kiểm tra quyền sở hữu, xác nhận tin nguồn đã có JD chuẩn hóa và hiển thị biểu mẫu đợt mới kèm tiêu đề gợi ý (`<Tên gốc> - Đợt N`) cùng tỷ trọng kế thừa. |
| 3. Nhà tuyển dụng cấu hình trạng thái (`Bản nháp` hoặc `Đang tuyển`), tỷ trọng tiêu chí, thời gian nhận CV, hạn mức (1–100) và nhấn tạo đợt mới. | |
| | 4. Hệ thống kiểm tra hợp lệ tỷ trọng (tổng 100%), thời gian nhận CV, hạn mức, quyền mở ngay (nếu chọn `open`) và đối chiếu khóa phiên bản nguồn/số đợt (`source_version`, `round_number`). |
| | 5. Hệ thống tạo hoặc cập nhật nhóm `recruitment_round_groups`, lưu tin đợt mới kèm bản chụp `jd_versions`, ghi nhật ký `job_round_create` và chuyển hướng sang trang chi tiết đợt mới. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Tin nguồn không thuộc quyền sở hữu (trả `404`) hoặc chưa có JD chuẩn hóa (trả `409`): hệ thống từ chối mở biểu mẫu và kết thúc. |
| | 4.1. Dữ liệu cấu hình không hợp lệ (tỷ trọng sai tổng, hạn nộp không hợp lệ, hạn mức vượt 1–100, chọn mở ngay khi JD nguồn chưa xác nhận hoặc hạn nộp ở quá khứ): trả lỗi `400`, giữ nguyên biểu mẫu kèm thông báo lỗi. |
| | 4.2. Tin nguồn đã thay đổi phiên bản hoặc số đợt đã được tạo đồng thời (`RoundConflict`): trả lỗi `409`, không tạo bản ghi trùng và kết thúc. |

### 3.6.10.2 Sơ đồ tuần tự
*(Xem Hình 3.16 — tệp `report/diagrams/3_13_3_16_seq_dot_tuyen_va_tai_khoan.drawio`, trang `UC-10`)*

---

## 3.6.11 Đặc tả chức năng yêu cầu xử lý lại hồ sơ

### 3.6.11.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-11 – Yêu cầu xử lý lại hồ sơ** |
| **Mục đích:** | Khởi chạy lại tiến trình xử lý hồ sơ từ một giai đoạn bất kỳ (`Khử nhận dạng`, `Trích xuất` hoặc `So khớp`) cho đến hoàn tất. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng bấm trực tiếp vào từng bước trên thanh tiến trình của hồ sơ (tại trang chi tiết tin hoặc trang đánh giá hồ sơ), xác nhận qua hộp thoại và khởi chạy lại từ bước đã chọn theo bộ quy tắc hiện hành. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng chứa hồ sơ.<br>Hồ sơ không đang ở trạng thái đang chạy và đáp ứng điều kiện đầu vào của bước muốn khởi chạy lại. |
| **Điều kiện sau:** | Thành công: xóa kết quả điểm và lỗi cũ, đặt trạng thái về bước được chọn (`ANONYMIZING`, `EXTRACTING` hoặc `SCORING`), ghi nhật ký `submission_reprocess` và khởi chạy tác vụ nền cho đến `DONE`.<br>Thất bại: giữ nguyên trạng thái hiện tại và trả mã lỗi tương ứng. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng bấm trực tiếp vào một bước xử lý (`Khử nhận dạng`, `Trích xuất` hoặc `So khớp`) trên hồ sơ. | |
| | 2. Hệ thống hiển thị hộp thoại xác nhận nêu rõ giai đoạn sẽ chạy lại và tác động tới kết quả hiện có. |
| 3. Nhà tuyển dụng xác nhận chạy lại. | |
| | 4. Hệ thống kiểm tra quyền sở hữu, trạng thái không đang chạy và điều kiện tiên quyết của bước đã chọn (tệp CV gốc cho `ANONYMIZING`; `gemini_consent` và PDF đã che cho `EXTRACTING`; JSON trích xuất hợp lệ cho `SCORING`). |
| | 5. Hệ thống xóa điểm cũ và lỗi cũ, cập nhật trạng thái hồ sơ về bước đã chọn (đặt lại `retry_count = 0`), ghi nhật ký `submission_reprocess` và kích hoạt tác vụ nền (`force_extract = true` khi chạy từ `ANONYMIZING` hoặc `EXTRACTING`). |
| | 6. Hệ thống hiển thị trạng thái đang chạy (hiệu ứng viền xoay trên bước đang thực thi) và tự động cập nhật tiến trình cho tới khi hoàn tất hoặc dừng tại bước lỗi. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 3.1. Nhà tuyển dụng hủy trên hộp thoại xác nhận: đóng hộp thoại, giữ nguyên trạng thái hồ sơ và kết thúc. | |
| | 4.1. Hồ sơ không thuộc quyền sở hữu (trả `404`), giai đoạn yêu cầu không hợp lệ (trả `400`), hoặc không đủ điều kiện tiên quyết / hồ sơ đang chạy / trạng thái vừa thay đổi (trả `409`): hệ thống báo lý do từ chối và kết thúc. |
| | 4.2. Trường hợp gọi trực tiếp API thử lại bước lỗi (`POST /candidates/{id}/retry`): hệ thống tăng bộ đếm `retry_count` tối đa 3 lượt cộng dồn; nếu vượt quá 3 lượt thì chuyển hồ sơ sang `REVIEW_REQUIRED` và không khởi chạy tác vụ nền. |

### 3.6.11.2 Sơ đồ tuần tự
*(Xem Hình 3.17 — tệp `report/diagrams/3_17_seq_pipeline_ngam.drawio`, trang `UC-11`)*

---

## 3.6.12 Đặc tả chức năng đánh giá hồ sơ ẩn danh

### 3.6.12.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-12 – Đánh giá hồ sơ ẩn danh** |
| **Mục đích:** | Xem xét năng lực ứng viên dựa trên bằng chứng đã khử nhận dạng, cập nhật trạng thái duyệt hoặc xóa dữ liệu hồ sơ mà không lộ danh tính. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng xem PDF đã che (mở tab mới hoặc tải xuống), đối chiếu trực quan CV–JD theo 3 trạng thái (`Khớp tiêu chí`, `Chưa đạt ngưỡng`, `Chưa có bằng chứng` kèm giải thích lý do), xem điểm chi tiết, cập nhật trạng thái duyệt 4 mức (`Chưa duyệt`, `Liên hệ`, `Đạt`, `Chưa phù hợp`) và xóa dữ liệu hồ sơ khi cần. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng.<br>Hồ sơ tồn tại trong danh sách ứng viên của tin tuyển dụng. |
| **Điều kiện sau:** | Nhà tuyển dụng xem được kết quả theo đúng quyền truy cập; thông tin liên hệ và tên tệp gốc vẫn bị ẩn nếu chưa mở qua `UC-13`; mọi thay đổi trạng thái duyệt hoặc xóa hồ sơ được ghi vào `audit_events`. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng chọn một hồ sơ theo mã ẩn danh từ danh sách ứng viên (có thể lọc theo trạng thái duyệt, tiến trình hoặc sắp xếp theo thời gian/điểm). | |
| | 2. Hệ thống kiểm tra quyền sở hữu và đọc dữ liệu hồ sơ, phiên bản JD gắn kèm cùng kết quả chấm đã lưu. |
| | 3. Hệ thống hiển thị PDF đã che (kèm tùy chọn mở tab mới, tải xuống), biểu đồ năng lực, bảng điểm theo tiêu chí, khung đối chiếu CV–JD (3 trạng thái màu kèm giải thích thiếu hụt), và (nếu có) nhãn an toàn đã gộp trùng của Giải thưởng/Công bố khoa học ở chế độ “Không tính điểm”. |
| 4. Nhà tuyển dụng đối chiếu dữ liệu để đánh giá năng lực ứng viên. | |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Hồ sơ không tồn tại hoặc không thuộc quyền sở hữu: hệ thống trả lỗi `404` và kết thúc. |
| | 3.1. Thông tin liên hệ đã được mở trước đó qua `UC-13`: hệ thống hiển thị phần liên hệ theo cờ `contact_revealed`. |
| 4.1. Nhà tuyển dụng chọn trạng thái duyệt mới (`Chưa duyệt`, `Liên hệ`, `Đạt` hoặc `Chưa phù hợp`) trên thẻ ứng viên hoặc trang chi tiết. | |
| | 4.1.1. Hệ thống kiểm tra giá trị hợp lệ (sai trả `400`), lưu `review_state`, ghi nhật ký `candidate_review_state` vào `audit_events` và cập nhật bộ đếm lọc. |
| 4.2. Nhà tuyển dụng chọn xóa dữ liệu hồ sơ và xác nhận trên hộp thoại. | |
| | 4.2.1. Hệ thống xóa bản ghi `submissions`, `candidate_access_tokens` và các tệp artifact cục bộ/S3 liên quan, ghi nhật ký `candidate_data_delete` vào `audit_events` (chỉ giữ mã ẩn danh) rồi chuyển về danh sách ứng viên. |

### 3.6.12.2 Sơ đồ tuần tự
*(Xem Hình 3.18 — tệp `report/diagrams/3_18_3_20_seq_danh_gia_an_danh.drawio`, trang `UC-12`)*

---

## 3.6.13 Đặc tả chức năng mở và ẩn thông tin liên hệ

### 3.6.13.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-13 – Mở và ẩn thông tin liên hệ** |
| **Mục đích:** | Giải mã và hiển thị thông tin liên hệ thật của ứng viên khi có sự đồng ý và xác nhận rõ ràng, hoặc ẩn lại khi không còn nhu cầu, kèm lưu vết kiểm toán bền vững. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng yêu cầu mở thông tin liên hệ sau khi xác nhận (khi ứng viên đã đồng ý `contact_consent`) hoặc ẩn lại thông tin liên hệ; mọi thao tác đều ghi nhật ký vào bảng `audit_events`. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng chứa hồ sơ.<br>Khi mở liên hệ, ứng viên phải có cờ đồng ý liên hệ (`contact_consent = 1`). |
| **Điều kiện sau:** | Mở thành công: bật `contact_revealed = 1`, ghi `contact_reveal` vào `audit_events` và hiển thị họ tên, email, số điện thoại, tên tệp gốc.<br>Ẩn thành công: đặt `contact_revealed = 0`, ghi `contact_hide` vào `audit_events` và ẩn lại thông tin liên hệ.<br>Thất bại: trạng thái ẩn danh giữ nguyên. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhấn nút mở thông tin liên hệ và xác nhận trên hộp thoại. | |
| | 2. Hệ thống kiểm tra quyền sở hữu tin tuyển dụng và cờ đồng ý liên hệ (`contact_consent`) của ứng viên. |
| | 3. Hệ thống bật cờ `contact_revealed = 1`, ghi sự kiện `contact_reveal` vào `audit_events` và chuyển hướng về trang chi tiết hồ sơ. |
| | 4. Hệ thống giải mã `contact_json` (Fernet) và hiển thị họ tên, email, số điện thoại cùng tên tệp CV gốc. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 1.1. Nhà tuyển dụng hủy thao tác trên hộp thoại xác nhận: giữ nguyên trạng thái ẩn danh và kết thúc. | |
| | 2.1. Hồ sơ không thuộc quyền sở hữu (trả `404`) hoặc ứng viên chưa đồng ý liên hệ (trả `409`): hệ thống không bật cờ hiển thị và kết thúc. |
| 4.1. Nhà tuyển dụng nhấn nút ẩn lại thông tin liên hệ (`hide-contact`). | |
| | 4.1.1. Hệ thống kiểm tra quyền sở hữu, đặt `contact_revealed = 0`, ghi sự kiện `contact_hide` vào `audit_events` và chuyển về trang hồ sơ ở trạng thái đã ẩn liên hệ. |

### 3.6.13.2 Sơ đồ tuần tự
*(Xem Hình 3.19 — tệp `report/diagrams/3_19_seq_uc13_mo_lien_he.drawio`)*

---

## 3.6.14 Đặc tả chức năng điều chỉnh kết quả đánh giá

### 3.6.14.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **UC-14 – Điều chỉnh kết quả đánh giá** |
| **Mục đích:** | Cho phép nhà tuyển dụng tùy chỉnh tỷ trọng các nhóm tiêu chí áp dụng cho riêng một hồ sơ hoặc khôi phục tỷ trọng mặc định của JD. |
| **Mô tả:** | Use case này tính lại điểm tổng hợp từ điểm thành phần đã lưu theo tỷ trọng riêng do nhà tuyển dụng phân bổ (tổng 100%) trên thanh kéo tương tác, không làm thay đổi dữ liệu trích xuất gốc và không ảnh hưởng các hồ sơ khác. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng chứa hồ sơ.<br>Hồ sơ đã có điểm thành phần (`axis_scores`) được lưu. |
| **Điều kiện sau:** | Thành công: lưu tỷ trọng riêng (`candidate_weights`, `weight_override = true`) và điểm dẫn xuất mới trong `score_json`, giữ nguyên nội dung trích xuất gốc.<br>Thất bại: không lưu cấu hình không hợp lệ. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng điều chỉnh tỷ trọng cho các nhóm tiêu chí đang áp dụng (tổng 100%) và nhấn lưu. | |
| | 2. Hệ thống kiểm tra quyền sở hữu, xác nhận hồ sơ đã có điểm thành phần và xác thực tổng tỷ trọng bằng 100%. |
| | 3. Hệ thống tính lại điểm tổng hợp từ điểm thành phần đã lưu, lưu tỷ trọng riêng vào `score_json` và ghi nhật ký `candidate_weight_override`. |
| | 4. Hệ thống hiển thị kết quả đánh giá và biểu đồ năng lực đã cập nhật. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 1.1. Nhà tuyển dụng chọn khôi phục tỷ trọng mặc định của JD (`reset_weights`). | |
| | 1.1.1. Hệ thống xóa tỷ trọng riêng, tính lại điểm theo tỷ trọng JD đã lưu, ghi nhật ký `candidate_weight_reset` và chuyển đến bước 4. |
| | 2.1. Tỷ trọng không hợp lệ (trả `400`), hồ sơ chưa có điểm thành phần (trả `409`), hoặc không có quyền sở hữu (trả `404`): hệ thống báo lỗi và kết thúc. |

### 3.6.14.2 Sơ đồ tuần tự
*(Xem Hình 3.20 — tệp `report/diagrams/3_18_3_20_seq_danh_gia_an_danh.drawio`, trang `UC-14`)*

---

## Tương tác nội bộ `INT-01` thuộc `UC-02`

Sơ đồ luồng nội bộ `INT-01` (`report/diagrams/3_17_seq_pipeline_ngam.drawio`, trang `INT-01`) mô tả luồng xử lý nền sau tiếp nhận CV:
1. Worker đọc hồ sơ và kiểm tra artifact cache hợp lệ.
2. Đặt `ANONYMIZING`, tái sử dụng PDF đã che hoặc chạy khử nhận dạng; lưu artifact và chuyển `ANONYMIZED`.
3. Đặt `EXTRACTING`, kiểm tra đồng ý xử lý, dùng cache JSON hợp lệ (nếu không yêu cầu chạy lại bỏ qua cache) hoặc trích xuất lại từ PDF đã che; lưu JSON hợp lệ và chuyển `EXTRACTED`.
4. Đặt `SCORING`, đọc phiên bản JD gắn với hồ sơ, tính và lưu điểm; chuyển `DONE`.

Lỗi dừng tại `ANONYMIZATION_FAILED`, `EXTRACT_FAILED` hoặc `SCORING_FAILED`. `REVIEW_REQUIRED` được đặt nếu gọi API `/retry` vượt quá 3 lượt cộng dồn; trên giao diện, nhà tuyển dụng khởi chạy lại trực tiếp từ từng bước qua `UC-11`.

## Nguồn đối chiếu
- SRS: `FR-01` đến `FR-16` (`docs/requirements/02-srs.md`).
- Mã nguồn: `src/ui/app.py`, `src/ui/pipeline_worker.py`, `src/ui/submission_restart.py`, `src/ui/job_rounds.py`, `src/ui/job_publication.py`, `src/ui/auth.py`, `src/anonymize/src/pipeline.py`, `src/scoring/rubric.py`.
