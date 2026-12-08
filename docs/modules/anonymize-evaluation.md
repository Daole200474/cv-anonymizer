# Tiêu chí đánh giá khử nhận dạng CV

## 1. Phạm vi và dữ liệu

Tài liệu chốt cách đánh giá module Anonymize theo [policy che và giữ thông tin](01-anonymize.md). Đây là thiết kế đánh giá; chưa phải kết quả thực nghiệm và chưa xác nhận số lượng file thực tế.

- Tổng dự kiến: **346 CV**, mỗi CV là một file riêng, có mã cố định như `CV0001`.
- **Round 1 — Development: 260 CV, khoảng 75%.** Kiểm tra lỗi, sửa code/rule, chạy lại nhiều lần. 
- **Round 2 — Final test: 86 CV, khoảng 25%.** Giữ riêng để đánh giá phiên bản cuối, không dùng để điều chỉnh hệ thống.
- Chia tương đối cân bằng theo ngành, ngôn ngữ, định dạng và bố cục. CV trùng hoặc nhiều phiên bản cùng hồ sơ phải nằm trong cùng một tập.
- Kết quả chính của báo cáo lấy từ final test. Nếu sửa hệ thống dựa trên lỗi final test, tập đó không còn là tập đánh giá độc lập cho phiên bản đã sửa.

Không cần thêm cột tập dữ liệu hoặc phiên bản hệ thống vào từng dòng. Tách bảng development/test và ghi phiên bản code/rule, ngày chạy ở phần mô tả chung của mỗi lần đánh giá.

## 2. Bảng kiểm tra chính thức

Mỗi CV một dòng, gồm **31 cột**: một mã CV, 27 cột số nguyên không âm và ba cột ghi chú. Các cột thông tin chỉ lưu số lần xuất hiện cần che, không lưu giá trị cá nhân.

| STT | Tên cột                                        | Nội dung                                                                    |
| --- | ------------------------------------------------ | ---------------------------------------------------------------------------- |
| 1   | Mã CV                                           | Mã cố định, không dùng tên ứng viên.                                |
| 2   | Họ tên ứng viên                              | Số vị trí cần che.                                                       |
| 3   | Điện thoại Việt Nam                          | Số vị trí cần che.                                                       |
| 4   | Điện thoại quốc tế                          | Số vị trí cần che.                                                       |
| 5   | Email ứng viên                                 | Số vị trí cần che.                                                       |
| 6   | Địa chỉ cụ thể                              | Số nhà, đường, thôn/xóm.                                              |
| 7   | Địa danh                                       | Quê quán, nơi sinh, thành phố học/làm việc.                          |
| 8   | Ảnh chân dung                                  | Số ảnh cần che.                                                           |
| 9   | Profile cá nhân                                | Facebook, LinkedIn, GitHub, portfolio, tài khoản mạng xã hội cá nhân. |
| 10  | Ngày sinh                                       | Số vị trí cần che.                                                       |
| 11  | Tuổi                                            | Số vị trí cần che.                                                       |
| 12  | Giới tính                                      | Số vị trí cần che.                                                       |
| 13  | Tình trạng hôn nhân                          | Số vị trí cần che.                                                       |
| 14  | CCCD/CMND                                        | Số vị trí cần che.                                                       |
| 15  | Hộ chiếu                                       | Số vị trí cần che.                                                       |
| 16  | Tên trường                                    | Tên đại học, cao đẳng, học viện.                                     |
| 17  | Tên công ty                                    | Công ty/doanh nghiệp từng làm việc.                                     |
| 18  | Website công ty                                 | Số vị trí cần che.                                                       |
| 19  | Link hệ thống nội bộ                         | Số vị trí cần che.                                                       |
| 20  | Tên khách hàng/đối tác cần bảo mật      | Theo policy, gồm khách hàng có NDA.                                      |
| 21  | Tên riêng dự án/sản phẩm nội bộ          | Phần tên cần che; giữ mô tả chuyên môn.                              |
| 22  | Giải thưởng / Danh hiệu                 | Toàn bộ tên giải, đề tài, đơn vị tổ chức, cuộc thi, năm, đợt và URL cần che, thay bằng nhãn an toàn `Có giải thưởng` (gộp trùng). |
| 23  | Công bố khoa học / Bài báo / Bằng sáng chế | Toàn bộ tên bài, tác giả, nơi công bố, DOI, URL và sự kiện/thời gian cần che, thay bằng nhãn an toàn theo trạng thái (gộp trùng); không che nhầm thao tác publish phần mềm. |
| 24  | Thông tin người tham chiếu                   | Tên, chức vụ, điện thoại, email của người tham chiếu.              |
| 25  | Tổng vị trí cần che                          | Tổng các cột 2–24.                                                       |
| 26  | Che đúng — TP                                 | Số vị trí cần che đã được che đầy đủ.                           |
| 27  | Bỏ sót — FN                                   | Số vị trí chưa che hoặc che chưa hết.                                 |
| 28  | Che nhầm — FP                                  | Số vị trí cần giữ nhưng bị che.                                       |
| 29  | Ghi chú lỗi khử nhận dạng                   | Loại thông tin còn sót và trang/vị trí.                               |
| 30  | Ghi chú che nhầm                               | Nội dung cần giữ bị che và trang/vị trí.                              |
| 31  | Ghi chú lỗi xử lý                            | Không tạo file, không mở được, mất trang hoặc lỗi xuất file.      |

