# BÁO CÁO ĐÁNH GIÁ THỰC NGHIỆM MODULE TRÍCH XUẤT CV VÀ CHUẨN HÓA JD (EXTRACT MODULE)

**Đề tài:** Hệ thống hỗ trợ tuyển dụng công bằng bằng phương pháp ẩn danh và so khớp CV–JD  
**Sinh viên thực hiện:** Lê Thành Đạo (MSSV: 22722571) – Ngô Văn Ninh (MSSV: 22699421)  
**Giảng viên hướng dẫn:** ThS. Nguyễn Ngọc Lễ  
**Đơn vị:** Khoa Công nghệ Thông tin – Trường Đại học Công nghiệp Thành phố Hồ Chí Minh (IUH)  
**Cấu hình trích xuất đánh giá:** Pipeline chính thức `layout-gemini` (CV Extraction) & `GeminiJDParser` kết hợp tiền lọc an toàn và hậu kiểm xác định (JD Normalization)  
**Ngày thực hiện thực nghiệm:** 27/11/2026  

---

## 1. Mục đích và phạm vi thực nghiệm

Sau khi hồ sơ ứng viên đã được khử nhận dạng ngoại tuyến tại module `src/anonymize`, module trích xuất thông tin (`src/extract`) đảm nhiệm vai trò chuyển đổi hai nguồn dữ liệu phi cấu trúc gồm **tập tin PDF hồ sơ ứng viên đã ẩn danh** và **văn bản mô tả công việc (JD)** thành hai hợp đồng dữ liệu JSON chuẩn hóa (`cv.schema.json` và `jd.schema.json`) để cấp đầu vào trực tiếp cho thuật toán chấm điểm tất định (`src/scoring`).

Mục đích của thực nghiệm này là:
1. Đo lường định lượng hiệu quả trước và sau nâng cấp của kiến trúc trích xuất CV duy nhất được lựa chọn cho hệ thống sản xuất là **`layout-gemini`** trên **bộ dữ liệu kiểm thử độc lập gồm 100 CV đã ẩn danh** (cùng bộ 100 CV đã đánh giá ở giai đoạn khử nhận dạng, trong đó **92,00% có bố cục đa cột hoặc thanh bên phức tạp**).
2. Đo lường độ chính xác phân loại tiêu chí, khả năng khôi phục nhóm lựa chọn thay thế (`alternatives` / `minimum_matches`), xử lý ngưỡng ngoại ngữ và loại bỏ nhiễu tuyển dụng của bộ chuẩn hóa JD trên **bộ chuẩn đối sánh 12 kịch bản đa miền Việt – Anh (Synthetic Multi-Domain Benchmark)** và kiểm chứng độ ổn định hợp đồng trên **tập Holdout thực tế 25% (69 JD thuộc kho 276 JD thực tế)**.
3. Kiểm chứng tính tương thích đầu cuối (End-to-End Compatibility) khi đưa toàn bộ 100 tệp CV JSON đầu ra ghép chấm điểm trực tiếp với các tệp JD JSON đã chuẩn hóa trên `src/scoring`.

---

## 2. Kiến trúc Pipeline `layout-gemini` và các cải tiến kỹ thuật đã triển khai

### 2.1. Quy trình 3 giai đoạn của `layout-gemini`

Kiến trúc trích xuất CV `layout-gemini` vận hành theo cơ chế lai ghép giữa phân tích hình học tọa độ tất định và làm giàu ngữ nghĩa có ràng buộc bằng chứng:

