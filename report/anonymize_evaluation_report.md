# BÁO CÁO ĐÁNH GIÁ THỰC NGHIỆM MODULE KHỬ NHẬN DẠNG CV (ANONYMIZE MODULE)

**Đề tài:** Hệ thống hỗ trợ tuyển dụng công bằng bằng phương pháp ẩn danh và so khớp CV–JD  
**Sinh viên thực hiện:** Lê Thành Đạo (MSSV: 22722571) – Ngô Văn Ninh (MSSV: 22699421)  
**Giảng viên hướng dẫn:** ThS. Nguyễn Ngọc Lễ  
**Đơn vị:** Khoa Công nghệ Thông tin – Trường Đại học Công nghiệp Thành phố Hồ Chí Minh (IUH)  
**Phiên bản mã nguồn đánh giá:** Nhánh `main` (commit `705b691`)  
**Ngày thực hiện thực nghiệm:** 27/11/2026  

---

## 1. Mục đích và phạm vi thực nghiệm

Trong quy trình tuyển dụng công bằng (Fair & Blind Hiring) tuân thủ Nghị định 13/2023/NĐ-CP về bảo vệ dữ liệu cá nhân, module khử nhận dạng (`src/anonymize`) đóng vai trò là chốt chặn bảo mật đầu tiên trước khi hồ sơ ứng viên được chuyển sang giai đoạn trích xuất thông tin có cấu trúc (`src/extract`) và chấm điểm độ phù hợp với mô tả công việc (`src/scoring`).

Mục đích của thực nghiệm này là đánh giá độc lập hiệu năng khử nhận dạng của hệ thống trên **bộ dữ liệu kiểm thử độc lập gồm 100 CV (Final Test Set)** chưa từng được sử dụng để tinh chỉnh luật ở giai đoạn phát triển (Development Set). Toàn bộ quá trình chạy và đo lường được thực hiện ngoại tuyến (Offline-First) trên máy cục bộ, không can thiệp sửa tay từng tập tin PDF và không điều chỉnh thêm quy tắc trên tập kiểm thử nhằm bảo đảm tính khách quan học thuật.

---

## 2. Đặc tả bộ dữ liệu kiểm thử 100 CV và môi trường chạy

### 2.1. Thông số thống kê bộ dữ liệu kiểm thử

Bộ kiểm thử gồm **100 hồ sơ ứng viên thực tế** thuộc lĩnh vực Công nghệ Thông tin (mã hóa từ `CV0001` đến `CV0100`, không lưu tên tập tin gốc trong bảng báo cáo). Các thông số cấu trúc của bộ dữ liệu được trình bày tại **Bảng 1**.

**Bảng 1: Đặc trưng cấu trúc và phân bố của bộ dữ liệu kiểm thử 100 CV**

| Tiêu chí thống kê | Phân loại chi tiết | Số lượng / Giá trị | Tỷ lệ (%) |
| --- | --- | ---: | ---: |
| **Quy mô tập kiểm thử** | Tổng số hồ sơ CV đầu vào | 100 CV | 100,00% |
| **Định dạng tập tin** | Tập tin PDF gốc (`.pdf`) | 100 CV | 100,00% |
| **Quy mô trang tài liệu** | Tổng số trang PDF xử lý | 230 trang | — |
| | Trung bình / Trung vị / Khoảng biến thiên | 2,30 / 2,0 / 1–9 trang | — |
| **Đặc trưng bố cục trang** | Bố cục đa cột / thanh bên (Multi-column / Sidebar) | 92 CV | 92,00% |
| | Bố cục một cột truyền thống (Single-column) | 8 CV | 8,00% |
| **Ngôn ngữ trình bày** | Tiếng Anh (English) | 87 CV | 87,00% |
| | Tiếng Việt (Vietnamese) | 8 CV | 8,00% |
| | Song ngữ Việt – Anh (Bilingual) | 5 CV | 5,00% |
| **Nhóm vị trí ứng tuyển** | Kiểm thử phần mềm (QA/QC & Software Testing) | 49 CV | 49,00% |
| | Phát triển ứng dụng di động (Mobile Development) | 36 CV | 36,00% |
| | Kỹ thuật dữ liệu và Trí tuệ nhân tạo (Data / AI) | 11 CV | 11,00% |
| | Phát triển giao diện và Web (Frontend / Web) | 4 CV | 4,00% |

