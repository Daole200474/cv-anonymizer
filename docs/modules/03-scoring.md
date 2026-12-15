# Module Chấm điểm và So khớp CV–JD (Scoring)

> [!IMPORTANT]
> **Phân định vai trò:** Đây là tài liệu **thiết kế chi tiết và cách xây dựng** module Scoring. Hướng dẫn cài đặt và lệnh chạy nhanh nằm tại [`src/scoring/README.md`](../../src/scoring/README.md). Giải thích các thuật ngữ kỹ thuật xem tại [Từ điển dữ liệu](../architecture/04-data-dictionary.md).

---

## 1. Cấu trúc mã nguồn và dữ liệu tham chiếu

| Tệp / Thư mục | Vai trò trong module |
| --- | --- |
| [`src/scoring/rubric.py`](../../src/scoring/rubric.py) | Lõi chấm điểm tất định (deterministic): so khớp 5 tầng cho 6 tiêu chí, tính `axis_scores`, `overall_fit_percent`, trích dẫn bằng chứng (`match_tier`, `similarity`) và ước lượng cấp bậc tham khảo |
| [`src/scoring/semantic.py`](../../src/scoring/semantic.py) | Bộ nhúng câu đa ngôn ngữ cục bộ (ONNX Bi-Encoder `paraphrase-multilingual-MiniLM-L12-v2` qua `fastembed`) kèm bộ nhớ đệm vector và cơ chế hạ cấp an toàn khi chạy môi trường tối giản |
| [`src/scoring/jd.py`](../../src/scoring/jd.py) | Cầu nối gọi `validate_jd`, `active_criteria`, `equal_active_weights` và bộ chuẩn hóa JD từ `src/extract/` |
| [`src/scoring/report.py`](../../src/scoring/report.py) | Định dạng kết quả chấm điểm thành báo cáo văn bản/JSON dễ đọc |
| [`src/scoring/cli.py`](../../src/scoring/cli.py) | Giao diện dòng lệnh ([CLI](../architecture/04-data-dictionary.md)) chạy chấm điểm độc lập cho một cặp CV–JD |
| [`data/rubrics/matching-aliases.json`](../../data/rubrics/matching-aliases.json) | Bảng từ đồng nghĩa song ngữ Việt - Anh (`aliases`), nhóm năng lực một chiều (`capability_groups`) và danh sách thực thể công nghệ định danh (`distinct_entities`) |
| [`data/rubrics/candidate-level-framework.json`](../../data/rubrics/candidate-level-framework.json) | Khung tham chiếu cấp bậc ứng viên (`Fresher` đến `Head`, chỉ mang tính gợi ý `advisory_only`) |

---

## 2. Luồng xử lý chính của thuật toán chấm điểm

1. **Xác thực đầu vào:** Kiểm tra nghiêm ngặt CV JSON theo `cv.schema.json` và JD JSON theo `jd.schema.json`. Module không tự đọc văn bản JD thô và không giao quyền chấm điểm cho [LLM](../architecture/04-data-dictionary.md). JD v2 chỉ chấm `requirements[]`; nhiệm vụ, môi trường và mục tham khảo không có điểm. Blocking hoặc không còn requirement chặn scoring; warning gắn item loại item đó. Xem [ADR-007](../architecture/adr/ADR-007-jd-v2-source-contract.md).
2. **Lọc bằng chứng hợp lệ từ CV:** Trích xuất các mục từ `skills`, `work_experience`, `education`, `certifications`, `candidate_profile`. Mọi trường trong `uncertain_fields` có cờ `scoring_allowed: false` bị loại bỏ thay vì mặc nhiên coi là đạt.
3. **Loại bỏ dữ liệu không được phép chấm:** `projects[]` trong CV chỉ hiển thị ngữ cảnh tham khảo; tên trường học, tên công ty và thông tin định danh ([PII](../architecture/04-data-dictionary.md)) không bao giờ tham gia phép tính.
4. **So khớp từng yêu cầu trong `requirements[]`:** Đối chiếu theo đúng **6 nhóm tiêu chí** chuẩn:
   - `experience` (Kinh nghiệm làm việc)
   - `skills` (Kỹ năng chuyên môn)
   - `tools` (Công cụ và công nghệ)
   - `education` (Học vấn)
   - `certifications` (Chứng chỉ)
   - `languages` (Ngoại ngữ)
5. **Tổng hợp điểm và ước lượng cấp bậc:** Tính điểm từng nhóm (`axis_scores`), chuẩn hóa lại tỷ trọng trên các nhóm thực sự có trong JD để ra `overall_fit_percent`, đồng thời tính nhãn cấp bậc tham khảo (`estimated_level`).

---

## 3. Cơ chế so khớp và quy tắc theo từng tiêu chí