1. **Giai đoạn 1 — Trích xuất phân vùng theo tọa độ thực (`stage_01_coordinate_extraction`):** Đọc lớp từ vựng kèm khung bao tọa độ điểm PDF thực (`0..595 pt`) bằng `PyMuPDF`, phát hiện bố cục một cột hoặc hai cột trên từng trang, gom cụm tiêu đề mục (kể cả tiêu đề giãn cách từng ký tự như `T E C H  S K I L L S`), và sinh tập bằng chứng dòng có gắn nhãn trang kèm tọa độ `bbox` (`evidence_lines`).
2. **Giai đoạn 2 — Làm giàu cấu trúc có neo bằng chứng (`stage_02_gemini_enrichment`):** Chỉ gửi văn bản đã ẩn danh và bản tóm tắt phân vùng tọa độ của Giai đoạn 1 tới mô hình ngôn ngữ lớn với nhiệt độ sinh `temperature = 0` và ép kiểu phản hồi `application/json`, sau đó đối sánh ngược từng trường đầu ra với `evidence_lines` để gắn mã định danh bằng chứng tọa độ `evidence_ids`.
3. **Giai đoạn 3 — Chuẩn hóa và kiểm định đóng an toàn (`stage_03_contract_validation`):** Chuẩn hóa tên công cụ/kỹ năng qua từ điển đồng nghĩa (`TOOL_ALIASES`, `SKILL_ALIASES`), hợp nhất các khoảng thời gian làm việc giao nhau để tính chính xác tổng số năm kinh nghiệm không trùng lặp, quét chặn triệt để khóa định danh bị cấm (`FORBIDDEN_KEYS`) cùng mọi thẻ giữ chỗ `[PLACEHOLDER]` (`preserve_placeholders`), và kiểm định nghiêm ngặt theo hợp đồng trước khi ghi tệp JSON.

### 2.2. Sáu hạng mục nâng cấp cốt lõi trong phiên bản đánh giá

Qua phân tích điểm nghẽn trên tập đo cơ sở (Pre-upgrade Baseline), chúng tôi đã thực hiện sáu nâng cấp kỹ thuật trực tiếp trong `src/extract`:

- **Sửa lỗi hệ tọa độ ma trận biến đổi CTM trên PDF thiết kế đồ họa:** Thay thế bộ đọc `pypdf` bị phóng đại tọa độ ngang tới `2.200 đơn vị` trên các hồ sơ xuất từ Canva/Figma bằng tọa độ điểm chuẩn của `PyMuPDF`, bổ sung cơ chế kế thừa tiêu đề mục khi trang 2 chuyển từ hai cột sang một cột và loại trừ dòng thông tin liên hệ chỉ chứa thẻ ẩn danh khỏi khối chưa gán nhãn (`unassigned_blocks`).
- **Tối ưu bộ nhớ đệm nhúng ngữ nghĩa tiêu đề (`SectionClassifier`):** Tiền tính toán vector nhúng của toàn bộ tập nhãn tiêu đề mục một lần duy nhất khi khởi tạo mô hình `paraphrase-multilingual-MiniLM-L12-v2`, giúp giảm thời gian phân loại tiêu đề cục bộ từ `6,64 giây/CV` xuống `0,05 giây/CV` (nhanh hơn khoảng 130 lần trên CPU).
- **Khôi phục liên kết bằng chứng tọa độ (`_attach_coordinate_evidence`):** Tự động ánh xạ các thực thể học vấn, kinh nghiệm, dự án, kỹ năng và chứng chỉ về đúng dòng văn bản kèm khung tọa độ `[x0, y0, x1, y1]` và số trang PDF trong mảng `evidence[]`, khắc phục triệt để tình trạng mảng `evidence[]` bị rỗng trước nâng cấp.
- **Hợp nhất khoảng thời gian kinh nghiệm chồng lấp và mở rộng chuẩn ngày tháng:** Hỗ trợ chuẩn hóa các định dạng ngày thực tế tại Việt Nam (`DD/MM/YYYY`, `MM/YYYY`, `Mon YYYY`, `Q1–Q4 YYYY`) và tính tổng số năm kinh nghiệm bằng thuật toán gộp đoạn thời gian giao nhau thay vì cộng dồn tuyến tính.
- **Tự phục hồi lỗi cú pháp JSON nhẹ và điều tiết hạn ngạch xoay vòng khóa API:** Bổ sung hàm `_repair_json_string()`, cơ chế chờ hồi cửa sổ hạn ngạch theo phút khi xoay vòng khóa API gặp mã `HTTP 429` và tham số chạy tiếp tục `--resume` cho lô lớn.
- **Nâng cấp bộ chuẩn hóa JD đa miền tiếng Việt – tiếng Anh:** Đồng bộ bảng ánh xạ công cụ với module CV, bổ sung quy tắc khôi phục nhóm điều kiện lựa chọn tiếng Việt (`ít nhất N trong các ngôn ngữ/kỹ năng sau`), khôi phục ngưỡng điểm ngoại ngữ độc lập (`TOEIC 650+`, `IELTS 6.5`) và bằng cấp/chuyên ngành tiếng Việt.

