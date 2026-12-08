# 3.6 Các Use Case chi tiết và Đặc tả chức năng

Danh mục gồm 12 chức năng của Ứng viên và Nhà tuyển dụng, trình bày theo bố cục chuẩn mẫu khóa luận Khoa CNTT IUH (mỗi mục gồm `3.6.N.1 Đặc tả chức năng` với bảng 2 cột `Tác nhân | Hệ thống` và `3.6.N.2 Sơ đồ tuần tự`). `INT-01` là tương tác xử lý nền thuộc `UC-03`, không phải use case độc lập.

---

## 3.6.1 Đặc tả chức năng đăng nhập

### 3.6.1.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Đăng nhập** |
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
| | 4. Hệ thống tạo phiên đăng nhập (tối đa 5 phiên, hiệu lực 8 giờ), ghi nhật ký và cấp cookie phiên. |
| | 5. Hệ thống chuyển hướng đến trang danh sách tin tuyển dụng. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 3.1. Tài khoản đang bị khóa tạm thời (do sai 5 lần liên tiếp trong 15 phút): hệ thống thông báo tài khoản đang bị khóa và kết thúc. |
| | 3.2. Thông tin đăng nhập không hợp lệ: hệ thống báo lỗi, tăng số lần đăng nhập sai cho tài khoản tìm thấy và kết thúc. |

### 3.6.1.2 Sơ đồ tuần tự
*(Xem Hình 3.6 — tệp `report/diagrams/3_6_3_14_3_15_3_16_seq_xac_thuc.drawio`, trang `UC-01`)*

---

## 3.6.2 Đặc tả chức năng quản lý tin tuyển dụng

### 3.6.2.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Quản lý tin tuyển dụng** |
| **Mục đích:** | Tạo mới hoặc chỉnh sửa tin tuyển dụng, chuẩn hóa JD và quản lý phiên bản JD. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng nhập hoặc cập nhật nội dung JD, thời gian nhận hồ sơ (UTC+07:00), hạn mức (1–100) và trạng thái tin. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập thành công.<br>Khi chỉnh sửa, tin tuyển dụng phải thuộc quyền sở hữu của nhà tuyển dụng hiện tại. |
| **Điều kiện sau:** | Thành công: tin tuyển dụng và bản chụp JD hợp lệ được lưu.<br>Thất bại: tin không được mở tuyển từ JD lỗi; xung đột phiên bản không ghi đè dữ liệu mới. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập nội dung JD, thời gian nhận hồ sơ, hạn mức, trọng số và trạng thái. | |
| 2. Nhà tuyển dụng nhấn lưu tin tuyển dụng. | |
| | 3. Hệ thống kiểm tra dữ liệu đầu vào, lọc bỏ nội dung không dùng để chấm điểm và chuẩn hóa JD. |
| | 4. Hệ thống lưu tin và tạo bản chụp phiên bản JD hợp lệ (bảo toàn phiên bản đã có hồ sơ sử dụng). |
| | 5. Hệ thống ghi nhật ký và hiển thị trang chi tiết tin tuyển dụng. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 2.1. Nhà tuyển dụng sửa tin tuyển dụng hiện có. | |
| | 2.1.1. Hệ thống kiểm tra phiên bản bản ghi (khóa lạc quan) trước khi ghi ở bước 4; nếu phiên bản cũ thì trả lỗi `409`, không ghi đè và kết thúc. |
| 2.2. Nhà tuyển dụng chọn mở tuyển ngay hoặc lưu bản nháp khi tạo mới. | |
| | 2.2.1. Nếu chọn mở ngay, hệ thống đánh dấu xác nhận JD hợp lệ và mở tuyển; nếu chọn bản nháp, hệ thống lưu nháp và yêu cầu xác nhận JD trước khi mở sau này. |
| | 3.1. JD không chuẩn hóa được: hệ thống lưu trạng thái nháp kèm thông báo lỗi, không mở tuyển và cung cấp nút thử lại chuẩn hóa JD. |

