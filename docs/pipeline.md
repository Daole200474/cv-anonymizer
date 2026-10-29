# Project Pipeline — Hệ thống trích xuất & đánh giá CV
- Trang thai: accepted
- Ngay: 2026-10-29
- Doi tuong doc: Ca nhom
- Pham vi: File nay mo ta thu tu pipeline. File nay KHONG thay the huong dan chay tung module.
- File lien quan: [Architecture](architecture.md), [Overview](overview.md)

Mục tiêu: từ CV thật → ẩn danh đúng luật bảo vệ dữ liệu cá nhân Việt Nam →
trích xuất dữ liệu có cấu trúc → chấm điểm phù hợp với JD → giao diện cho
nhà tuyển dụng lọc CV.

> File này gộp ý tưởng từ `4_Tang_De_Xuat.md` (4 tầng đề xuất ban đầu) vào
> pipeline đã bàn.

## 1. Pipeline tổng quan (ngắn gọn)

```
CV thật
  → [1. Ẩn danh]      → CV ẩn danh
  → [2. Trích xuất]   → JSON có cấu trúc
  → [3. Chấm điểm]    → Điểm phù hợp + giải thích   (+ JD của công ty)
  → [4. Giao diện]    → Recruiter xem xếp hạng, lọc CV
```

4 giai đoạn bắt buộc. Ba phần nâng cao (chuẩn hóa kỹ năng song ngữ,
trọng số động, fine-tune model) để sau — xem mục 3.

---

## 2. Giải thích từng giai đoạn (ví dụ + định hướng làm)

### Giai đoạn 1 — Ẩn danh hóa

**Làm gì:** che thông tin định danh trực tiếp, giữ lại nội dung chuyên môn.
Nguyên tắc: *che những gì định danh được con người, giữ những gì mô tả
năng lực*; che thừa còn hơn che sót.

**Ví dụ:**

```
Vào : "Candidate A | 0900000000 | candidate@example.test | Ngày sinh: 01/01/1990"
Ra  : "Candidate B | [+84_PHONE] | [EMAIL] | Ngày sinh: [DOB]"
      (học vấn, kinh nghiệm, kỹ năng giữ nguyên)
```

**Định hướng làm:**
- Dùng bộ detector chuyên dụng: Regex (SĐT, Email, CCCD, ngày sinh, địa chỉ)
  + `VietnameseNameDetector` (luật họ, tên đệm tiếng Việt, phân tích layout header).
  Không dùng mô hình AI NER nặng để đảm bảo tốc độ cao, chạy 100% offline và không phụ thuộc GPU.
- Thay bằng dữ liệu giả **giữ nguyên định dạng** để layout không vỡ.
- Mỗi script có self-test: chạy `python <script>.py` phải báo ĐẠT
  (không sót thông tin thật, không che nhầm ngày đi làm).
- **Trạng thái:** đã xong.

Chi tiết kỹ thuật: xem [anonymize module](modules/anonymize.md).

### Giai đoạn 2 — Trích xuất → JSON

**Làm gì:** từ CV đã ẩn danh, đọc đúng thứ tự trên layout phức tạp
(1/2/3 cột, sidebar, bảng, 2 trang) rồi trích các trường về JSON.

**Ví dụ:**

```
Vào : đoạn văn CV (đã ẩn danh, thứ tự đọc đúng)
Ra  : {"kỹ năng": ["Python", "SQL"],
       "kinh nghiệm": [{"công ty": "ABC", "chức danh": "Fresher QA",
                        "thời gian": "2022-2024"}],
       "học vấn": {"trường": "ĐH Công nghiệp TP.HCM", "ngành": "CNTT",
                   "nam_tot_nghiep": 2022, "da_tot_nghiep": true}}
```

**Định hướng làm:**
- PyMuPDF đọc PDF lấy chữ + tọa độ → XY-Cut khôi phục thứ tự đọc
  (đây là phần nghiên cứu chính của khóa luận).
- Trích trường theo kiểu hybrid: regex cho trường có mẫu cố định,
  LLM cho trường tự do (mô tả công việc, kỹ năng).