---

## 3. Hệ thống chỉ số đo lường thực nghiệm

### 3.1. Năm chỉ số đánh giá trích xuất CV trên bộ 100 CV

Trên tập $M = 100$ hồ sơ kiểm thử đã ẩn danh, chúng tôi thiết lập năm chỉ số định lượng bổ trợ nhau từ cấp độ hợp đồng dữ liệu, bảo mật riêng tư, bố cục hình học cho tới độ chính xác từng trường:

1. **Tỷ lệ đạt hợp đồng đầu ra — Contract Pass Rate ($\text{CPR}$):**
   $$\text{CPR} = \frac{|\{i \in \{1, \dots, M\} \mid \text{Status}_i = \text{EXTRACTED} \land \text{Errors}_{\text{schema}}(J_i) = \emptyset\}|}{M}$$

2. **Tỷ lệ tuân thủ không rò rỉ định danh — Zero-Leakage Compliance ($\text{ZLC}$):**
   $$\text{ZLC} = \frac{|\{i \in \{1, \dots, M_{\text{ext}}\} \mid \text{Keys}(J_i) \cap K_{\text{forbidden}} = \emptyset \land \text{Placeholder}(J_i) = \emptyset\}|}{M_{\text{ext}}}$$
   Trong đó $K_{\text{forbidden}}$ là tập 17 khóa định danh cá nhân/tổ chức bị cấm trong hợp đồng chấm điểm công bằng và $\text{Placeholder}(J_i)$ kiểm tra toàn văn chuỗi JSON không còn sót bất kỳ thẻ `[FULL_NAME]`, `[EMAIL]`, `[SCHOOL]`, `[ORGANIZATION]` nào.

3. **Độ bao phủ gán vùng bố cục Giai đoạn 1 — Section Assignment Coverage ($\text{SAC}$):**
   $$\text{SAC}_i = \frac{C_{\text{assigned}, i}}{C_{\text{assigned}, i} + C_{\text{unassigned}, i}}$$
   Trong đó $C_{\text{assigned}, i}$ là tổng số ký tự chuyên môn được gán đúng vào các phân mục chuẩn và $C_{\text{unassigned}, i}$ là số ký tự rơi vào khối chưa xác định tiêu đề.

4. **Độ chính xác trích xuất cấp trường thông tin ($\text{Precision}$, $\text{Recall}$, $F_1$):** Đối chiếu độc lập tệp JSON đầu ra với lớp văn bản chuẩn của tệp PDF nguồn trên 5 nhóm trường phục vụ chấm điểm (`skills_and_tools`, `education`, `work_experience`, `projects`, `languages_and_certs`):
   $$\text{Precision} = \frac{\text{TP}}{\text{TP} + \text{FP}}, \qquad \text{Recall} = \frac{\text{TP}}{\text{TP} + \text{FN}}, \qquad F_1 = \frac{2 \cdot \text{TP}}{2 \cdot \text{TP} + \text{FP} + \text{FN}}$$

5. **Tỷ lệ neo bằng chứng xác thực — Evidence Grounding Rate ($\text{EGR}$):** Tỷ lệ phần trăm các giá trị trường không suy diễn trong JSON có đối chứng từ vựng/đồng nghĩa trực tiếp trong văn bản PDF nguồn kèm liên kết mảng bằng chứng tọa độ `evidence[]`:
   $$\text{EGR} = \frac{N_{\text{grounded}}}{N_{\text{checked}}}$$

### 3.2. Bốn chỉ số đánh giá chuẩn hóa JD