### 3.6.2.2 Sơ đồ tuần tự
*(Xem Hình 3.7 — tệp `report/diagrams/3_7_seq_uc02_quan_ly_tin.drawio`)*

---

## 3.6.3 Đặc tả chức năng nộp CV

### 3.6.3.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Nộp CV** |
| **Mục đích:** | Tiếp nhận hồ sơ ứng tuyển hợp lệ từ ứng viên kèm xác nhận quyền riêng tư. |
| **Mô tả:** | Use case này cho phép ứng viên tải lên tệp CV (PDF/DOCX, tối đa 10 MB), cung cấp thông tin liên hệ và đồng ý xử lý dữ liệu. |
| **Tác nhân:** | Ứng viên |
| **Điều kiện trước:** | Ứng viên đã chọn một vị trí tuyển dụng đang mở.<br>Hệ thống đang hoạt động. |
| **Điều kiện sau:** | Thành công: tạo hồ sơ ở trạng thái `RECEIVED`, mã hóa liên hệ, cấp mã truy cập (hiệu lực 30 ngày) và đăng ký tác vụ xử lý nền.<br>Thất bại: không tiếp nhận hồ sơ không hợp lệ. |

**Luồng sự kiện chính (Basic flows)**

| Ứng viên | Hệ thống |
| :--- | :--- |
| 1. Ứng viên nhập họ tên, email, số điện thoại, chọn tệp CV và tích đồng ý xử lý dữ liệu. | |
| 2. Ứng viên nhấn nút nộp hồ sơ. | |
| | 3. Hệ thống kiểm tra tin đang nhận hồ sơ, dữ liệu liên hệ, xác nhận đồng ý và định dạng thực của tệp. |
| | 4. Hệ thống kiểm tra trùng lặp, lưu tệp CV theo mã UUID và mã hóa thông tin liên hệ. |
| | 5. Hệ thống tạo bản ghi hồ sơ `RECEIVED`, cấp mã truy cập (lưu dạng băm) và đăng ký tác vụ nền (`INT-01`). |
| | 6. Hệ thống hiển thị trang xác nhận tiếp nhận hồ sơ. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 3.1. Tệp sai định dạng, vượt quá 10 MB, thiếu đồng ý xử lý hoặc thông tin liên hệ không hợp lệ: hệ thống báo lỗi, không tạo hồ sơ và kết thúc. |
| | 3.2. Tin đã hết hạn, đủ hạn mức hoặc tệp bị từ chối do trùng lặp: hệ thống báo lỗi và kết thúc. |
| | 4.1. Hệ thống phát hiện cùng email nộp tệp CV khác cho cùng tin tuyển dụng, đánh dấu bản nộp trước đã bị thay thế (vẫn lưu để kiểm toán) và tiếp tục bước 5. |

### 3.6.3.2 Sơ đồ tuần tự
*(Xem Hình 3.8 — tệp `report/diagrams/3_8_3_13_seq_nop_ho_so.drawio`, trang `UC-03`; luồng nền xem Hình 3.18 — trang `INT-01`)*

---

## 3.6.4 Đặc tả chức năng yêu cầu xử lý lại hồ sơ