Không thêm các cột: CV che đạt, Trạng thái kiểm tra, Output hợp lệ, Phiên bản hệ thống, Tập dữ liệu.

## 3. Quy tắc đếm và đối chiếu

- Mỗi lần xuất hiện là một vị trí; cùng email xuất hiện hai lần thì đếm hai vị trí.
- Một vị trí chỉ thuộc một nhóm. Ví dụ email người tham chiếu thuộc cột 24, không cộng lại vào email ứng viên. Điện thoại thuộc nhóm Việt Nam hoặc quốc tế, không cả hai.
- Với text, đơn vị là từng thông tin có nghĩa, như một tên, email, địa chỉ hoặc tên công ty; không đếm từng ký tự hay từng hình chữ nhật che. Với ảnh, mỗi ảnh chân dung là một vị trí.
- Che một phần nhưng còn lộ thông tin: tính một FN, không cộng thêm TP cho cùng vị trí.
- FP đếm từng mục nội dung cần giữ bị ảnh hưởng, không đếm theo số vùng che do công cụ vẽ ra. Ví dụ một tên kỹ năng bị che là một FP. Nếu một vùng che đồng thời che đúng tên công ty và che nhầm kỹ năng bên cạnh, ghi cả TP và FP tương ứng.
- Luôn có `Tổng vị trí cần che = TP + FN`; FP tính riêng.
- `0` nghĩa là đã kiểm tra và không có; ô trống nghĩa là chưa xác định. Chỉ tổng hợp các dòng đã đối chiếu xong. Các dòng AI mới điền nháp phải được giữ trong bản nháp riêng cho tới khi người kiểm tra xác nhận.
- File xử lý lỗi: ghi ở cột 31, để trống TP/FN/FP nếu chưa thể xác định. Không gán cả ba bằng 0 để coi như che đúng.
- Kiểm tra bản nguồn và output, gồm phần nhìn thấy và text còn copy/tìm kiếm được. Bảng đếm này không tự chứng minh mọi dữ liệu ẩn hoặc metadata PDF đã được loại bỏ; lỗi phát hiện thêm cần ghi chú và xử lý riêng.
- Cần giữ skills, tools, chức danh, thời gian làm việc, mô tả chuyên môn, bậc học, chuyên ngành, GPA và chứng chỉ chuẩn hóa theo policy.

## 4. Bốn chỉ số tổng hợp

Trước khi tổng hợp, xác định các số đếm cho **từng CV**:

| Số đếm | Cách đếm |
|---|---|
| Tổng vị trí cần che | Cộng số ở các cột họ tên, điện thoại, email và tất cả loại thông tin cần che còn lại (cột 2–24). |
| Che đúng — TP | Đếm những vị trí cần che mà hệ thống đã che hết thông tin. |
| Bỏ sót — FN | Đếm những vị trí cần che nhưng hệ thống chưa che, hoặc che chưa hết. |
| Che nhầm — FP | Đếm những thông tin cần giữ nhưng bị hệ thống che mất, ví dụ kỹ năng Python hoặc thời gian làm việc. |