1. **Tỷ lệ ổn định hợp đồng trên tập Holdout thực tế — Schema Stability Rate ($\text{SSR}$):** Tỷ lệ phần trăm các tệp JD thực tế trong tập Holdout 25% vượt qua toàn bộ quy trình lọc thông tin nhạy cảm, phân tích cấu trúc và kiểm định `jd.schema.json` mà không sinh lỗi hợp đồng.
2. **Tỷ lệ vượt qua bộ chuẩn đối sánh đa miền (Benchmark Case Pass Rate):** Tỷ lệ kịch bản kiểm thử đạt đồng thời tất cả ràng buộc về tiêu chí bắt buộc (`required`), tiêu chí ưu tiên (`preferred`), tiêu chí xem xét định tính (`review_requirements`), phạm vi kinh nghiệm (`overall` so với `evidence_scoped`), nhóm lựa chọn thay thế (`alternatives` + `minimum_matches`), ngưỡng điểm ngoại ngữ và bậc học.
3. **Tỷ lệ lọc sạch nhiễu và thông tin liên hệ nhà tuyển dụng (Noise & Contact Filtering Rate):** Tỷ lệ loại bỏ thành công các mục lương thưởng, phúc lợi, địa điểm làm việc, email và số điện thoại liên hệ trước khi gửi dữ liệu tới mô hình ngôn ngữ lớn và trong tệp JSON kết quả.
4. **Tỷ lệ tương thích chấm điểm đầu cuối (Downstream Scoring Compatibility):** Tỷ lệ cặp `(CV JSON, JD JSON)` thực thi thành công qua hàm `score_cv()` của module `src/scoring` mà không phát sinh ngoại lệ hợp đồng.

---

## 4. Kết quả thực nghiệm trích xuất CV (`layout-gemini`) trên 100 CV

### 4.1. So sánh hiệu quả trước và sau nâng cấp

**Bảng 1** tổng hợp sự thay đổi định lượng ở Giai đoạn 1 (trên toàn bộ 100 CV) và ở toàn tuyến `layout-gemini` (đối chiếu trực tiếp trên cùng mẫu phân tầng 15 CV trước – sau nâng cấp và mở rộng kiểm chứng toàn bộ 100 CV sau nâng cấp).

**Bảng 1: So sánh hiệu năng trích xuất CV trước và sau nâng cấp**

| Hạng mục đo lường | Trước nâng cấp (Pre-upgrade) | Sau nâng cấp (Post-upgrade) | Mức cải thiện ghi nhận |
| --- | ---: | ---: | --- |
| **Giai đoạn 1: Độ phủ gán mục trung bình ($\text{Mean SAC}$, 100 CV)** | 85,83% | **93,70%** | Tăng **+7,87 điểm %** |
| **Giai đoạn 1: Độ phủ gán mục trung vị ($\text{Median SAC}$, 100 CV)** | 93,66% | **97,40%** | Tăng **+3,74 điểm %** |
| **Giai đoạn 1: Số CV còn khối chưa gán $\ge 200$ ký tự** | 46 / 100 CV | **30 / 100 CV** | Giảm **16 CV** đa cột phức tạp |
| **Giai đoạn 1: Số CV nhận diện được mục Dự án (`projects`)** | 39 / 100 CV | **60 / 100 CV** | Tăng **+21 CV** (+53,85%) |
| **Giai đoạn 1: Số CV nhận diện được mục Kỹ năng (`skills`)** | 75 / 100 CV | **84 / 100 CV** | Tăng **+9 CV** |
| **Mẫu phân tầng 15 CV: Tỷ lệ đạt hợp đồng ($\text{CPR}$)** | 93,33% (14/15) | **100,00% (15/15)** | Xử lý triệt để lỗi cú pháp JSON |
| **Mẫu phân tầng 15 CV: Số dòng bằng chứng tọa độ `bbox` / CV** | 0,00 dòng | **22,00 dòng** | Khôi phục hoàn toàn liên kết tọa độ |
| **Toàn tập kiểm thử 100 CV: Tỷ lệ đạt hợp đồng ($\text{CPR}$)** | — | **100,00% (100/100)** | `0` CV bị chặn hoặc lỗi schema |
| **Toàn tập kiểm thử 100 CV: Tuân thủ không rò rỉ ($\text{ZLC}$)** | — | **100,00% (100/100)** | `0` khóa cấm, `0` thẻ `[PLACEHOLDER]` |
| **Toàn tập kiểm thử 100 CV: Số bằng chứng trung bình / CV** | — | **24,88 mục (21,83 có `bbox`)** | 100/100 CV có mảng `evidence[]` |

