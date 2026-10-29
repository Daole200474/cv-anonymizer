# CV Anonymizer — Hướng dẫn Vận hành Cục bộ (Local Development)

Tài liệu này dành cho Developer / Tester chạy và kiểm thử module **CV Anonymizer** trên máy tính cá nhân (Môi trường Windows / PowerShell / VS Code).

---

## 1. Hệ thống Anonymizer đang làm gì?

Module **CV Anonymizer** là tầng đầu tiên trong pipeline xử lý CV của đồ án KLTN:

* **Mục tiêu:** Nhận CV gốc (PDF, Word DOCX, Ảnh PNG, Text) $\rightarrow$ Ẩn danh toàn bộ dữ liệu cá nhân theo quy định bảo vệ dữ liệu (Nghị định 13/2023/NĐ-CP) và tuyển dụng không thiên vị (Blind Hiring) $\rightarrow$ Xuất file PDF an toàn và JSON sạch để chuyển sang module trích xuất (Extract).
* **Quy tắc che thông tin:**
  * **Luôn luôn che (Bắt buộc 100%):** Họ tên (`[FULL_NAME]`), Số điện thoại (`[+84_PHONE]`), Email (`[EMAIL]`), Địa chỉ nhà riêng (`[ADDRESS]`), CCCD/Hộ chiếu (`[NATIONAL_ID]`), Link mạng xã hội cá nhân (`[PROFILE_URL]`), Ảnh chân dung và Mã QR.
  * **Có thể cấu hình tùy ý (`config/policy.yaml`):** Bật/tắt che Tên trường (`redact_school`), Tên công ty cũ (`redact_company`), Tỉnh/thành phố (`redact_city`), Ngày sinh (`redact_dob`), Giới tính (`redact_gender`).
  * **Luôn luôn giữ nguyên:** Kỹ năng kỹ thuật (Hard skills), công cụ, chức danh công việc, tên dự án và mô tả dự án, chuyên ngành, GPA, chứng chỉ chuyên môn.
* **Cơ chế an toàn:** Chạy 100% Offline, áp dụng PyMuPDF Redaction xóa vĩnh viễn byte text gốc và ảnh chân dung.

---

## 2. Cài đặt Môi trường Cục bộ (Local Setup)

Yêu cầu: Máy tính cài đặt **Python 3.11 hoặc 3.12**.

Mở PowerShell tại thư mục `src/anonymize`:

Yêu cầu: Máy tính cài đặt **Python 3.11 hoặc 3.12**.

Mở PowerShell tại thư mục `src/anonymize`:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize

# 1. Tạo môi trường ảo
py -3.12 -m venv .venv
# hoặc: python -m venv .venv

# 2. Kích hoạt môi trường ảo
.\.venv\Scripts\Activate.ps1

# 3. Nâng cấp pip và cài đặt thư viện
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e ".[dev,ocr]"
```

Nếu chạy API/UI local, cài thêm server extra:

```powershell
python -m pip install -e ".[dev,ocr,server]"
```

> **Lưu ý mỗi lần mở lại VS Code / PowerShell:** Luôn chạy lệnh kích hoạt `.venv`:
>
> ```powershell
> .\.venv\Scripts\Activate.ps1
> ```
>
> Khi kích hoạt thành công, đầu dòng lệnh sẽ có tiền tố `(.venv)`.

---

## 3. Quy trình chạy Ẩn danh CV trên máy Local

### Bước 1: Bỏ file CV vào đâu?

Đặt các file CV cần kiểm thử (file `.pdf`, `.docx`, `.png`, `.txt`) vào thư mục:
👉 **`..\..\data\private\raw\`** (từ repository root là `data/private/raw/`)

### Bước 2: Tùy chỉnh quy tắc che

Mở file **`config/policy.yaml`** để cấu hình theo nhu cầu:

```yaml
privacy:
  policy: high_privacy
  redact_school: false    # false: giữ lại tên trường đại học (HCM-UTE, Bách Khoa...)
  redact_city: false      # false: giữ lại tỉnh/thành phố (TP.HCM, Hà Nội...)
  redact_company: true    # true: che tên công ty cũ
  redact_dob: false       # false: giữ lại ngày sinh
  redact_gender: false    # false: giữ lại giới tính