### 3.6.4.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Yêu cầu xử lý lại hồ sơ** |
| **Mục đích:** | Khởi chạy lại đúng bước bị lỗi hoặc chạy lại trích xuất cho hồ sơ ứng viên. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng yêu cầu thử lại bước lỗi (tối đa 3 lượt cộng dồn) hoặc chạy lại trích xuất và chấm điểm. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng chứa hồ sơ.<br>Hồ sơ đang ở trạng thái lỗi có thể thử lại (hoặc đủ điều kiện chạy lại trích xuất). |
| **Điều kiện sau:** | Thành công: tác vụ nền khởi chạy lại từ bước tương ứng.<br>Hết lượt thử lại: hồ sơ chuyển sang `REVIEW_REQUIRED`. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng chọn chức năng thử lại trên hồ sơ gặp lỗi. | |
| | 2. Hệ thống xác thực quyền sở hữu, kiểm tra trạng thái lỗi và số lượt thử lại hiện tại. |
| | 3. Hệ thống tăng số lượt thử lại, đặt trạng thái về đúng bước cần chạy và ghi nhật ký. |
| | 4. Hệ thống đăng ký tác vụ nền từ bước lỗi và hiển thị tiến trình xử lý. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 1.1. Nhà tuyển dụng chọn chạy lại trích xuất cho hồ sơ. | |
| | 1.1.1. Hệ thống kiểm tra quyền đồng ý xử lý, PDF đã che còn tồn tại và hồ sơ không đang chạy; xóa điểm cũ, đặt `EXTRACTING`, ghi nhật ký rồi chạy lại bỏ qua cache. *(Lưu ý: với hồ sơ cũ đã xử lý trước khi cập nhật chính sách khử nhận dạng `Awards`/`Publications`, cần xử lý lại từ bước khử nhận dạng thay vì chỉ trích xuất lại).* |
| | 2.1. Đã hết 3 lượt thử lại cộng dồn: hệ thống chuyển hồ sơ sang `REVIEW_REQUIRED`, không khởi chạy lại và kết thúc. |
| | 2.2. Không thuộc quyền sở hữu (trả `404`) hoặc trạng thái không hợp lệ để thử lại (trả `409`): hệ thống báo lỗi và kết thúc. |

### 3.6.4.2 Sơ đồ tuần tự
*(Xem Hình 3.9 — tệp `report/diagrams/3_9_3_18_seq_pipeline_ngam.drawio`, trang `UC-04`)*

---

## 3.6.5 Đặc tả chức năng đánh giá hồ sơ ẩn danh

### 3.6.5.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Đánh giá hồ sơ ẩn danh** |
| **Mục đích:** | Xem xét năng lực ứng viên dựa trên bằng chứng đã khử nhận dạng mà không lộ danh tính. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng xem PDF đã che, điểm chi tiết, bằng chứng khớp, tiêu chí còn thiếu và đánh dấu hồ sơ. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng.<br>Hồ sơ đã có kết quả xử lý để đánh giá. |
| **Điều kiện sau:** | Nhà tuyển dụng xem được kết quả theo đúng quyền truy cập; thông tin liên hệ và tên tệp gốc vẫn bị ẩn nếu chưa mở liên hệ. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng chọn một hồ sơ theo mã ẩn danh từ danh sách ứng viên. | |
| | 2. Hệ thống kiểm tra quyền sở hữu và đọc dữ liệu hồ sơ, phiên bản JD gắn kèm cùng đánh giá đã lưu. |
| | 3. Hệ thống hiển thị PDF đã che, bảng điểm theo tiêu chí, bằng chứng khớp, tiêu chí còn thiếu và (nếu có) nhãn an toàn đã gộp trùng của Giải thưởng/Công bố khoa học ở chế độ “Không tính điểm” (không kèm tên gốc, năm hay số lượng). |
| 4. Nhà tuyển dụng đối chiếu dữ liệu để đánh giá năng lực ứng viên. | |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Hồ sơ không tồn tại hoặc không thuộc quyền sở hữu: hệ thống trả lỗi `404` và kết thúc. |
| | 3.1. Thông tin liên hệ đã được mở trước đó qua `UC-06`: hệ thống hiển thị phần liên hệ theo cờ hiện tại. |
| 4.1. Nhà tuyển dụng đánh dấu hoặc bỏ đánh dấu hồ sơ. | |
| | 4.1.1. Hệ thống lưu trạng thái đánh dấu, ghi nhật ký và cập nhật lại trang hồ sơ. |

### 3.6.5.2 Sơ đồ tuần tự
*(Xem Hình 3.10 — tệp `report/diagrams/3_10_3_17_seq_danh_gia_an_danh.drawio`, trang `UC-05`)*

---

## 3.6.6 Đặc tả chức năng mở thông tin liên hệ