Số liệu tại **Bảng 1** chứng minh việc chuyển đổi sang tọa độ thực của `PyMuPDF` kết hợp chuẩn hóa tiêu đề giãn chữ đã giải quyết trực tiếp bài toán đan xen hai cột trên nhóm CV xuất từ công cụ thiết kế hiện đại, nâng trung vị $\text{SAC}$ lên **97,40%** và tăng số hồ sơ tách riêng được mục Dự án từ 39 lên 60 CV ngay từ bước tiền xử lý hình học. Đặc biệt, hồ sơ từng bị chặn do lỗi `JSONDecodeError` ở mẫu trước nâng cấp đã được khôi phục thành công, đưa tỷ lệ $\text{CPR}$ đạt **100,00% trên cả 100 CV kiểm thử**.

### 4.2. Độ chính xác cấp trường thông tin và tỷ lệ neo bằng chứng trên 100 CV

Kết quả kiểm toán độc lập trên **2.979 đơn vị thông tin trích xuất** thuộc 100 tệp CV JSON đầu ra được trình bày chi tiết tại **Bảng 2**.

**Bảng 2: Kết quả Precision, Recall và F1-score theo nhóm trường thông tin trên 100 CV**

| Nhóm trường thông tin chấm điểm | Đúng thực tế (TP) | Trích xuất dư / Diễn giải vượt văn bản gốc (FP) | Bỏ sót từ khóa nguồn (FN) | Precision (%) | Recall (%) | F1-score (%) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Kỹ năng kỹ thuật & Công cụ (`skills_and_tools`)** | 1.727 | 91 | 189 | 94,99% | 90,14% | 92,50% |
| **Học vấn & Điểm GPA (`education`)** | 195 | 30 | 0 | 86,67% | 100,00% | 92,86% |
| **Kinh nghiệm làm việc (`work_experience`)** | 443 | 1 | 0 | 99,77% | 100,00% | 99,89% |
| **Dự án chuyên môn (`projects`)** | 362 | 0 | 0 | 100,00% | 100,00% | 100,00% |
| **Ngoại ngữ & Chứng chỉ (`languages_and_certs`)** | 98 | 0 | 10 | 100,00% | 90,74% | 95,15% |
| **Tổng hợp toàn tập (Micro-average)** | **2.825** | **122** | **199** | **95,86%** | **93,42%** | **94,62%** |

Bên cạnh bảng chỉ số phân lớp, các thước đo kiểm chứng chuyên biệt ghi nhận kết quả rất tích cực:
- **Tỷ lệ neo bằng chứng xác thực ($\text{EGR}$):** Đạt **95,90%** (`2.857 / 2.979` mục thông tin trích xuất có đối chứng trực tiếp trong văn bản PDF nguồn), đi kèm trung bình **21,83 bằng chứng gắn tọa độ khung bao `bbox` trên mỗi CV** phục vụ đối chiếu trực quan.
- **Độ chính xác tuyệt đối điểm trung bình tích lũy (GPA Exact Match):** Đạt **100,00% (`33 / 33` CV có ghi điểm GPA)** — mọi giá trị điểm hệ 4 và hệ 10 (kể cả định dạng dấu phẩy thập phân tiếng Việt như `3,25/4,0` hoặc `8,1/10`) đều được chuẩn hóa chính xác mà không làm tròn sai lệch.
- **Độ chính xác phân tách Kinh nghiệm làm việc và Dự án:** Đạt $F_1 = 99,89\%$ đối với `work_experience` và $F_1 = 100,00\%$ đối với `projects`, không xảy ra hiện tượng gộp nhầm đồ án môn học vào thâm niên làm việc tại doanh nghiệp.

### 4.3. Phân tích sai số (Error Analysis) trên kết quả trích xuất CV

Qua phân tích chi tiết 122 trường hợp bị bộ kiểm toán đánh dấu $\text{FP}$ và 199 trường hợp $\text{FN}$ ở **Bảng 2**, chúng tôi xác định ba nguyên nhân kỹ thuật cụ thể:

