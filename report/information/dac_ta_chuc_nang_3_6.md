# 3.6 Đặc tả chức năng và tương tác hệ thống

Danh mục gồm 12 mục tiêu sử dụng của Ứng viên và Nhà tuyển dụng. Mỗi mã UC tương ứng một hình ellipse trong Hình 3.5.1 và một bảng đặc tả dưới đây. Các trang sơ đồ tuần tự ghi rõ mã UC; INT-01 là tương tác xử lý nền thuộc UC-03, không phải tác nhân hoặc use case độc lập.

Các giới hạn được đối chiếu với SRS và code hiện tại. Khi yêu cầu nghiệp vụ khác hiện trạng, tài liệu ghi rõ khác biệt thay vì coi đó là hành vi đã được triển khai.

## 3.6.1 Đăng nhập

| Mục | Nội dung |
|---|---|
| ID | UC-01 |
| Tên use case | Đăng nhập |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện đăng nhập. |
| Tiền điều kiện | Tài khoản đã tồn tại; dịch vụ xác thực hoạt động. |
| Sự kiện khởi động | Nhà tuyển dụng gửi thông tin đăng nhập. |
| Luồng chính | 1. Nhà tuyển dụng nhập tên đăng nhập hoặc email và mật khẩu.<br>2. Hệ thống đọc tài khoản, kiểm tra khóa tạm thời và đối chiếu mật khẩu.<br>3. Hệ thống tạo phiên đăng nhập, ghi nhật ký và cấp cookie phiên.<br>4. Hệ thống chuyển đến danh sách tin tuyển dụng. |
| Luồng rẽ nhánh | A1. Tại bước 2, tài khoản đang bị khóa: hệ thống báo khóa tạm thời và kết thúc. |
| Luồng ngoại lệ | E1. Tại bước 2, thông tin không hợp lệ: hệ thống báo lỗi, tăng số lần sai cho tài khoản tìm thấy và kết thúc. |
| Hậu điều kiện | Thành công: có phiên mới. Thất bại: không cấp phiên mới. |
| Quy tắc nghiệp vụ | FR-16; tối đa 5 phiên; hết hạn sau 8 giờ không hoạt động; sai 5 lần khóa 15 phút. |

Sơ đồ liên quan: Hình 3.6.1, trang UC-01.

## 3.6.2 Quản lý tin tuyển dụng

| Mục | Nội dung |
|---|---|
| ID | UC-02 |
| Tên use case | Quản lý tin tuyển dụng |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện quản lý tin tuyển dụng. |
| Tiền điều kiện | Đã đăng nhập; khi chỉnh sửa, tin thuộc nhà tuyển dụng hiện tại. |
| Sự kiện khởi động | Nhà tuyển dụng lưu nội dung hoặc cấu hình tin tuyển dụng. |
| Luồng chính | 1. Nhà tuyển dụng nhập JD, thời gian nhận hồ sơ, hạn mức và trạng thái.<br>2. Hệ thống kiểm tra dữ liệu; lọc nội dung không chấm điểm và chuẩn hóa JD.<br>3. Hệ thống lưu tin và bản chụp JD hợp lệ, bảo toàn phiên bản đã có hồ sơ sử dụng.<br>4. Hệ thống ghi nhật ký và hiển thị chi tiết tin tuyển dụng. |
| Luồng rẽ nhánh | A1. Tại bước 1, sửa tin hiện có: nhà tuyển dụng có thể điều chỉnh trọng số; hệ thống kiểm tra phiên bản khi ghi ở bước 3.<br>A2. Tại bước 1, chọn mở ngay: JD hợp lệ được đánh dấu xác nhận và mở tuyển. Chọn bản nháp: kết thúc ở bản nháp; khi mở sau đó phải xác nhận JD.<br>A3. Tại bước 2, thử lại JD lỗi: hệ thống chuẩn hóa lại và hiển thị kết quả; kết thúc tại trang chi tiết. |
| Luồng ngoại lệ | E1. Tại bước 2, JD không chuẩn hóa được: lưu trạng thái nháp kèm lỗi; kết thúc và không mở tuyển.<br>E2. Tại bước 3, phiên bản cũ khi sửa: trả 409; không ghi đè và kết thúc. |
| Hậu điều kiện | Thành công: tin và JD hợp lệ được lưu. Thất bại: tin không được mở từ dữ liệu lỗi; xung đột không ghi đè bản mới. |
| Quy tắc nghiệp vụ | FR-01, FR-02, FR-03, FR-13, FR-14; hạn mức được cấu hình từ 1 đến 100; thời gian hiển thị UTC+07:00. |