### 3.6.6.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Mở thông tin liên hệ** |
| **Mục đích:** | Giải mã và hiển thị thông tin liên hệ thật của ứng viên kèm lưu vết kiểm toán. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng yêu cầu mở thông tin liên hệ sau khi xác nhận và ghi nhận vào nhật ký mở liên hệ. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng chứa hồ sơ.<br>Ứng viên đã đồng ý cho phép liên hệ. |
| **Điều kiện sau:** | Thành công: bật cờ hiển thị liên hệ, ghi nhật ký và hiển thị họ tên, email, số điện thoại, tên tệp gốc.<br>Thất bại: trạng thái ẩn danh giữ nguyên. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhấn mở thông tin liên hệ và gửi xác nhận kèm lý do. | |
| | 2. Hệ thống kiểm tra quyền sở hữu tin tuyển dụng và trạng thái đồng ý liên hệ của ứng viên. |
| | 3. Hệ thống ghi nhật ký mở liên hệ, bật cờ hiển thị và chuyển hướng về trang chi tiết hồ sơ. |
| | 4. Hệ thống giải mã dữ liệu liên hệ và hiển thị họ tên, email, điện thoại cùng tên tệp CV gốc. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 1.1. Nhà tuyển dụng hủy thao tác trước khi gửi: giữ nguyên trạng thái ẩn danh và kết thúc. | |
| | 1.2. Lý do mở để trống: hệ thống ghi nội dung lý do mặc định vào nhật ký và tiếp tục bước 2. |
| | 2.1. Không thuộc quyền sở hữu (trả `404`) hoặc ứng viên chưa đồng ý liên hệ (trả `409`): hệ thống không bật cờ hiển thị và kết thúc. |

*(Lưu ý hiện trạng: FR-10 nêu ý định mở sau sơ tuyển; backend hiện chưa cưỡng chế điều kiện `shortlisted` hoặc `DONE`, và nhật ký mở liên hệ có thể bị xóa khi xóa hồ sơ).*

### 3.6.6.2 Sơ đồ tuần tự
*(Xem Hình 3.11 — tệp `report/diagrams/3_11_seq_uc06_mo_lien_he.drawio`)*

---

## 3.6.7 Đặc tả chức năng xem tin tuyển dụng

### 3.6.7.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Xem tin tuyển dụng** |
| **Mục đích:** | Cho phép ứng viên tìm kiếm vị trí đang mở và xem chi tiết yêu cầu JD trước khi nộp CV. |
| **Mô tả:** | Use case này hiển thị danh sách tin tuyển dụng công khai còn hạn và còn hạn mức, cùng chi tiết yêu cầu của từng vị trí. |
| **Tác nhân:** | Ứng viên |
| **Điều kiện trước:** | Cổng ứng viên đang hoạt động. |
| **Điều kiện sau:** | Ứng viên xem được thông tin tuyển dụng công khai; không truy cập được dữ liệu hồ sơ của người khác. |

**Luồng sự kiện chính (Basic flows)**

| Ứng viên | Hệ thống |
| :--- | :--- |
| 1. Ứng viên truy cập trang danh sách vị trí tuyển dụng đang mở. | |
| | 2. Hệ thống lọc và hiển thị các tin công khai đang trong thời hạn nhận hồ sơ và còn hạn mức. |
| 3. Ứng viên chọn một vị trí tuyển dụng để xem chi tiết. | |
| | 4. Hệ thống hiển thị đầy đủ yêu cầu JD và điều kiện ứng tuyển của vị trí. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Không có tin tuyển dụng nào đang mở phù hợp: hệ thống hiển thị danh sách trống và kết thúc. |
| | 4.1. Tin đã đóng, hết hạn hoặc đủ hạn mức: hệ thống hiển thị thông báo không nhận hồ sơ và kết thúc. |

### 3.6.7.2 Sơ đồ tuần tự
*(Xem Hình 3.12 — tệp `report/diagrams/3_12_seq_uc07_xem_tin.drawio`)*

---

## 3.6.8 Đặc tả chức năng theo dõi tiến trình và xem kết quả cá nhân

