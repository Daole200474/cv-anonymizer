# Khung Tham Chiếu Năng Lực Ứng Viên (Candidate Level Framework)

Tài liệu này giải thích chi tiết mục đích, nguyên tắc đánh giá và cấu trúc của file [candidate-level-framework.json](file:///c:/Users/DaoLe/Documents/KLTN/cv-anonymizer/data/rubrics/candidate-level-framework.json) trong hệ thống tuyển dụng công bằng `cv-anonymizer`.

---

## 1. Khái niệm cơ bản

### 1.1. File này là gì?
`candidate-level-framework.json` là một bộ chuẩn tham chiếu (rubric) quy định các mốc năng lực từ mức Fresher đến Trưởng bộ phận (Head of Department).

Khi hệ thống phân tích một CV đã ẩn danh, thuật toán đối chiếu dữ liệu trong CV với khung này để đưa ra một nhãn cấp bậc ước lượng (`estimated_level`).

### 1.2. Vị trí trong hệ thống
File được lưu tại `data/rubrics/candidate-level-framework.json` và được tiêu thụ bởi 2 module:
- Module chấm điểm thuật toán: [src/scoring/rubric.py](file:///c:/Users/DaoLe/Documents/KLTN/cv-anonymizer/src/scoring/rubric.py).
- Màn hình thẩm định đánh giá: [src/ui/llm_evaluator.py](file:///c:/Users/DaoLe/Documents/KLTN/cv-anonymizer/src/ui/llm_evaluator.py).

---

## 2. Nguyên tắc cốt lõi (Bảo đảm tuyển dụng công bằng)

Hệ thống đặt ra 3 nguyên tắc bất di bất dịch trong phần `rubric_metadata`:

### 2.1. Chỉ mang tính tham khảo (Advisory Only)
- Cấp bậc ước lượng (`estimated_level`) chỉ là một thông tin gợi ý cho nhà tuyển dụng tham khảo thêm.
- **Tuyệt đối không được dùng để**:
  1. Tự động loại ứng viên (không tự động từ chối hồ sơ).
  2. Quyết định thay cho cấp bậc nội bộ của doanh nghiệp.
  3. Suy đoán hay phóng đại thành tích không có bằng chứng trong CV.

### 2.2. Nguyên tắc bằng chứng (Evidence Rule)
Hệ thống không suy đoán mò mà phân định rõ 3 trạng thái của từng tiêu chí:
- `evidenced`: Có bằng chứng rõ ràng, cụ thể trong CV (ví dụ có chứng chỉ IELTS 6.5 ghi kèm điểm số).
- `not_evidenced`: Không tìm thấy bằng chứng trong nội dung CV. **Thiếu bằng chứng không đồng nghĩa với việc ứng viên không đạt**, mà chỉ là thông tin đó chưa được khai báo trên giấy tờ.
- `not_assessable_from_cv`: Tiêu chí thuộc về phẩm chất, thái độ, hoặc kỹ năng phỏng vấn không thể đo lường qua văn bản CV.

### 2.3. Quyền quyết định thuộc về JD (Decision Rule)
Mô tả công việc (JD) mới là thước đo chính để tính điểm số tương thích (`cv_jd_score`). Một ứng viên có thể có cấp bậc ước lượng là Junior nhưng lại đạt 95% điểm phù hợp với một JD yêu cầu Junior. Cấp bậc ước lượng không làm thay đổi điểm số so khớp CV-JD.

---

## 3. Các quy tắc tính toán và giả định nghiên cứu

### 3.1. Quy đổi giờ làm việc sang năm kinh nghiệm
- **Giả định chuẩn**: Một năm làm việc toàn thời gian tiêu chuẩn có 2.080 giờ công (40 giờ/tuần nhân 52 tuần).
- **Công thức quy đổi**:
  Số năm quy đổi = Số giờ tối thiểu / 2080 (làm tròn lên ở chữ số thập phân thứ hai).
- **Ví dụ**:
  - 5.200 giờ = 2,50 năm (mốc Junior).
  - 6.500 giờ = 3,13 năm (mốc Intermediate).
  - 16.500 giờ = 7,93 năm (mốc Senior).

### 3.2. Phân loại thời lượng dự án (Project Duration Scale)
- **Dự án ngắn hạn (short-term)**: Thời gian thực hiện dưới 6 tháng.
- **Dự án trung hạn (medium-term)**: Thời gian thực hiện từ 6 tháng đến 12 tháng.
- **Dự án dài hạn (long-term)**: Thời gian thực hiện trên 12 tháng.
- **Quy tắc an toàn (Fail-closed)**: Dự án chỉ được tính là hoàn thành (`completed`) khi có ngày kết thúc (`end_date`) và cờ `is_current` là false. Nếu thiếu ngày bắt đầu hoặc ngày kết thúc, hệ thống không tự ý đưa vào nhóm trung hạn hoặc dài hạn.

### 3.3. Quy tắc quy mô đội ngũ (Team Size Rule)
- Hệ thống chỉ ghi nhận quy mô nhóm (`team_size`) cho năng lực quản lý nếu ứng viên có vai trò dẫn dắt rõ ràng (chứa các từ khóa như: lead, leader, quản lý, trưởng nhóm, tech lead, manager, pm...).
- Nếu ứng viên làm việc trong một nhóm 50 người nhưng chỉ đóng vai trò thành viên phát triển bình thường, số lượng 50 người đó không được tính vào tiêu chí năng lực quản trị.

### 3.4. Quy tắc chứng chỉ ngoại ngữ (Language Certificate Rule)
- Chỉ đánh giá khi có tên kỳ thi cụ thể (IELTS hoặc TOEIC) kèm số điểm rõ ràng.
- Giá trị điểm trần (`ielts_max`, `toeic_max`) được định nghĩa là ranh giới bắt đầu của bậc tiếp theo, không phải điểm chặn trên để loại những ứng viên đạt điểm cao hơn.

---

## 4. Bảng tổng hợp 7 cấp bậc năng lực

Khung định nghĩa 7 cấp bậc từ L0 đến L5:

| Mã cấp bậc | Tên cấp bậc | Số năm kinh nghiệm tương đương | Dự án hoàn thành yêu cầu | Quy mô nhóm dẫn dắt | Chứng chỉ tiếng Anh tham chiếu |
| --- | --- | --- | --- | --- | --- |
| **L0_FRESHER** | Fresher | Chưa yêu cầu mốc năm | Chưa yêu cầu | Không yêu cầu | IELTS: 3.0 đến 4.0<br>TOEIC: 225 đến 405 |
| **L1_JUNIOR** | Junior | 2,5 năm (5.200 giờ) | Chưa yêu cầu số lượng | Không yêu cầu | IELTS: 4.0 đến 5.0<br>TOEIC: 405 đến 600 |
| **L1_INTERMEDIATE** | Intermediate | 3,13 năm (6.500 giờ) | Tối thiểu 1 dự án trung hạn (6 đến 12 tháng) | Không yêu cầu | IELTS: 5.0 đến 6.0<br>TOEIC: 600 đến 750 |
| **L2_SENIOR** | Senior | 7,93 năm (16.500 giờ) | Quản lý tối thiểu 4 dự án trung hạn | Tối thiểu 8 người | IELTS: 6.0 đến 6.5<br>TOEIC: 750 đến 850 |
| **L3_LEADER** | Leader | Không xét mốc cứng | 2 dự án liên phòng ban (xác minh qua phỏng vấn) | Tối thiểu 20 người | IELTS: 6.5 đến 7.0<br>TOEIC: Không áp dụng |
| **L4_MANAGER** | Manager | Không xét mốc cứng | Đóng góp điều phối chiến lược bộ phận | Mốc nâng cao 50 người | IELTS: 7.5 đến 8.0<br>TOEIC: Không áp dụng |
| **L5_HEAD** | Head of Department | Không xét mốc cứng | Quản trị vận hành đơn vị toàn diện | Mốc nâng cao 100 người | Không áp dụng mốc cứng |

---

## 5. Tóm tắt nhanh cho lập trình viên và kiểm thử viên

1. **Không phải bộ lọc cứng (No Hard Filter)**: Thuật toán không bao giờ loại bỏ hồ sơ vì không đạt một tiêu chí nào đó trong rubric này.
2. **Không tự điền giả định (No Hallucination)**: Thiếu dữ liệu thì ghi nhận là `not_evidenced`, không tự gán mặc định.
3. **Mỗi cấp bậc là mốc đầu vào (Entry Threshold)**: Đạt tiêu chí của bậc nào thì hỗ trợ bằng chứng cho bậc đó, ứng viên thiếu tiêu chí vẫn được đánh giá bình thường theo yêu cầu thực tế của từng JD cụ thể.
