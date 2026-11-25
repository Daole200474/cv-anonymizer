# Module Chấm điểm và So khớp CV–JD (Scoring)

> [!IMPORTANT]
> **Phân định vai trò:** Đây là tài liệu **thiết kế chi tiết và cách xây dựng** module Scoring. Hướng dẫn cài đặt và lệnh chạy nhanh nằm tại [`src/scoring/README.md`](../../src/scoring/README.md). Giải thích các thuật ngữ kỹ thuật xem tại [Từ điển dữ liệu](../architecture/04-data-dictionary.md).

---

## 1. Cấu trúc mã nguồn và dữ liệu tham chiếu

| Tệp / Thư mục | Vai trò trong module |
| --- | --- |
| [`src/scoring/rubric.py`](../../src/scoring/rubric.py) | Lõi chấm điểm tất định (deterministic): so khớp 6 tiêu chí, tính `axis_scores`, `overall_fit_percent`, trích dẫn bằng chứng và ước lượng cấp bậc tham khảo |
| [`src/scoring/jd.py`](../../src/scoring/jd.py) | Cầu nối gọi `validate_jd`, `active_criteria`, `equal_active_weights` và bộ chuẩn hóa JD từ `src/extract/` |
| [`src/scoring/report.py`](../../src/scoring/report.py) | Định dạng kết quả chấm điểm thành báo cáo văn bản/JSON dễ đọc |
| [`src/scoring/cli.py`](../../src/scoring/cli.py) | Giao diện dòng lệnh ([CLI](../architecture/04-data-dictionary.md)) chạy chấm điểm độc lập cho một cặp CV–JD |
| [`data/rubrics/matching-aliases.json`](../../data/rubrics/matching-aliases.json) | Bảng từ đồng nghĩa (`aliases`, ví dụ `SQL Server` sang `sql`) và nhóm năng lực (`capability_groups`) dùng khi so khớp |
| [`data/rubrics/candidate-level-framework.json`](../../data/rubrics/candidate-level-framework.json) | Khung tham chiếu cấp bậc ứng viên (`Fresher` đến `Head`, chỉ mang tính gợi ý `advisory_only`) |

---

## 2. Luồng xử lý chính của thuật toán chấm điểm

1. **Xác thực đầu vào:** Kiểm tra nghiêm ngặt CV JSON theo `cv.schema.json` và JD JSON theo `jd.schema.json`. Module không tự đọc văn bản JD thô và không giao quyền chấm điểm cho [LLM](../architecture/04-data-dictionary.md).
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

### 3.1. So khớp từ khóa cho `skills`, `tools`, `education`, `certifications`
Hệ thống chuẩn hóa chữ thường, loại bỏ khoảng trắng thừa và đối chiếu theo thứ tự ưu tiên:
1. **Khớp chính xác (Exact match):** Trùng trực tiếp sau khi chuẩn hóa chuỗi.
2. **Khớp từ đồng nghĩa (Alias match):** Dùng bảng `aliases` trong `matching-aliases.json` (ví dụ `RESTful API` về `rest api`, `SQL Server` về `sql`).
3. **Khớp nhóm năng lực (Capability group):** Dùng `capability_groups` trong `matching-aliases.json`.
4. **Khớp tập token (Token subset fallback):** Chuẩn hóa gốc từ cơ bản (ví dụ `testing`/`tested` về `test`, `apis` về `api`).

### 3.2. So khớp Kinh nghiệm làm việc (`experience`)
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