### 3.6.8.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Theo dõi tiến trình và xem kết quả cá nhân** |
| **Mục đích:** | Cho phép ứng viên theo dõi tiến trình xử lý và xem kết quả đánh giá của riêng hồ sơ vừa nộp ngay trên trang xác nhận. |
| **Mô tả:** | Use case này sử dụng mã truy cập riêng tư (`candidate_access_token`) được gắn ngầm vào trang xác nhận `/submit/{job_id}` để tự động cập nhật trạng thái xử lý và hiển thị điểm cùng bằng chứng được phép xem. |
| **Tác nhân:** | Ứng viên |
| **Điều kiện trước:** | Ứng viên vừa nộp CV thành công và đang mở trang xác nhận tiếp nhận có gắn mã truy cập còn hiệu lực. |
| **Điều kiện sau:** | Thành công: ứng viên chỉ xem được trạng thái và kết quả của đúng hồ sơ gắn mã (không lộ xếp hạng nội bộ hay thông tin liên hệ).<br>Thất bại: không trả dữ liệu riêng tư. |

**Luồng sự kiện chính (Basic flows)**

| Ứng viên | Hệ thống |
| :--- | :--- |
| 1. Sau khi nộp CV, ứng viên giữ mở trang xác nhận để theo dõi tiến trình xử lý. | |
| | 2. Trang xác nhận tự động gửi mã truy cập đến API trạng thái; hệ thống xác thực mã và trả trạng thái hiện tại của đúng hồ sơ. |
| | 3. Khi hồ sơ đạt trạng thái `DONE`, trang xác nhận tự động gọi API kết quả cá nhân; hệ thống trả điểm số và bằng chứng được phép hiển thị lên màn hình. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Mã truy cập không hợp lệ hoặc đã hết hạn: hệ thống trả lỗi `401` và kết thúc. |
| | 2.2. Hồ sơ đang trong quá trình xử lý: trang tiếp tục tự động cập nhật định kỳ (quay lại bước 2). |
| | 2.3. Hồ sơ ở trạng thái lỗi hoặc `REVIEW_REQUIRED`: hiển thị trạng thái cần xử lý và kết thúc. |
| | 3.1. Kết quả chưa sẵn sàng: hệ thống trả lỗi `409`, giữ trang theo dõi và quay lại bước 2. |

*(Lưu ý hiện trạng: Mã truy cập hiện chỉ dùng nội bộ trong trang xác nhận ngay sau khi nộp CV; hệ thống chưa hiển thị liên kết lưu lại hoặc gửi email mã tra cứu để ứng viên mở xem lại sau khi đã đóng tab trình duyệt).*

### 3.6.8.2 Sơ đồ tuần tự
*(Xem Hình 3.13 — tệp `report/diagrams/3_8_3_13_seq_nop_ho_so.drawio`, trang `UC-08`)*

---

## 3.6.9 Đặc tả chức năng đăng ký tài khoản

### 3.6.9.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Đăng ký tài khoản** |
| **Mục đích:** | Tạo mới tài khoản nhà tuyển dụng để sử dụng cổng quản trị tuyển dụng. |
| **Mô tả:** | Use case này cho phép nhà tuyển dụng đăng ký tài khoản mới khi có mã mời hợp lệ nhằm hạn chế tạo tài khoản rác (spam). |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Chức năng đăng ký tài khoản đang hoạt động và nhà tuyển dụng đã được cấp mã mời đăng ký hợp lệ. |
| **Điều kiện sau:** | Thành công: tài khoản mới được lưu trong cơ sở dữ liệu (chưa tự cấp phiên đăng nhập).<br>Thất bại: không tạo tài khoản mới. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập thông tin tài khoản, mã mời đăng ký, mật khẩu (8–128 ký tự gồm chữ hoa, chữ thường, chữ số) và xác nhận mật khẩu. | |
| 2. Nhà tuyển dụng nhấn đăng ký. | |
| | 3. Hệ thống kiểm tra hợp lệ dữ liệu, xác thực mã mời đăng ký bắt buộc và kiểm tra trùng tên đăng nhập/email. |
| | 4. Hệ thống băm mật khẩu, tạo bản ghi tài khoản mới và ghi nhật ký. |
| | 5. Hệ thống chuyển hướng đến trang đăng nhập. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 3.1. Thiếu hoặc sai mã mời, dữ liệu không hợp lệ, mật khẩu không đạt quy tắc hoặc trùng tên đăng nhập/email: hệ thống trả lỗi `400`, không tạo tài khoản và kết thúc. |