```

### Bước 3: Dùng lệnh gì để chạy?

#### Cách A: Chạy 1-click tự động bằng script (Nhanh nhất)

```powershell
.\scripts\run-cv-test.ps1
```

*Script sẽ gọi `cv-anonymize anonymize-all` để quét toàn bộ file trong
`data/private/raw/`, xuất PDF sang `data/private/anonymized/`, sau đó sinh file
review cho từng file vào `data/private/reviews/`.*

#### Cách B: Chạy bằng lệnh CLI

* **Chạy toàn bộ thư mục (Batch mode):**
  ```powershell
  cv-anonymize anonymize-all
  ```

  Lệnh này **chỉ che CV**, không tạo review checklist.
* **Chạy 1 file lẻ theo tên:**
  ```powershell
  cv-anonymize anonymize "ten_file_cv"
  ```
* **Tạo file review kiểm toán cho 1 file:**
  ```powershell
  cv-anonymize review --input ..\..\data\private\raw\ten_file_cv.pdf --output ..\..\data\private\reviews
  ```

---

## 4. Chạy API + UI test nội bộ

API hiện dùng filesystem local để test trước khi nối MinIO. API không trả CV gốc,
chỉ cho tải PDF đã che hoặc ZIP các PDF đã che:

```powershell
python -m uvicorn cv_privacy_processor.api:app --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000/` để dùng UI. Các endpoint chính là `POST /jobs`,
`GET /jobs/{job_id}`, `GET /jobs/{job_id}/files`, `GET /jobs/{job_id}/download`,
`POST /jobs/{job_id}/download` (body `{"file_ids": [...]}` để tải các file đã chọn),
`GET /jobs/{job_id}/download/{file_id}`, `DELETE /jobs/{job_id}` và `GET /health`.
Policy `redact_school`, `redact_company`, `redact_dob`, `redact_gender` phải
được gửi rõ trong request; API không dùng default ẩn. Tùy chọn che tỉnh/thành
không thuộc UI/API boss-test.

---

## 5. Kiểm tra kết quả như thế nào?

1. **Xem file PDF đã ẩn danh:**
   * Mở thư mục: **`data/private/anonymized/`**
   * Tên file có dạng UUID (ví dụ: `2a42082b-b9b2-4ee1-bcf3-406a3e2e8316.pdf`).
   * Mở file PDF lên: Toàn bộ Họ tên, SĐT, Email, Ảnh đại diện đã được dán nhãn che phủ và xóa khỏi text layer.
2. **Xem báo cáo kiểm duyệt an toàn:**
   * Mở thư mục: **`data/private/reviews/`**
   * File `<document_id>.review.json` tổng hợp số lượng thực thể đã che (`pii_replacement_counts`) và các cờ cảnh báo (`risk_flags`).

---

## 6. Xem lại bảng Mapping đối chiếu thế nào?

Để biết file UUID trong `data/private/anonymized/` là của file gốc nào, hãy mở file:

👉 **`data/private/audit/anonymize-mapping.csv`**

### Cấu trúc cột trong file mapping:

* `anonymized_file`: Tên file đã ẩn danh (mã UUID).
* `original_file`: Tên file CV gốc ban đầu.
* `document_id`: Mã UUID của tài liệu.
* `timestamp`: Thời gian thực hiện ẩn danh.

### Lệnh xem nhanh trong PowerShell:

```powershell
# Xem 10 dòng mapping gần nhất
Get-Content ..\..\data\private\audit\anonymize-mapping.csv -Tail 10

# Mở trực tiếp bằng VS Code hoặc Excel
code ..\..\data\private\audit\anonymize-mapping.csv
```

---

### Lệnh xem nhanh trong PowerShell:

## 7. Chạy Kiểm thử Tự động (Testing)

Để kiểm tra toàn bộ hệ thống và tránh lỗi hồi quy:

```powershell
python -m pytest
```