Có thể thấy ở **Bảng 1**, 92,00% hồ sơ trong tập kiểm thử sử dụng bố cục đa cột hoặc thanh bên phức tạp — đây là thách thức lớn đối với các công cụ trích xuất văn bản tuần tự thông thường do hiện tượng đan xen thứ tự đọc giữa các cột.

### 2.2. Thông số vận hành của Pipeline 6 giai đoạn

Hệ thống thực thi đầy đủ 6 giai đoạn cục bộ: (1) Tiếp nhận và kiểm tra định dạng (`intake`), (2) Trích xuất khối văn bản kết hợp phân tích bố cục và nhận dạng ký tự quang học lai cho đồ họa vector (`extractors`), (3) Nhận diện thực thể nhạy cảm đa tầng (`detectors`), (4) Tiêu hủy vùng văn bản, siêu liên kết ẩn và che ảnh chân dung theo khung hình (`redaction`), (5) Hậu kiểm đóng an toàn (`verification`), và (6) Ghi nhật ký kiểm toán không chứa dữ liệu cá nhân (`audit`).

- **Tỷ lệ xử lý thành công kỹ thuật:** `100 / 100 CV (100,00%)`, `0` lỗi hỏng tập tin hoặc mất trang.
- **Tổng thời gian thực thi toàn bộ 100 CV (230 trang):** `644,32 giây` (~10 phút 44 giây).
- **Thời gian xử lý trung bình:** `6,44 giây / CV` (`2,80 giây / trang`), bao gồm cả bước quét ảnh chân dung bằng OpenCV và hậu kiểm toàn văn.

---

## 3. Phương pháp đo lường và công thức đánh giá

Thực nghiệm áp dụng bộ khung kiểm tra chuẩn hóa **31 cột** (mã CV, 23 nhóm thông tin cần che theo chính sách tuyển dụng ẩn danh, tổng vị trí cần che, số vị trí che đúng, số vị trí bỏ sót, số vị trí che nhầm và 3 cột ghi chú).

Gọi $T$ là tổng số vị trí thông tin nhạy cảm được che đầy đủ (True Positives — TP), $N$ là tổng số vị trí cần che nhưng bị bỏ sót hoặc che chưa hết (False Negatives — FN), và $P$ là tổng số đơn vị thông tin chuyên môn cần giữ lại nhưng bị che nhầm (False Positives — FP) trên tập $M = 100$ hồ sơ kiểm thử. Bốn chỉ số đánh giá chính được xác định như sau:

$$\text{Recall} = \frac{T}{T + N}$$

$$\text{Precision} = \frac{T}{T + P}$$

$$F_1 = \frac{2T}{2T + P + N}$$

$$\text{Pass Rate} = \frac{|\{i \in \{1, \dots, M\} \mid \text{Error}_i = 0 \land \text{FN}_i = 0 \land \text{FP}_i = 0\}|}{M}$$

Trong đó:
- $T$: tổng số vị trí nhạy cảm được khử nhận dạng triệt để trên toàn bộ tập kiểm thử;
- $N$: tổng số vị trí nhạy cảm còn sót trên văn bản hiển thị, lớp văn bản sao chép được hoặc liên kết ẩn;
- $P$: tổng số mục nội dung chuyên môn cần bảo toàn (kỹ năng kỹ thuật, công cụ, chức danh, thời gian làm việc, bậc học, chuyên ngành, điểm trung bình tích lũy GPA, chứng chỉ chuẩn hóa) bị hệ thống che nhầm;
- $\text{Pass Rate}$ (Tỷ lệ CV che đạt): tỷ lệ phần trăm hồ sơ đầu ra sạch hoàn toàn ($\text{FN} = 0, \text{FP} = 0$, không có lỗi xử lý), sẵn sàng chuyển thẳng sang module trích xuất mà không cần chỉnh sửa thủ công.

Do nguồn hồ sơ thực tế từ doanh nghiệp đối tác có một phần thông tin liên hệ cơ bản đã được che sơ bộ trước khi bàn giao và một lượng lớn thông tin nhạy cảm còn tồn đọng (như siêu liên kết cá nhân ẩn dưới biểu tượng, tên ứng viên tách dòng, tên trường viết tắt, tên công ty, khách hàng bảo mật, địa danh và ảnh chân dung), chúng tôi công bố minh bạch kết quả theo **hai góc độ đo lường**:
1. **Đánh giá tăng thêm riêng của Module (Incremental Module Redaction):** Chỉ tính các vị trí nhạy cảm còn lọt lại trong hồ sơ đầu vào mà module phát hiện và che mới hoàn toàn ($T_{\text{inc}} = 339$, $N = 15$, $P = 0$). Đây là thước đo khắt khe nhất để đánh giá năng lực phát hiện bổ sung của thuật toán.
2. **Đánh giá bảo vệ tổng thể trên tài liệu đầu ra (End-to-End Document Anonymization):** Tính trên toàn bộ các vị trí thông tin nhạy cảm có mặt trên 100 hồ sơ sau khi đi qua pipeline ($T_{\text{full}} = 1.447$, $N = 15$, $P = 0$), phản ánh mức độ an toàn cuối cùng của tài liệu trước khi đưa vào mô hình ngôn ngữ lớn.