### 3.6.9.2 Sơ đồ tuần tự
*(Xem Hình 3.14 — tệp `report/diagrams/3_6_3_14_3_15_3_16_seq_xac_thuc.drawio`, trang `UC-09`)*

---

## 3.6.10 Đặc tả chức năng đổi mật khẩu

### 3.6.10.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Đổi mật khẩu** |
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
| | 3. Hệ thống đối chiếu mật khẩu hiện tại và kiểm tra quy tắc mật khẩu mới. |
| | 4. Hệ thống cập nhật mật khẩu đã băm, thu hồi toàn bộ các phiên đăng nhập khác và ghi nhật ký. |
| | 5. Hệ thống hiển thị thông báo đổi mật khẩu thành công trên trang tài khoản. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 1.1. Nhà tuyển dụng hủy hoặc không gửi yêu cầu: mật khẩu giữ nguyên và kết thúc. | |
| | 3.1. Mật khẩu hiện tại sai, mật khẩu mới trùng mật khẩu cũ hoặc không đạt quy tắc bảo mật: hệ thống báo lỗi `400` và kết thúc. |

### 3.6.10.2 Sơ đồ tuần tự
*(Xem Hình 3.15 — tệp `report/diagrams/3_6_3_14_3_15_3_16_seq_xac_thuc.drawio`, trang `UC-10`)*

---

## 3.6.11 Đặc tả chức năng đặt lại mật khẩu

### 3.6.11.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Đặt lại mật khẩu** |
| **Mục đích:** | Khôi phục quyền truy cập cho nhà tuyển dụng khi quên mật khẩu thông qua liên kết email dùng một lần. |
| **Mô tả:** | Use case này tạo mã đặt lại mật khẩu lưu dạng băm SHA-256 (hiệu lực 15 phút), gửi qua email SMTP và thu hồi toàn bộ phiên cũ sau khi đổi mật khẩu. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Tài khoản có địa chỉ email đã đăng ký.<br>Dịch vụ email SMTP đã được cấu hình sẵn sàng. |
| **Điều kiện sau:** | Thành công: mật khẩu mới có hiệu lực, mã đặt lại bị vô hiệu và toàn bộ phiên cũ bị thu hồi.<br>Thất bại: mật khẩu không thay đổi. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập email đã đăng ký và gửi yêu cầu quên mật khẩu. | |
| | 2. Hệ thống tạo mã dùng một lần (hạn 15 phút), lưu bản băm SHA-256 và gửi liên kết đặt lại qua email. |
| 3. Nhà tuyển dụng mở liên kết từ email, nhập mật khẩu mới kèm xác nhận và gửi biểu mẫu. | |
| | 4. Hệ thống xác thực mã, cập nhật mật khẩu mới, vô hiệu hóa mã đã dùng, thu hồi toàn bộ phiên cũ và yêu cầu đăng nhập lại. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| | 2.1. Email không tồn tại trong hệ thống: trả thông báo chung, không tạo mã hay gửi email và kết thúc. |
| | 2.2. Dịch vụ email thiếu cấu hình hoặc gửi lỗi: trả lỗi `503` và kết thúc. |
| | 4.1. Mã sai, hết hạn, đã sử dụng hoặc mật khẩu mới không hợp lệ: trả lỗi `400`, không đổi mật khẩu và kết thúc. |

### 3.6.11.2 Sơ đồ tuần tự
*(Xem Hình 3.16 — tệp `report/diagrams/3_6_3_14_3_15_3_16_seq_xac_thuc.drawio`, trang `UC-11`)*

---

## 3.6.12 Đặc tả chức năng điều chỉnh kết quả đánh giá