Ví dụ giả lập: một CV có tên xuất hiện 2 lần, email 1 lần và điện thoại 1 lần; không có thông tin nào khác cần che. **Tổng cần che là 4 vị trí.** Hệ thống che đủ cả 2 chỗ có tên và 1 email, nhưng bỏ sót điện thoại và che nhầm kỹ năng Python. Ghi **TP = 3, FN = 1, FP = 1**.

Đối chiếu bản gốc và bản đã che để đếm; không chỉ lấy số vùng che do hệ thống báo.

Đặt `T = tổng TP`, `N = tổng FN`, `P = tổng FP` trên các CV đã đối chiếu đầy đủ trong cùng một lần đánh giá.

| Chỉ số             | Công thức                                                                                                    | Ý nghĩa                                               |
| -------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Recall               | `T / (T + N)`                                                                                                | Khả năng che đủ thông tin cần che.                |
| Precision            | `T / (T + P)`                                                                                                | Khả năng tránh che nhầm nội dung cần giữ.        |
| F1                   | `2T / (2T + P + N)`                                                                                          | Kết hợp Precision và Recall.                         |
| Tỷ lệ CV che đạt | `Số CV không có lỗi xử lý, đã đối chiếu xong, FN = 0 và FP = 0 / Tổng CV của tập đánh giá` | Tỷ lệ CV dùng tiếp được mà chưa cần sửa tay. |

Không cần cột CV che đạt: tính trực tiếp từ FP, FN và ghi chú lỗi xử lý. Chỉ công bố tỷ lệ cuối khi mọi CV đã được kiểm tra hoặc xác nhận lỗi xử lý. File lỗi vẫn thuộc mẫu số và không đạt.

Nếu mẫu số của Precision, Recall hoặc F1 bằng 0, ghi `N/A`, không tự gán 100%. Báo riêng số CV lỗi xử lý và số CV có đủ số liệu TP/FN/FP để minh bạch phạm vi của ba chỉ số này; đây là số đếm kèm theo, không thêm chỉ số đánh giá chính.

Ví dụ tổng hợp hoàn toàn synthetic: `T = 90`, `N = 10`, `P = 5` thì Recall = 90%, Precision ≈ 94,74%, F1 ≈ 92,31%.

## 5. Quy trình có AI hỗ trợ

1. AI/công cụ local đề xuất số vị trí cần che và lỗi nghi ngờ cho từng CV. Không dùng chính output detector của hệ thống làm đáp án chuẩn mà không kiểm tra độc lập.
2. Người kiểm tra đối chiếu toàn bộ bản nguồn với bản đã che, sửa số đếm và chốt TP/FN/FP. AI hỗ trợ tạo nháp; người kiểm tra xác nhận cuối cùng.
3. Bảng tính tự cộng số liệu và tính bốn chỉ số. Round 1 dùng để cải thiện; round 2 dùng đo phiên bản cuối.
4. Đo trên output tự động trước khi sửa tay từng file. Sửa code/rule rồi chạy lại là một lần đánh giá mới; sửa tay PDF chỉ cải thiện file đó.
5. Sau khi ghi nhận kết quả ban đầu, sửa và kiểm tra lại các file cần thiết trước khi chuyển sang trích xuất hoặc phân nhóm chuyên môn.

Ghi chú chỉ dùng mô tả như “Trang 2 còn email” hoặc “Che nhầm kỹ năng Python”; không chép PII thật. Không gửi CV nguồn, mapping hay thông tin định danh lên AI bên ngoài máy. Việc đọc CV nguồn để thực hiện đánh giá cần tuân thủ quyền truy cập dữ liệu của repository; tài liệu này không tự cấp quyền đọc dữ liệu riêng tư.

## 6. Vị trí lưu và GitHub

- Tài liệu tiêu chí này thuộc `docs/modules/`, được đưa lên GitHub cùng source code.
- Bảng kiểm tra thực tế, nhãn, danh sách chia tập và kết quả đánh giá lưu local tại `data/private/results/evaluation/`; không commit.
- CV nguồn, CV đã che và mapping giữ tại các vị trí runtime theo policy repository, không chuyển vào thư mục tài liệu.
- Chỉ dùng ví dụ synthetic trong tài liệu public. Không đưa tên file chứa danh tính, PII, mapping hoặc thông tin có thể liên kết ứng viên lên GitHub.