1. **Chuẩn hóa bậc học ngầm định từ tên trường đại học (30 trường hợp `FP` của nhóm `education`):** Khi ứng viên chỉ ghi tên trường (`[SCHOOL]`), chuyên ngành (`Information Technology`) và niên khóa 4 năm (`2020 - 2024`) mà không viết tường minh từ `Bachelor` hay `Cử nhân`, mô hình ngôn ngữ tự động điền `"degree": "Bachelor"`. Về mặt ngữ nghĩa thực tế điều này thường hợp lý, nhưng theo tiêu chí kiểm toán nghiêm ngặt đối chứng từng từ với PDF gốc, các trường hợp không có từ khóa bậc học tường minh này được ghi nhận là suy diễn vượt văn bản nguồn.
2. **Tổng hợp cụm kỹ năng mô tả từ câu trách nhiệm công việc (91 trường hợp `FP` của nhóm `skills_and_tools`):** Một số kỹ năng được mô hình khái quát hóa thành cụm danh từ chuẩn (ví dụ tổng hợp câu mô tả sử dụng các dịch vụ đám mây thành `Cloud Computing` hoặc viết đầy đủ `Object-Oriented Programming` từ chữ viết tắt `OOP` trong văn bản gốc).
3. **Kỹ năng nằm rải rác trong câu mô tả dài không đưa lên danh sách kỹ năng gốc (189 trường hợp `FN` của nhóm `skills_and_tools`):** Ở các CV kiểm thử phần mềm dài 3–5 trang, những thuật ngữ như `test cases`, `test scenarios`, `uat` hoặc công cụ phụ trợ như `github`, `figma` chỉ xuất hiện thoáng qua bên trong đoạn văn mô tả nhiệm vụ dự án mà không nằm ở mục `SKILLS`, nên mô hình ưu tiên giữ trong `responsibilities` thay vì nhân bản toàn bộ lên mảng `skills.technical_skills`.

---

## 5. Kết quả thực nghiệm chuẩn hóa JD và tương thích chấm điểm

### 5.1. Kết quả trên bộ chuẩn đối sánh 12 kịch bản đa miền (Synthetic Benchmark)

Chúng tôi mở rộng bộ kiểm thử chuẩn hóa JD từ **4 kịch bản tiếng Anh ban đầu** lên **12 kịch bản đa miền Việt – Anh**, bao phủ 7 nhóm vị trí tuyển dụng CNTT phổ biến: `Full-Stack`, `Backend Java`, `Senior QA/Manual Tester (EN & VI)`, `IT Business Analyst (VI)`, `Mobile Flutter/React Native`, `AI/ML Engineer`, `Frontend React/NextJS (VI)` và `Senior DevOps Engineer`. Kết quả được trình bày tại **Bảng 3**.

**Bảng 3: Kết quả đánh giá bộ chuẩn hóa JD trên 12 kịch bản đa miền Việt – Anh**

| Nhóm kiểm chứng trong Benchmark | Quy mô kiểm tra | Kết quả đạt | Tỷ lệ đạt (%) |
| --- | ---: | ---: | ---: |
| **Tổng số kịch bản JD kiểm thử toàn diện** | 12 kịch bản (6 EN, 6 VI) | **12 / 12** | **100,00%** |
| **Tổng số tiêu chí chấm điểm định lượng (`requirements[]`)** | 103 tiêu chí | **103 / 103** | **100,00%** |
| **Tổng số tiêu chí xem xét định tính (`review_requirements[]`)** | 22 tiêu chí | **22 / 22** | **100,00%** |
| **Khôi phục nhóm lựa chọn thay thế (`alternatives` + `minimum_matches`)** | 3 kịch bản (EN & VI) | **3 / 3** | **100,00%** |
| **Phân biệt phạm vi năm kinh nghiệm (`overall` vs `evidence_scoped`)** | 11 kịch bản có số năm | **11 / 11** | **100,00%** |
| **Khôi phục ngưỡng điểm ngoại ngữ (`TOEIC 650`, `IELTS 6.5`) & Bậc học** | 6 kịch bản | **6 / 6** | **100,00%** |
| **Phát hiện xung đột cấp bậc tuyển dụng (`CONFLICTING_TARGET_LEVEL`)** | 1 kịch bản bẫy xung đột | **1 / 1** | **100,00%** |
| **Loại bỏ nhiễu lương thưởng, phúc lợi, địa chỉ và thông tin liên hệ HR** | 12 kịch bản | **12 / 12** | **100,00%** |