### 3.6.12.1 Đặc tả chức năng

| Mục | Nội dung |
| :--- | :--- |
| **Use case:** | **Điều chỉnh kết quả đánh giá** |
| **Mục đích:** | Cho phép nhà tuyển dụng tùy chỉnh trọng số các nhóm tiêu chí hoặc hiệu chỉnh độ tin cậy trường dữ liệu để tính lại điểm. |
| **Mô tả:** | Use case này tính lại điểm tổng hợp từ điểm thành phần đã lưu theo trọng số riêng do nhà tuyển dụng điều chỉnh (tổng 100%), không làm thay đổi dữ liệu trích xuất gốc. |
| **Tác nhân:** | Nhà tuyển dụng |
| **Điều kiện trước:** | Nhà tuyển dụng đã đăng nhập và sở hữu tin tuyển dụng chứa hồ sơ.<br>Hồ sơ đã có điểm thành phần được lưu. |
| **Điều kiện sau:** | Thành công: lưu trọng số riêng trong `score_json` và điểm dẫn xuất mới, giữ nguyên nội dung trích xuất gốc.<br>Thất bại: không lưu cấu hình không hợp lệ. |

**Luồng sự kiện chính (Basic flows)**

| Nhà tuyển dụng | Hệ thống |
| :--- | :--- |
| 1. Nhà tuyển dụng nhập trọng số mới cho các nhóm tiêu chí đang áp dụng và nhấn lưu. | |
| | 2. Hệ thống kiểm tra quyền sở hữu và xác thực tổng trọng số bằng 100%. |
| | 3. Hệ thống tính lại điểm từ điểm thành phần đã lưu, lưu trọng số riêng và ghi nhật ký. |
| | 4. Hệ thống hiển thị kết quả đánh giá đã cập nhật. |
| **Luồng sự kiện phụ (Alternative Flows):** | |
| 1.1. Nhà tuyển dụng chọn khôi phục trọng số mặc định của JD. | |
| | 1.1.1. Hệ thống xóa trọng số riêng, tính lại điểm theo trọng số JD đã lưu và chuyển đến bước 4. |
| | 2.1. Trọng số không hợp lệ (trả `400`), không có điểm thành phần (trả `409`), hoặc không có quyền sở hữu (trả `404`): hệ thống báo lỗi và kết thúc. |

### 3.6.12.2 Sơ đồ tuần tự
*(Xem Hình 3.17 — tệp `report/diagrams/3_10_3_17_seq_danh_gia_an_danh.drawio`, trang `UC-12`)*

---

## Tương tác nội bộ `INT-01` thuộc `UC-03`

Hình 3.18 (`report/diagrams/3_9_3_18_seq_pipeline_ngam.drawio`, trang `INT-01`) mô tả luồng xử lý nền sau tiếp nhận CV:
1. Worker đọc hồ sơ và kiểm tra artifact cache hợp lệ.
2. Đặt `ANONYMIZING`, tái sử dụng PDF đã che hoặc chạy khử nhận dạng; lưu artifact và chuyển `ANONYMIZED`.
3. Đặt `EXTRACTING`, kiểm tra đồng ý xử lý, dùng cache JSON hợp lệ hoặc trích xuất lại từ PDF đã che; lưu JSON hợp lệ và chuyển `EXTRACTED`.
4. Đặt `SCORING`, đọc phiên bản JD gắn với hồ sơ, tính và lưu điểm; chuyển `DONE`.

Lỗi dừng tại `ANONYMIZATION_FAILED`, `EXTRACT_FAILED` hoặc `SCORING_FAILED`. `REVIEW_REQUIRED` hiện được đặt khi yêu cầu thử lại sau khi đã hết 3 lượt.

## Nguồn đối chiếu
- SRS: `FR-01` đến `FR-16`.
- Mã nguồn: `src/ui/app.py`, `src/ui/pipeline_worker.py`, `src/ui/auth.py`, `src/anonymize/src/pipeline.py`, `src/scoring/rubric.py`.