Sơ đồ liên quan: Hình 3.6.2.

## 3.6.3 Nộp CV

| Mục | Nội dung |
|---|---|
| ID | UC-03 |
| Tên use case | Nộp CV |
| Actor chính và actor phụ | Ứng viên; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép ứng viên thực hiện nộp cv. |
| Tiền điều kiện | Ứng viên đã chọn vị trí tuyển dụng. |
| Sự kiện khởi động | Ứng viên gửi hồ sơ ứng tuyển. |
| Luồng chính | 1. Ứng viên nhập họ tên, email, điện thoại; chọn CV và đồng ý xử lý dữ liệu.<br>2. Hệ thống kiểm tra tin đang nhận hồ sơ, dữ liệu liên hệ, đồng ý xử lý và tệp tải lên.<br>3. Hệ thống kiểm tra trùng lặp, lưu CV theo UUID và mã hóa thông tin liên hệ.<br>4. Hệ thống tạo hồ sơ RECEIVED, cấp mã truy cập và đăng ký tác vụ nền.<br>5. Hệ thống hiển thị xác nhận tiếp nhận. |
| Luồng rẽ nhánh | A1. Tại bước 3, cùng email nộp file khác cho cùng tin: đánh dấu bản trước đã bị thay thế, giữ bản cũ và tiếp tục bước 4. |
| Luồng ngoại lệ | E1. Tại bước 2, file không hợp lệ, thiếu đồng ý hoặc liên hệ sai: báo lỗi và kết thúc, không tạo hồ sơ.<br>E2. Tại bước 2–3, tin hết hạn/đủ hạn mức hoặc file trùng bị từ chối: báo lỗi và kết thúc. |
| Hậu điều kiện | Thành công: hồ sơ RECEIVED, contact mã hóa và mã truy cập có hạn. Thất bại: không tiếp nhận hồ sơ không hợp lệ. |
| Quy tắc nghiệp vụ | FR-04, FR-05, FR-09, FR-12; 1 tệp PDF/DOCX thật, tối đa 10 MB; mã truy cập lưu dạng băm, hiệu lực 30 ngày. |

Sơ đồ liên quan: Hình 3.6.3, trang UC-03; Hình 3.6.4, trang INT-01.

## 3.6.4 Yêu cầu xử lý lại hồ sơ

| Mục | Nội dung |
|---|---|
| ID | UC-04 |
| Tên use case | Yêu cầu xử lý lại hồ sơ |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện yêu cầu xử lý lại hồ sơ. |
| Tiền điều kiện | Đã đăng nhập và sở hữu tin chứa hồ sơ; hồ sơ có bước lỗi có thể thử lại. |
| Sự kiện khởi động | Nhà tuyển dụng yêu cầu thử lại bước lỗi. |
| Luồng chính | 1. Nhà tuyển dụng chọn thử lại hồ sơ lỗi.<br>2. Hệ thống xác thực quyền sở hữu và kiểm tra bước lỗi cùng số lần thử lại.<br>3. Hệ thống tăng số lần thử lại, lưu trạng thái của đúng bước cần chạy và ghi nhật ký.<br>4. Hệ thống đăng ký tác vụ nền từ bước lỗi và hiển thị tiến trình. |
| Luồng rẽ nhánh | A1. Tại bước 2, đã thử lại 3 lần: chuyển REVIEW_REQUIRED; không khởi chạy lại và kết thúc.<br>A2. Tại bước 1, chọn chạy lại trích xuất: hệ thống kiểm tra consent, PDF đã che còn tồn tại và hồ sơ không đang chạy; xóa điểm cũ, chuyển EXTRACTING, ghi nhật ký rồi chạy lại bỏ qua cache; kết thúc tại trang tiến trình. |
| Luồng ngoại lệ | E1. Tại bước 2, không có quyền: trả 404 và kết thúc.<br>E2. Tại bước 2, trạng thái không cho thử lại hoặc thiếu điều kiện chạy lại: trả 409 và kết thúc. |
| Hậu điều kiện | Thành công: tác vụ chạy từ bước phù hợp. Hết lượt: hồ sơ REVIEW_REQUIRED. Không hợp lệ: không khởi chạy tác vụ. |
| Quy tắc nghiệp vụ | FR-15; tối đa 3 lượt thử lại cộng dồn cho hồ sơ, không phải 3 lượt riêng cho mỗi bước. |