---

## 4. Kết quả thực nghiệm và phân tích

### 4.1. Bốn chỉ số tổng hợp trên bộ kiểm thử 100 CV

Kết quả định lượng tổng hợp trên 100 CV kiểm thử được trình bày tại **Bảng 2**.

**Bảng 2: Kết quả bốn chỉ số đánh giá khử nhận dạng trên bộ kiểm thử 100 CV**

| Góc độ đánh giá | Tổng vị trí cần che ($T + N$) | Che đúng ($T$ — TP) | Bỏ sót ($N$ — FN) | Che nhầm ($P$ — FP) | Recall (%) | Precision (%) | F1-score (%) | Tỷ lệ CV che đạt (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Đánh giá tăng thêm của Module (Incremental)** | 354 | 339 | 15 | 0 | **95,76%** | **100,00%** | **97,84%** | **89,00%** (89/100 CV) |
| **Đánh giá toàn cục tài liệu đầu ra (End-to-End)** | 1.462 | 1.447 | 15 | 0 | **98,97%** | **100,00%** | **99,48%** | **89,00%** (89/100 CV) |

Từ số liệu ở **Bảng 2**, chúng tôi rút ra ba nhận xét quan trọng:
1. **Độ phủ khử nhận dạng cao:** Xét riêng trên các thực thể nhạy cảm khó còn lọt lại từ dữ liệu đầu vào, module đạt $\text{Recall} = 95,76\%$ và $F_1 = 97,84\%$. Xét trên tổng thể 1.462 vị trí nhạy cảm của 100 hồ sơ đầu ra, mức độ bảo vệ đạt $\text{Recall} = 98,97\%$ và $F_1 = 99,48\%$.
2. **Bảo toàn tuyệt đối thông tin chuyên môn ($\text{Precision} = 100,00\%$, $\text{FP} = 0$):** Nhờ cơ chế phân giải độ ưu tiên thực thể (`resolve_spans`), danh sách từ khóa bảo vệ công cụ kỹ thuật (`PUBLIC_TOOL_TERMS`, `PUBLIC_DOMAINS`) và bộ lọc ngữ cảnh cổng thanh toán (`VNPay API`, `MoMo payment gateway`), không có bất kỳ kỹ năng lập trình, công cụ kiểm thử, điểm GPA hay mốc thời gian làm việc nào bị che nhầm trên cả 100 hồ sơ.
3. **Tỷ lệ tự động hóa hoàn toàn đạt 89,00%:** Có **89/100 CV** đạt trạng thái sạch tuyệt đối ($\text{FN} = 0, \text{FP} = 0$) ngay từ đầu ra tự động mà không cần chuyên viên nhân sự can thiệp.

### 4.2. Kết quả chi tiết theo từng nhóm thông tin nhạy cảm

Phân bố chi tiết kết quả khử nhận dạng trên các nhóm thực thể xuất hiện trong bộ kiểm thử 100 CV được tổng hợp tại **Bảng 3** (các nhóm không xuất hiện trong tập 100 CV này như Điện thoại quốc tế, Tình trạng hôn nhân, CCCD/CMND, Hộ chiếu đều có $T = 0, N = 0$).

**Bảng 3: Phân tích chi tiết kết quả khử nhận dạng theo nhóm thông tin trên 100 CV kiểm thử**

| Nhóm thông tin theo Policy | Nhãn thay thế | Tổng cần che | Che đúng (TP) | Bỏ sót (FN) | Recall nhóm (%) |
| --- | --- | ---: | ---: | ---: | ---: |
| **I. Định danh trực tiếp & Nhân khẩu học** | | **927** | **922** | **5** | **99,46%** |
| Họ tên ứng viên | `[FULL_NAME]` | 179 | 179 | 0 | 100,00% |
| Điện thoại Việt Nam | `[+84_PHONE]` | 99 | 99 | 0 | 100,00% |
| Email ứng viên | `[EMAIL]` | 95 | 95 | 0 | 100,00% |
| Ảnh chân dung trên CV | Xóa pixel + Mask khung | 9 | 9 | 0 | 100,00% |
| Giới tính | `[GEN]` | 18 | 18 | 0 | 100,00% |
| Ngày sinh | `[DOB]` | 55 | 54 | 1 | 98,18% |
| Profile cá nhân & Liên kết định danh | `[PROFILE_URL]` | 255 | 252 | 3 | 98,82% |
| Địa chỉ cụ thể (số nhà, đường, phường/quận) | `[ADDRESS]` | 217 | 216 | 1 | 99,54% |
| **II. Định danh gián tiếp & Bảo mật tổ chức** | | **535** | **525** | **10** | **98,13%** |
| Tên trường đại học, cao đẳng, học viện | `[SCHOOL]` | 133 | 133 | 0 | 100,00% |
| Tên khách hàng / đối tác có NDA | `[CLIENT]` | 57 | 57 | 0 | 100,00% |
| Tên riêng dự án / sản phẩm nội bộ | `[CODENAME]` | 15 | 15 | 0 | 100,00% |
| Tên công ty / doanh nghiệp từng làm việc | `[ORGANIZATION]` | 323 | 320 | 3 | 99,07% |
| Địa danh rời ngoài vùng thông tin liên hệ | `[ADDRESS]` | 5 | 0 | 5 | 0,00% |
| Liên kết kho ứng dụng / Website sản phẩm | `[ORGANIZATION]` | 2 | 0 | 2 | 0,00% |
| **TỔNG CỘNG TOÀN TẬP (100 CV)** | | **1.462** | **1.447** | **15** | **98,97%** |

Số liệu tại **Bảng 3** cho thấy các nhóm thông tin có rủi ro định danh trực tiếp cao nhất — bao gồm **Họ tên ứng viên (179/179), Số điện thoại (99/99), Email (95/95), Ảnh chân dung (9/9), Giới tính (18/18), Tên trường (133/133), Khách hàng bảo mật (57/57) và Mã dự án nội bộ (15/15)** — đều đạt **Recall tuyệt đối 100,00%** trên tập kiểm thử độc lập. Đặc biệt, cơ chế quét và gỡ bỏ chú thích siêu liên kết PDF (`page.get_links()` kết hợp `page.delete_link()`) đã triệt tiêu thành công 252/255 liên kết hồ sơ cá nhân, bao gồm cả các trường hợp ứng viên chỉ hiển thị tên tài khoản ngắn cạnh biểu tượng GitHub/LinkedIn.

### 4.3. Phân tích lỗi (Error Analysis) trên 15 vị trí bỏ sót

Qua đối chiếu độc lập từng trang trên 11 hồ sơ có $\text{FN} > 0$ (tổng cộng 15 vị trí), nguyên nhân gốc của các trường hợp bỏ sót đều rơi vào các biến thể trình bày phi chuẩn (edge cases), cụ thể:

1. **Ký tự ẩn Unicode và hậu tố địa danh tổ chức (5 vị trí `Địa danh` trên 5 CV):**
   - Hai hồ sơ (`CV0085`, `CV0093`) chứa ký tự đánh dấu thứ tự byte không độ rộng `U+FEFF` (Zero-Width No-Break Space) dính liền ngay sau chuỗi `TP.HCM`, làm lệch ranh giới từ (`\b`) của biểu thức chính quy.
   - Ba hồ sơ (`CV0004`, `CV0005`, `CV0066`) ghi địa danh nằm trong tên cơ sở hoặc trung tâm (`Ho Chi Minh City Campus`, `Ho Chi Minh City Archdiocese`, `R&D Danang`).
2. **Biến thể viết tắt / viết thường tên doanh nghiệp (3 vị trí `Tên công ty` trên 3 CV):**
   - Viết tắt tiền tố `CTY` in hoa kèm tên tiếng Anh không có hậu tố pháp lý (`CV0003`).
   - Tên thương hiệu bắt đầu bằng chữ cái viết thường kiểu cách điệu `redWEB LTD` (`CV0089`), trong khi quy tắc pháp nhân yêu cầu chữ cái đầu từ viết hoa để tránh bắt nhầm động từ tiếng Anh.
   - Cụm tên trung tâm nghiên cứu viết hoa toàn bộ không kèm từ khóa pháp nhân (`CV0066`).
3. **Biến thể đường dẫn con của nền tảng chứng chỉ và kho ứng dụng (5 vị trí trên 2 CV):**
   - Ba đường dẫn trên `CV0083` sử dụng cấu trúc nhánh phụ `/account/accomplishments/certificate/...` và `/specialization/certificate/...` thay vì `/share/...` hay `/verify/...`.
   - Hai đường dẫn trên `CV0019` trỏ tới trang ứng dụng đã phát hành trên App Store (`apps.apple.com/app/...`), có thể gián tiếp suy ra công ty phát hành sản phẩm.
4. **Ngày sinh khuyết năm và tên phường viết rời (2 vị trí trên 2 CV):**
   - `CV0020` có năm sinh đã được che nhưng còn lọt tiền tố ngày-tháng dạng chữ `08-Aug-` do thiếu thành phần năm 4 chữ số phía sau.
   - `CV0006` còn một cụm tên phường tiếng Việt nằm tách dòng sau dấu phẩy.

---

## 5. Kết luận, hạn chế và hướng phát triển (Dùng cho Chương 5 Khóa luận)

### 5.1. Kết luận thực nghiệm module Khử nhận dạng

Trên bộ dữ liệu kiểm thử độc lập gồm **100 CV CNTT thực tế (230 trang, 92% bố cục đa cột)**, module khử nhận dạng ngoại tuyến đạt tỷ lệ xử lý hoàn tất **100,00% (0 lỗi kỹ thuật)** với tốc độ trung bình **6,44 giây/CV**. Về chất lượng bảo mật dữ liệu cá nhân, hệ thống đạt **Recall = 95,76%, Precision = 100,00%, F1-score = 97,84%** tính riêng trên các thực thể nhạy cảm tăng thêm, và đạt **Recall = 98,97%, Precision = 100,00%, F1-score = 99,48%** xét trên toàn bộ 1.462 vị trí nhạy cảm của tài liệu đầu ra; **89,00% số hồ sơ** đạt chuẩn sạch tuyệt đối ($\text{FN} = 0, \text{FP} = 0$) không cần hậu kiểm thủ công, đồng thời đạt độ phủ **100,00%** đối với họ tên, số điện thoại, email, ảnh chân dung, giới tính và tên trường đào tạo.

### 5.2. Hạn chế hiện tại

- **Hạn chế 1 (Nhiễu ký tự ẩn trong luồng PDF):** Một số trình tạo PDF chèn các ký tự điều khiển vô hình (như `U+FEFF`, `U+200B`) xen giữa hoặc ngay sau địa danh khiến biểu thức chính quy dựa trên ranh giới từ chuẩn bỏ sót thực thể.
- **Hạn chế 2 (Tên thương hiệu viết thường cách điệu và liên kết kho ứng dụng):** Các tên công ty viết thường chữ cái đầu (`redWEB LTD`) hoặc đường dẫn sản phẩm trên App Store / Google Play chưa được nhận diện đầy đủ nếu thiếu nhãn ngữ cảnh đứng trước.
- **Hạn chế 3 (Định dạng ngày sinh khuyết năm):** Trường hợp hồ sơ chỉ ghi ngày và tháng sinh (`08-Aug`) hoặc bị ngắt mất năm sinh chưa được quy tắc ngày tháng bắt trọn để tránh nhầm với mốc thời gian dự án.

### 5.3. Hướng phát triển tương ứng (Khớp 1–1 với hạn chế)

- **Giải pháp cho Hạn chế 1:** Bổ sung bước lọc sạch toàn bộ nhóm ký tự định dạng vô hình Unicode (`Cf` category: `U+200B`, `U+200C`, `U+200D`, `U+FEFF`) ngay trong hàm tiền xử lý `normalize_text()` trước khi đưa vào bộ phát hiện thực thể.
- **Giải pháp cho Hạn chế 2:** Cho phép chữ cái đầu viết thường đối với các cụm từ có hậu tố pháp nhân tường minh (`LTD`, `JSC`, `GmbH`, `Co., Ltd.`), đồng thời bổ sung quy tắc khử định danh đường dẫn kho ứng dụng (`apps.apple.com`, `play.google.com/store/apps/details?id=...`) khi bật chế độ ẩn danh nghiêm ngặt.
- **Giải pháp cho Hạn chế 3:** Mở rộng quy tắc ngữ cảnh `ContextDetector` riêng cho các dòng có nhãn tường minh `Date of birth:` / `Ngày sinh:` để cho phép khớp cả mẫu ngày-tháng khuyết năm (`DD-Mon`, `DD/MM`) mà không ảnh hưởng tới các dòng thời gian kinh nghiệm làm việc.