### 5.2. Kết quả độ ổn định trên tập Holdout JD thực tế (25% của kho 276 JD)

Để đảm bảo không xảy ra hiện tượng quá khớp (overfitting) trên dữ liệu tổng hợp, bộ chuẩn hóa JD được chạy kiểm chứng trực tiếp trên **tập Holdout độc lập gồm 69 tệp JD thực tế** (được tách cố định 25% bằng hàm băm `SHA-256` từ tổng số **276 tệp JD thực tế** trong kho dữ liệu doanh nghiệp). Kết quả thu được tại **Bảng 4**.

**Bảng 4: Kết quả chuẩn hóa trên tập Holdout 69 JD thực tế và kiểm thử tương thích Scoring**

| Chỉ số đánh giá thực nghiệm | Giá trị đo được | Tỷ lệ / Ghi chú |
| --- | ---: | --- |
| **Tổng quy mô kho JD thực tế / Tập Holdout đánh giá (25%)** | 276 JD / **69 JD Holdout** | Chia cố định theo mã băm `SHA-256` |
| **Tỷ lệ ổn định hợp đồng JD — Schema Stability Rate ($\text{SSR}$)** | **69 / 69 JD hợp lệ** | **100,00%** (`0` JD bị chặn, `0` lỗi schema) |
| **Tổng số tiêu chí chấm điểm trích xuất trên 69 JD Holdout** | **777 tiêu chí** | Trung bình **11,26** tiêu chí / JD (trung vị: 9,0) |
| **Phân bố 6 trục tiêu chí trên tập Holdout** | `skills`: 333, `tools`: 274, `experience`: 66, `education`: 55, `languages`: 32, `certifications`: 17 | Bao phủ đầy đủ cả 6 trục chấm điểm |
| **Tổng số tiêu chí xem xét định tính (`review_requirements[]`)** | **303 tiêu chí** | Trung bình **4,39** tiêu chí / JD |
| **Tỷ lệ lọc thông tin liên hệ cá nhân (Email / SĐT nhà tuyển dụng)** | **69 / 69 JD sạch PII** | **100,00%** (`0` email hoặc số điện thoại lọt vào JSON) |
| **Tương thích chấm điểm đầu cuối (`100 CV` ghép với `5 JD Holdout`)** | **500 / 500 lượt chấm** | **100,00%** chạy thông suốt qua `score_cv()` |

Đáng chú ý, trên 69 tệp JD thực tế của tập Holdout có nhiều văn bản tuyển dụng trình bày thiếu cấu trúc hoặc chứa yêu cầu mơ hồ: hệ thống đã tự động gắn cờ cảnh báo minh bạch trong `uncertain_fields` (gồm `127` mục `INCOMPLETE_CHOICE_GROUP` khi JD nêu số lượng lựa chọn nhưng không liệt kê danh sách rõ ràng, `1` JD chỉ mô tả công việc mà không nêu tiêu chí chấm điểm `NO_SCOREABLE_REQUIREMENTS`, `1` JD mâu thuẫn cấp bậc `CONFLICTING_TARGET_LEVEL` và `1` JD dùng nhãn cấp bậc phi chuẩn `UNSUPPORTED_TARGET_LEVEL`) thay vì làm gãy toàn bộ quá trình xử lý hoặc chấm điểm sai lệch.

---

## 6. Kết luận, hạn chế và hướng phát triển (Dùng cho Chương 5 Khóa luận)

### 6.1. Kết luận thực nghiệm module Trích xuất CV và Chuẩn hóa JD