Sơ đồ liên quan: Hình 3.6.4, trang UC-04.

## 3.6.5 Đánh giá hồ sơ ẩn danh

| Mục | Nội dung |
|---|---|
| ID | UC-05 |
| Tên use case | Đánh giá hồ sơ ẩn danh |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện đánh giá hồ sơ ẩn danh. |
| Tiền điều kiện | Đã đăng nhập và sở hữu tin tuyển dụng; hồ sơ có kết quả để đánh giá. |
| Sự kiện khởi động | Nhà tuyển dụng mở hồ sơ trong danh sách ứng viên. |
| Luồng chính | 1. Nhà tuyển dụng chọn hồ sơ theo mã ẩn danh.<br>2. Hệ thống kiểm tra quyền sở hữu và đọc hồ sơ, JD gắn với hồ sơ cùng đánh giá đã lưu.<br>3. Hệ thống hiển thị PDF đã che, điểm, bằng chứng khớp và tiêu chí còn thiếu.<br>4. Nhà tuyển dụng đối chiếu dữ liệu để đánh giá. |
| Luồng rẽ nhánh | A1. Tại bước 4, nhà tuyển dụng đánh dấu hoặc bỏ đánh dấu hồ sơ: hệ thống lưu trạng thái và ghi nhật ký; quay lại bước 3.<br>A2. Tại bước 3, contact đã được mở qua UC-06: hiển thị phần liên hệ theo cờ hiện tại; kết thúc tại trang hồ sơ. |
| Luồng ngoại lệ | E1. Tại bước 2, hồ sơ không tồn tại hoặc không thuộc quyền sở hữu: trả 404 và kết thúc. |
| Hậu điều kiện | Thành công: xem được kết quả phù hợp với quyền truy cập. Thất bại: không trả nội dung hồ sơ. |
| Quy tắc nghiệp vụ | FR-08; contact và tên file gốc bị ẩn khi cờ mở liên hệ chưa được bật; đánh dấu hồ sơ không tự quyết định tuyển dụng. |

Sơ đồ liên quan: Hình 3.6.5, trang UC-05.

## 3.6.6 Mở thông tin liên hệ

| Mục | Nội dung |
|---|---|
| ID | UC-06 |
| Tên use case | Mở thông tin liên hệ |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện mở thông tin liên hệ. |
| Tiền điều kiện | Đã đăng nhập; sở hữu tin chứa hồ sơ; ứng viên đã đồng ý liên hệ. |
| Sự kiện khởi động | Nhà tuyển dụng yêu cầu mở liên hệ. |
| Luồng chính | 1. Nhà tuyển dụng gửi yêu cầu mở liên hệ.<br>2. Hệ thống kiểm tra quyền sở hữu và quyền đồng ý liên hệ.<br>3. Hệ thống ghi nhật ký mở liên hệ, bật cờ hiển thị và chuyển về trang hồ sơ.<br>4. Hệ thống đọc dữ liệu liên hệ, giải mã và hiển thị họ tên, email, điện thoại; tên file lấy từ trường riêng. |
| Luồng rẽ nhánh | A1. Tại bước 1, nhà tuyển dụng hủy thao tác trước khi gửi: giữ nguyên trạng thái và kết thúc.<br>A2. Tại bước 1, lý do để trống: hệ thống dùng nội dung mặc định trong nhật ký và tiếp tục bước 2. |
| Luồng ngoại lệ | E1. Tại bước 2, hồ sơ không thuộc quyền sở hữu: trả 404 và kết thúc.<br>E2. Tại bước 2, chưa đồng ý liên hệ: trả 409, không bật cờ hiển thị và kết thúc. |
| Hậu điều kiện | Thành công: cờ mở liên hệ bật và có nhật ký. Thất bại: trạng thái mở không thay đổi. |
| Quy tắc nghiệp vụ | FR-10 nêu ý định mở sau sơ tuyển; hiện backend chưa kiểm tra shortlisted hoặc DONE. Nhật ký mở liên hệ có thể bị xóa khi xóa hồ sơ; không phải nhật ký bất biến. |