- Đánh giá: F1 trên ~100 CV tự gán nhãn; so 2 baseline — PyMuPDF thô
  vs pipeline có XY-Cut — để chứng minh bước sắp xếp lại thứ tự có ích.

### Giai đoạn 3 — Chấm điểm với JD

**Làm gì:** so JSON đã trích xuất với yêu cầu trong JD, cho điểm từng
tiêu chí rồi tổng hợp thành điểm phù hợp.

**Ví dụ:** (JD yêu cầu Python, Docker, ≥2 năm kinh nghiệm, tốt nghiệp ĐH CNTT)

```
Tiêu chí JD              │ Dữ liệu từ JSON   │ Điểm
Biết Python (2đ)         │ có Python         │ 2/2
Biết Docker (2đ)         │ không có          │ 0/2
≥ 2 năm kinh nghiệm (2đ) │ đúng 2 năm        │ 2/2
Tốt nghiệp ĐH CNTT (2đ)  │ đúng              │ 2/2
Tổng                     │                   │ 6/8 = 7.5/10
```

**Định hướng làm (bản đầu):**
- Nhóm tự xây **rubric mẫu**: liệt kê tiêu chí từ JD, mỗi tiêu chí có
  thang điểm rõ ràng; bản đầu dùng **trọng số bằng nhau** cho mọi tiêu chí.
- Chấm thủ công trên ~100 CV mẫu để có tập nhãn ban đầu.
- **Bài toán nhãn đang kẹt** (công ty loại thẳng / dừng khi đủ người nên
  thiếu thang điểm): các hướng xử lý — dùng phễu tuyển dụng làm thang thứ
  bậc (offer > phỏng vấn > qua vòng CV > loại thẳng); chấm theo cặp
  pairwise rồi suy thứ hạng; chấm lại 50–100 CV mẫu; LLM chấm sơ + người soát.

### Giai đoạn 4 — Giao diện

**Làm gì:** nơi recruiter thao tác và xem kết quả — không có giao diện
thì hệ thống không dùng được.

**Ví dụ luồng dùng:**

```
Recruiter upload 20 CV + đăng 1 JD
  → hệ thống tự chạy giai đoạn 1→3 cho từng CV
  → hiện bảng xếp hạng: CV #7: 8.5/10, CV #3: 7.0/10, ...
  → bấm vào từng CV xem giải thích:
    "Khớp: Python, SQL, 2 năm kinh nghiệm | Thiếu: Docker
     Nhận xét: đủ điều kiện phỏng vấn vòng kỹ thuật."
```

**Định hướng làm:**
- Bản demo khóa luận: dùng **Streamlit** (nhanh nhất) hoặc Flask.
- Trang kết quả phải có **phần giải thích**, không chỉ con số:
  skill gap (kỹ năng khớp / tương đồng / thiếu), chênh lệch số năm
  kinh nghiệm so với JD, đoạn nhận xét tiếng Việt + gợi ý phỏng vấn.

---

## 3. Phần nâng cao — để sau khi 4 giai đoạn chạy ổn

| Nâng cao | Giải quyết vấn đề gì | Vì sao chưa cần |
|---|---|---|
| Chuẩn hóa kỹ năng song ngữ (từ điển đồng nghĩa Việt–Anh) | CV ghi "kiểm thử tự động", JD ghi "automation testing" bị chấm sai là không khớp | Bản đầu chấp nhận chấm thiếu vài ca |
| Trọng số động theo JD | Intern nên nặng kỹ năng/học vấn, senior nặng kinh nghiệm; bản đầu mọi tiêu chí bằng điểm | Bản đầu dùng trọng số bằng nhau vẫn chạy |
| Fine-tune model chấm điểm | Máy tự học cách chấm thay vì rubric thủ công | Cần dữ liệu có nhãn — hiện đang kẹt (xem giai đoạn 3) |

## 4. Phạm vi khóa luận vs. hướng phát triển

- **Trong khóa luận:** 4 giai đoạn bắt buộc chạy được đầu–cuối trên bộ
  ~100 CV tự dựng, rubric và nhãn do nhóm tự xây.
- **Hướng phát triển:** 3 phần nâng cao + dữ liệu thật của công ty.