### 3.1. So khớp 5 tầng Hybrid cho `skills`, `tools`, `education`, `certifications`
Hệ thống chuẩn hóa chữ thường, tách từ Unicode theo ranh giới từ và đối chiếu lần lượt qua 5 tầng tất định:
1. **Khớp chính xác hoặc từ đồng nghĩa (`exact_or_alias`):** Dùng bảng `aliases` song ngữ Việt - Anh trong `matching-aliases.json` trên ranh giới từ (ví dụ `RESTful API` về `rest api`, `Kiểm thử hồi quy` về `regression testing`, `Cử nhân` về `bachelor`).
2. **Khớp nhóm năng lực một chiều (`capability_group`):** Khi JD yêu cầu tên nhóm cha (như `Relational Database`, `Frontend Framework`, `SQL`), công nghệ thành viên trong CV (`PostgreSQL`, `React`, `SQL Server`) được công nhận; hai công nghệ anh em khác loại (`React` với `Vue`, `PostgreSQL` với `MySQL`) không tự khớp chéo.
3. **Khớp cụm từ theo ranh giới từ (`phrase_boundary`):** Mục bằng chứng của CV chứa trọn vẹn dãy từ khóa của yêu cầu JD (chặn lỗi bắt nhầm chuỗi con như `Java` trong `JavaScript` hoặc khớp ngược từ khái niệm hẹp lên khái niệm rộng).
4. **Khớp tập từ khóa thực nghĩa (`token_subset`):** Tối thiểu 2 từ khóa thực nghĩa của yêu cầu cùng xuất hiện trong mục bằng chứng của CV và thỏa mãn chốt chặn thực thể công nghệ.
5. **Khớp ngữ nghĩa Bi-Encoder cục bộ có kiểm soát (`semantic`):** Chỉ áp dụng cho `skills` và `education.major` (khi qua chốt chặn `distinct_entities`, kiểm tra đúng phạm vi/nhiệm vụ trên từng đoạn và không xung đột tính chất như `manual` với `automation`, `UI/Web` với `API/Mobile`). Hệ thống tách mệnh đề câu mô tả trách nhiệm và đo độ tương đồng Cosine bằng mô hình ONNX đa ngôn ngữ `paraphrase-multilingual-MiniLM-L12-v2` chạy offline cục bộ. Ngưỡng mặc định $\theta = 0.70$ được chọn tạm thời sau thử chín ngưỡng từ 0,50 đến 0,90, bước 0,05, trên 330 cặp CV–JD với rubric tham chiếu tự động: F1 micro toàn bộ cao nhất tại 0,70 (Precision 90,77%, Recall 76,22%, F1 82,86%; xem [phương pháp và kết quả](scoring-evaluation.md#11-khảo-sát-mở-rộng-ngưỡng-050090)); chưa được xác nhận tối ưu trên gold so khớp do người chấm hoặc tập test độc lập. `scoring_policy.semantic_threshold` trong từng JD có thể ghi đè mặc định. Các trường `tools`, `certifications` và bậc học `education.degree` chỉ đối sánh qua 4 tầng xác định đầu tiên để tránh nhận nhầm tên phần mềm hoặc bậc đào tạo (`Cao đẳng` với `Đại học`). Mọi kết quả khớp đều ghi rõ `match_tier` và `similarity` trong bằng chứng. Kết quả cũ cần chạy lại scoring sau khi cập nhật backend.

### 3.2. So khớp Kinh nghiệm làm việc (`experience`)
- **Điểm theo tỷ lệ:** Mặc định dùng `min(số năm có bằng chứng phù hợp / số năm yêu cầu, 1) × 100%`. Ví dụ 7/8 năm được 87,5%; trạng thái vẫn chưa đạt ngưỡng 8 năm. Không có bằng chứng phù hợp được 0%. Cấu hình `experience_mode: binary` giữ cách chấm đạt/không đạt. Kết quả đã lưu cần chấm lại để dùng công thức mới.
- **Phạm vi tổng thể (`experience_scope: "overall"`):** So sánh ngưỡng `minimum_years` với tổng số năm kinh nghiệm được tính từ các mốc thời gian trong `work_experience`.
- **Phạm vi chuyên sâu (`experience_scope: "evidence_scoped"`):** Chỉ áp dụng khi JD yêu cầu rõ số năm cho một mảng chuyên biệt; hệ thống yêu cầu bằng chứng công việc có mốc thời gian khớp đúng mảng đó, không lấy tổng số năm kinh nghiệm chung để bù.
- **Quy đổi thời gian:** `minimum_years` dùng số năm thập phân (`năm + tháng / 12`, ví dụ 2 năm 5 tháng là khoảng `2.416667` năm; `2.5` tương đương 2 năm 6 tháng).

### 3.3. So khớp Ngoại ngữ (`languages`)
- Quy đổi trình độ chữ (`beginner`, `intermediate`, `upper intermediate`, `fluent`, `native`...) và chứng chỉ về cùng thang chuẩn **CEFR** (`A1` đến `C2`, xếp hạng từ 1 đến 6) để đối chiếu với mức tối thiểu trong JD.

---

## 4. Công thức tỷ trọng và tính điểm tổng

- **Trạng thái từng nhóm tiêu chí:**
  - Nếu JD **không có** yêu cầu thuộc nhóm đó: gán `not_specified` (`score: null` — Không áp dụng), không bị tính 0 điểm và không làm giảm điểm tổng.
  - Nếu JD **có** yêu cầu nhưng CV không có bằng chứng: tính là không đạt (`missing` / `gaps`).
- **Phân bổ và chuẩn hóa tỷ trọng:**
  - Mặc định khi tạo JD mới, hàm `equal_active_weights` chia đều tổng `100%` (`1.0`) cho đúng các nhóm tiêu chí thực sự xuất hiện trong JD; các nhóm không áp dụng có tỷ trọng `0.0`.
  - Khi tính `overall_fit_percent`, hệ thống chỉ cộng trọng số trên tập các nhóm hiệu lực (có yêu cầu trong JD) và chuẩn hóa lại về tổng `100%`:
    $$\text{overall\_fit\_percent} = \frac{\sum_{c \in C_{\text{active}}} w_c \cdot s_c}{\sum_{c \in C_{\text{active}}} w_c}$$
    trong đó $C_{\text{active}}$ là tập các nhóm tiêu chí có trong JD, $w_c$ là tỷ trọng và $s_c$ là điểm phần trăm của nhóm $c$.
- **Tách biệt xếp hạng và quyết định tuyển dụng:** Điểm số và cấp bậc ước lượng (`estimated_level`) chỉ mang tính hỗ trợ tham khảo, không tự động loại hay quyết định tuyển ứng viên.