Sơ đồ liên quan: Hình 3.6.6.

## 3.6.7 Xem tin tuyển dụng

| Mục | Nội dung |
|---|---|
| ID | UC-07 |
| Tên use case | Xem tin tuyển dụng |
| Actor chính và actor phụ | Ứng viên; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép ứng viên thực hiện xem tin tuyển dụng. |
| Tiền điều kiện | Cổng ứng viên hoạt động. |
| Sự kiện khởi động | Ứng viên truy cập danh sách vị trí đang mở. |
| Luồng chính | 1. Ứng viên mở danh sách vị trí tuyển dụng.<br>2. Hệ thống lọc tin công khai đang nhận hồ sơ.<br>3. Ứng viên chọn một vị trí.<br>4. Hệ thống hiển thị yêu cầu JD và điều kiện ứng tuyển. |
| Luồng rẽ nhánh | A1. Tại bước 2, không có tin phù hợp: hiển thị danh sách rỗng và kết thúc. |
| Luồng ngoại lệ | E1. Tại bước 4, tin đã đóng/hết hạn/đủ hạn mức: hiển thị thông báo không nhận hồ sơ và kết thúc. |
| Hậu điều kiện | Ứng viên xem được thông tin công khai; không truy cập dữ liệu hồ sơ của người khác. |
| Quy tắc nghiệp vụ | FR-04; kiểm tra trạng thái, thời gian và hạn mức tại cả trang xem và lúc nộp. |

## 3.6.8 Tra cứu kết quả cá nhân

| Mục | Nội dung |
|---|---|
| ID | UC-08 |
| Tên use case | Tra cứu kết quả cá nhân |
| Actor chính và actor phụ | Ứng viên; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép ứng viên thực hiện tra cứu kết quả cá nhân. |
| Tiền điều kiện | Đã được cấp mã truy cập cho hồ sơ của mình. |
| Sự kiện khởi động | Trang theo dõi yêu cầu cập nhật tiến trình. |
| Luồng chính | 1. Trang ứng viên gửi mã truy cập để yêu cầu trạng thái.<br>2. Hệ thống xác thực mã và trả trạng thái của đúng hồ sơ.<br>3. Khi hồ sơ DONE, trang yêu cầu kết quả cá nhân.<br>4. Hệ thống trả điểm và bằng chứng được phép hiển thị. |
| Luồng rẽ nhánh | A1. Tại bước 2, hồ sơ đang xử lý: trang tiếp tục cập nhật đến trạng thái kết thúc; quay lại bước 1.<br>A2. Tại bước 2, hồ sơ lỗi hoặc REVIEW_REQUIRED: hiển thị trạng thái cần xử lý và kết thúc. |
| Luồng ngoại lệ | E1. Tại bước 2, mã không hợp lệ/hết hạn: trả 401 và kết thúc.<br>E2. Tại bước 3, kết quả chưa sẵn sàng: trả 409; giữ trang theo dõi, quay lại bước 1. |
| Hậu điều kiện | Thành công: chỉ xem được trạng thái và kết quả hồ sơ gắn mã. Thất bại: không trả dữ liệu riêng tư. |
| Quy tắc nghiệp vụ | FR-09; không trả xếp hạng nội bộ hoặc thông tin liên hệ. |

Sơ đồ liên quan: Hình 3.6.3, trang UC-08.

## 3.6.9 Đăng ký tài khoản

| Mục | Nội dung |
|---|---|
| ID | UC-09 |
| Tên use case | Đăng ký tài khoản |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện đăng ký tài khoản. |
| Tiền điều kiện | Chức năng đăng ký hoạt động. |
| Sự kiện khởi động | Nhà tuyển dụng gửi biểu mẫu đăng ký. |
| Luồng chính | 1. Nhà tuyển dụng nhập thông tin tài khoản và xác nhận mật khẩu.<br>2. Hệ thống kiểm tra dữ liệu, mã mời khi được cấu hình và thông tin trùng lặp.<br>3. Hệ thống băm mật khẩu, tạo tài khoản và ghi nhật ký.<br>4. Hệ thống chuyển đến trang đăng nhập. |
| Luồng rẽ nhánh | A1. Tại bước 2, không cấu hình mã mời: bỏ kiểm tra mã mời và tiếp tục bước 3. |
| Luồng ngoại lệ | E1. Tại bước 2, dữ liệu sai, mật khẩu không đạt, tên/email trùng hoặc mã mời sai: báo lỗi 400, không tạo tài khoản và kết thúc. |
| Hậu điều kiện | Thành công: tài khoản được tạo; chưa cấp phiên đăng nhập. Thất bại: không tạo tài khoản. |
| Quy tắc nghiệp vụ | FR-16; mật khẩu 8–128 ký tự, có chữ hoa, chữ thường và chữ số. |