Thực nghiệm độc lập trên **100 CV CNTT đã ẩn danh (92% đa cột)** và **tập Holdout 69 JD thực tế + 12 kịch bản đối sánh đa miền** khẳng định kiến trúc `layout-gemini` sau nâng cấp hoàn toàn đáp ứng yêu cầu vận hành thực tế của hệ thống tuyển dụng công bằng:
1. Đối với **trích xuất CV**, hệ thống đạt **tỷ lệ tuân thủ hợp đồng $\text{CPR} = 100,00\%$ (100/100 CV)**, **tỷ lệ không rò rỉ thông tin định danh $\text{ZLC} = 100,00\%$**, nâng độ bao phủ gán vùng tọa độ trung bình từ **85,83% lên 93,70%** (trung vị **97,40%**), đạt **Micro-Precision = 95,86%, Micro-Recall = 93,42%, Micro-F1 = 94,62%**, độ chính xác điểm GPA đạt **100,00% (33/33 CV)** và tỷ lệ neo bằng chứng xác thực đạt **95,90%** với trung bình **21,83 bằng chứng tọa độ `bbox` trên mỗi hồ sơ**.
2. Đối với **chuẩn hóa JD**, hệ thống đạt **100,00% (12/12 kịch bản)** trên bộ chuẩn đối sánh đa miền Việt – Anh và đạt **tỷ lệ ổn định hợp đồng $\text{SSR} = 100,00\%$ (69/69 JD)** trên tập Holdout thực tế, đồng thời đạt **100,00% tương thích đầu cuối** trên 500 lượt ghép chấm điểm thực tế với module `src/scoring`.

### 6.2. Hạn chế hiện tại

- **Hạn chế 1 (Suy diễn bậc học mặc định khi hồ sơ khuyết danh hiệu bằng cấp):** Trong khoảng 30% hồ sơ ứng viên chỉ ghi tên trường đại học và tên ngành học mà không ghi rõ danh hiệu bằng cấp (`Cử nhân`, `Kỹ sư`, `Bachelor`), mô hình ngôn ngữ có xu hướng điền mặc định `Bachelor` mà chưa gắn cờ `inferred = true` riêng cho trường `education[].degree`.
- **Hạn chế 2 (Phân tán kỹ năng chuyên môn trong đoạn mô tả dự án dài):** Với các hồ sơ dài từ 3 trang trở lên trình bày công nghệ hoặc kỹ thuật kiểm thử ẩn sâu trong đoạn văn trách nhiệm mà không liệt kê tại mục Kỹ năng, tỷ lệ thu hồi (`Recall`) của nhóm `skills_and_tools` dừng ở mức `90,14%`.
- **Hạn chế 3 (Phụ thuộc hạn ngạch tần suất gọi API bên ngoài ở chế độ `layout-gemini`):** Khi trích xuất đồng thời số lượng lớn hồ sơ với nhiều luồng song song, tốc độ thông lượng chịu giới hạn bởi hạn ngạch số yêu cầu mỗi phút (RPM) của nhà cung cấp mô hình ngôn ngữ lớn và đòi hỏi tệp PDF đầu vào phải có lớp văn bản trích xuất được (chưa tự động OCR đối với CV quét ảnh thuần túy tại module trích xuất).

### 6.3. Hướng phát triển tương ứng (Khớp 1–1 với hạn chế)

- **Giải pháp cho Hạn chế 1:** Bổ sung bước kiểm tra hậu kỳ tất định đối với trường `education[].degree`: nếu giá trị bậc học không khớp từ vựng hoặc từ đồng nghĩa trực tiếp trong vùng văn bản Học vấn của PDF gốc thì chuyển giá trị về `null` hoặc ghi nhận vào `uncertain_fields` với mã lý do `DEGREE_NOT_EXPLICIT`.
- **Giải pháp cho Hạn chế 2:** Kết hợp bộ quét từ điển thuật ngữ kỹ thuật hai chiều ngay trong bước chuẩn hóa hợp đồng để tự động gom bổ sung các kỹ năng/công cụ xuất hiện tường minh trong `work_experience[].responsibilities` và `projects[].technologies` vào tập chỉ mục kỹ năng phục vụ đối sánh, kèm nhãn nguồn gốc bằng chứng tương ứng.
- **Giải pháp cho Hạn chế 3:** Tích hợp hàng đợi điều tiết lưu lượng thích ứng theo tiêu đề phản hồi hạn ngạch của API (Adaptive Token-Bucket Rate Limiter) và bổ sung cầu nối gọi tự động tầng OCR ngoại tuyến cho các tệp PDF quét ảnh có lớp văn bản rỗng trước khi chuyển vào Giai đoạn 1.