Sơ đồ liên quan: Hình 3.6.1, trang UC-09.

## 3.6.10 Đổi mật khẩu

| Mục | Nội dung |
|---|---|
| ID | UC-10 |
| Tên use case | Đổi mật khẩu |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện đổi mật khẩu. |
| Tiền điều kiện | Đã đăng nhập bằng phiên hợp lệ. |
| Sự kiện khởi động | Nhà tuyển dụng gửi yêu cầu đổi mật khẩu. |
| Luồng chính | 1. Nhà tuyển dụng nhập mật khẩu hiện tại, mật khẩu mới và xác nhận.<br>2. Hệ thống đối chiếu mật khẩu hiện tại và kiểm tra mật khẩu mới.<br>3. Hệ thống cập nhật mật khẩu đã băm, thu hồi các phiên khác và ghi nhật ký.<br>4. Hệ thống thông báo thành công trên trang tài khoản. |
| Luồng rẽ nhánh | A1. Tại bước 1, nhà tuyển dụng không gửi yêu cầu: kết thúc, mật khẩu giữ nguyên. |
| Luồng ngoại lệ | E1. Tại bước 2, mật khẩu hiện tại sai, mật khẩu mới trùng cũ hoặc không đạt quy tắc: báo lỗi 400 và kết thúc. |
| Hậu điều kiện | Thành công: mật khẩu mới có hiệu lực; giữ phiên hiện tại. Thất bại: mật khẩu không thay đổi. |
| Quy tắc nghiệp vụ | FR-16; chỉ đổi mật khẩu khi biết mật khẩu hiện tại; các phiên khác bị thu hồi. |

Sơ đồ liên quan: Hình 3.6.1, trang UC-10.

## 3.6.11 Đặt lại mật khẩu

| Mục | Nội dung |
|---|---|
| ID | UC-11 |
| Tên use case | Đặt lại mật khẩu |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện đặt lại mật khẩu. |
| Tiền điều kiện | Có tài khoản với email; dịch vụ email được cấu hình để gửi liên kết. |
| Sự kiện khởi động | Nhà tuyển dụng gửi yêu cầu quên mật khẩu. |
| Luồng chính | 1. Nhà tuyển dụng nhập email đã đăng ký.<br>2. Hệ thống tạo mã dùng một lần, lưu bản băm và gửi liên kết qua email.<br>3. Nhà tuyển dụng mở liên kết và gửi mật khẩu mới kèm xác nhận.<br>4. Hệ thống xác thực mã, đổi mật khẩu, vô hiệu mã đã dùng, thu hồi toàn bộ phiên và yêu cầu đăng nhập lại. |
| Luồng rẽ nhánh | A1. Tại bước 2, email không tồn tại: trả thông báo chung, không tạo mã hoặc gửi email; kết thúc. |
| Luồng ngoại lệ | E1. Tại bước 2, dịch vụ email thiếu cấu hình hoặc gửi lỗi: báo 503 và kết thúc.<br>E2. Tại bước 4, mã sai/hết hạn/đã dùng hoặc mật khẩu không hợp lệ: báo 400; không đổi mật khẩu và kết thúc. |
| Hậu điều kiện | Thành công: mật khẩu mới có hiệu lực, toàn bộ phiên cũ bị thu hồi. Thất bại: không đổi mật khẩu. |
| Quy tắc nghiệp vụ | FR-16; mã có hạn 15 phút, lưu SHA-256 và chỉ dùng một lần. |

Sơ đồ liên quan: Hình 3.6.1, trang UC-11.

## 3.6.12 Điều chỉnh kết quả đánh giá

| Mục | Nội dung |
|---|---|
| ID | UC-12 |
| Tên use case | Điều chỉnh kết quả đánh giá |
| Actor chính và actor phụ | Nhà tuyển dụng; không có actor phụ ngoài hệ thống. |
| Mô tả ngắn | Cho phép nhà tuyển dụng thực hiện điều chỉnh kết quả đánh giá. |
| Tiền điều kiện | Đã đăng nhập và sở hữu tin chứa hồ sơ; có điểm thành phần đã lưu. |
| Sự kiện khởi động | Nhà tuyển dụng lưu trọng số hoặc độ tin cậy đã điều chỉnh. |
| Luồng chính | 1. Nhà tuyển dụng nhập trọng số cho các nhóm đang áp dụng.<br>2. Hệ thống kiểm tra trọng số và quyền sở hữu.<br>3. Hệ thống tính lại điểm từ điểm thành phần đã lưu, lưu trọng số riêng và ghi nhật ký.<br>4. Hệ thống hiển thị kết quả cập nhật. |
| Luồng rẽ nhánh | A1. Tại bước 1, chọn khôi phục trọng số JD: xóa trọng số riêng, tính lại theo trọng số JD đã lưu và tiếp tục bước 4.<br>A2. Tại bước 1, chỉnh độ tin cậy: lưu riêng đánh giá nhà tuyển dụng; điều chỉnh điểm nhóm tương ứng trong kết quả đã lưu và tiếp tục bước 4. |
| Luồng ngoại lệ | E1. Tại bước 2, trọng số không hợp lệ hoặc độ tin cậy ngoài 0–1: báo 400 và kết thúc.<br>E2. Tại bước 2, không có điểm để chỉnh trọng số: trả 409; không có quyền: trả 404; kết thúc. |
| Hậu điều kiện | Thành công: lưu thay đổi và điểm dẫn xuất; không thay nội dung trích xuất gốc. Thất bại: không lưu cấu hình không hợp lệ. |
| Quy tắc nghiệp vụ | FR-11; trọng số nhóm áp dụng phải có tổng 100%. Không gọi lại toàn bộ thuật toán so khớp. |

Sơ đồ liên quan: Hình 3.6.5, trang UC-12.

## Tương tác nội bộ INT-01 thuộc UC-03

Hình 3.6.4 có trang INT-01 mô tả luồng xử lý nền sau tiếp nhận CV. Ứng dụng đăng ký tác vụ nền; không có hàng đợi chuyên dụng được mô tả như một thành phần đã triển khai.

1. Worker đọc hồ sơ và kiểm tra artifact cache hợp lệ.
2. Worker đặt ANONYMIZING; tái sử dụng PDF đã che hoặc chạy khử nhận dạng. Sau khi hàm trả thành công, lưu artifact và ANONYMIZED.
3. Worker đặt EXTRACTING; kiểm tra đồng ý xử lý, dùng cache JSON hợp lệ hoặc trích xuất lại từ PDF đã che. Lưu JSON hợp lệ và EXTRACTED.
4. Worker đặt SCORING; đọc JD gắn với hồ sơ, tính và lưu điểm; chuyển DONE.

Lỗi dừng tại ANONYMIZATION_FAILED, EXTRACT_FAILED hoặc SCORING_FAILED. Kết quả hậu kiểm cần xem xét của module khử nhận dạng chưa được worker tự chuyển thành REVIEW_REQUIRED. REVIEW_REQUIRED của hồ sơ hiện được đặt khi yêu cầu thử lại sau khi đã hết ba lượt. Worker không ghi sự kiện audit hoàn tất DONE trong luồng hiện tại.

Mô hình ngữ nghĩa là tùy chọn: khi bị tắt hoặc không sẵn sàng, đối sánh dùng các tầng xác định còn lại. Cache không làm bỏ qua các cập nhật trạng thái trong database.

## Nguồn đối chiếu

- SRS: FR-01 đến FR-16.
- Bộ xử lý giao diện, xác thực, nhận CV và review: src/ui/app.py.
- Điều phối nền: src/ui/pipeline_worker.py.
- Chính sách mật khẩu và email: src/ui/auth.py.
- Khử nhận dạng và hậu kiểm: src/anonymize/src/pipeline.py.
- Tổng hợp điểm: src/scoring/rubric.py.

Các hình chỉnh sửa được đặt trong report/diagrams. Mỗi file tuần tự có thể gồm nhiều trang; chọn trang mang đúng mã UC khi xuất hình.
