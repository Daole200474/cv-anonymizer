# CV Anonymizer — Hướng dẫn Triển khai & Vận hành trên Server VM Công ty

Tài liệu này dành riêng cho Quản trị viên / Tech Lead / Tester triển khai và chạy thử nghiệm hệ thống ẩn danh CV trên máy ảo (**Server VM — Ubuntu/Debian Linux hoặc Windows Server**) của công ty.

---

## ⚡ Hướng dẫn Nhanh (Quick Start dành cho Sếp & Tester)

Nếu bạn chỉ muốn chạy thử nghiệm ngay với CV của công ty, chỉ cần thực hiện 5 bước:

1. **SSH vào server:**
   ```bash
   ssh devops@192.168.1.185
   ```
2. **Vào thư mục dự án:**
   ```bash
   cd ~/cv-anonymizer
   ```
3. **Đặt các CV cần test (`.pdf`, `.docx`, `.png`) vào thư mục:**
   👉 `private_inputs/`
4. **Chạy lệnh tự động 1-click:**
   ```bash
   bash scripts/run-cv-test.sh
   ```
5. **Xem kết quả:**
   * File PDF đã ẩn danh (che tên, SĐT, email, ảnh chân dung...): Thư mục **`private_outputs/`**
   * Bảng đối chiếu file gốc vs file ẩn danh: Mở file **`mapping.csv`**
   * Báo cáo kiểm duyệt chi tiết: Thư mục **`protected_reviews/`**

---

## 1. Hệ thống Anonymizer đang làm gì?

Module **CV Anonymizer** là "bức tường lửa bảo mật dữ liệu" (Privacy Firewall) đầu vào của hệ thống tuyển dụng:

1. **Che thông tin định danh trực tiếp (Direct PII - Bắt buộc 100%):**
   * Tự động xóa vĩnh viễn: Họ tên (`[FULL_NAME]`), Số điện thoại (`[+84_PHONE]`), Email (`[EMAIL]`), Địa chỉ nhà/số nhà/tên đường (`[ADDRESS]`), CCCD/CMND/Hộ chiếu (`[NATIONAL_ID]`), Link mạng xã hội cá nhân (`[PROFILE_URL]`), Ảnh chân dung và Mã QR.
   * **Bảo vệ trên cả 2 lớp:** Xóa vật lý các ký tự trong Text Layer (chống copy/extract) và phủ Annotation che phủ vĩnh viễn trên file PDF.
2. **Cấu hình ẩn danh tùy biến theo nhu cầu tuyển dụng (`config/policy.yaml`):**
   * Cho phép nhà tuyển dụng chủ động **BẬT** (che đi) hoặc **TẮT** (giữ lại): Tên trường đại học (`redact_school`), Tên công ty cũ (`redact_company`), Tỉnh/thành phố (`redact_city`), Ngày sinh (`redact_dob`), Giới tính (`redact_gender`).
3. **Bảo tồn năng lực chuyên môn:**
   * Giữ nguyên 100%: Kỹ năng kỹ thuật, công cụ, tên dự án, mô tả công việc, chuyên ngành, GPA, chứng chỉ chuyên môn để phục vụ so khớp với JD.
4. **Offline 100%:** Tuyệt đối không gửi dữ liệu ra ngoài Internet, tuân thủ Nghị định 13/2023/NĐ-CP.

---

## 2. Chuẩn bị môi trường trên Server VM (Chỉ làm 1 lần)

Yêu cầu máy ảo: Đã cài đặt **Python 3.11** trở lên và công cụ `git`.

### A. Nếu Server VM là Linux (Ubuntu / Debian / CentOS):
Mở Terminal trên server và di chuyển vào thư mục dự án `src/anonymize`:

```bash
cd src/anonymize

# 1. Khởi tạo môi trường ảo Python (.venv)
python3 -m venv .venv

# 2. Kích hoạt môi trường ảo
source .venv/bin/activate

# 3. Cài đặt các thư viện phụ thuộc
pip install --upgrade pip
pip install -r requirements.txt
pip install -e .

# 4. Kiểm tra hệ thống (chạy bộ 137 unit tests tự động)
pytest
```
*(Nếu thấy `137 passed` là hệ thống đã sẵn sàng 100%).*

### B. Nếu Server VM là Windows Server:
Mở PowerShell với quyền Administrator:

```powershell
cd src\anonymize

# 1. Tạo và kích hoạt môi trường ảo
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Cài đặt thư viện
pip install --upgrade pip
pip install -r requirements.txt
pip install -e .

# 3. Chạy test kiểm tra
pytest
```

---

## 3. Quy trình vận hành & Thao tác chi tiết

### Bước 1: Bỏ file CV cần test vào thư mục nào?
* Copy toàn bộ các file CV của công ty (hỗ trợ định dạng `.pdf`, `.docx`, `.png`, `.txt`) vào thư mục:
  👉 **`private_inputs/`**
  *(Nếu chưa có thư mục này, tạo bằng lệnh: `mkdir -p private_inputs`)*

### Bước 2: Tùy chỉnh quy tắc che (Nếu cần)
Mở file **`config/policy.yaml`** để cấu hình theo ý muốn:
* `true` = CHE THÔNG TIN NÀY
* `false` = GIỮ NGUYÊN CHO PHÉP NHÀ TUYỂN DỤNG XEM

```yaml
privacy:
  policy: high_privacy
  
  redact_school: false    # false: GIỮ LẠI tên trường đại học (HCM-UTE, Bách Khoa...)
  redact_city: false      # false: GIỮ LẠI tỉnh/thành phố (TP.HCM, Hà Nội...)
  redact_company: true    # true: CHE tên công ty cũ ([ORGANIZATION])
  redact_dob: true        # true: CHE ngày/năm sinh ([DOB])
  redact_gender: false    # false: GIỮ LẠI giới tính (Nam/Nữ)
```

### Bước 3: Dùng lệnh gì để chạy?

#### Cách 1: Chạy tự động 1-click bằng Script (Khuyến nghị cho sếp/tester)
* **Trên Linux Server:**
  ```bash
  chmod +x scripts/run-cv-test.sh
  ./scripts/run-cv-test.sh
  ```
* **Trên Windows Server:**
  ```powershell
  .\scripts\run-cv-test.ps1
  ```

#### Cách 2: Dùng lệnh dòng lệnh (CLI Commands)
* **Xử lý toàn bộ CV trong thư mục (Batch mode):**
  ```bash
  cv-anonymize process --input private_inputs --output private_outputs
  ```
* **Chạy thử nghiệm nhanh 1 file đơn lẻ:**
  ```bash
  cv-anonymize quick private_inputs/ten_file_cv.pdf
  ```
* **Tạo file báo cáo review chi tiết cho 1 file:**
  ```bash
  cv-anonymize review --input private_inputs/ten_file_cv.pdf --output protected_reviews
  ```

---

## 4. Kiểm tra kết quả ra sao?

Sau khi chạy xong, kết quả được xuất ra 2 thư mục:

1. **Kiểm tra File PDF đã ẩn danh:**
   * Nằm tại thư mục: **`private_outputs/`**
   * Tên file đầu ra được đặt theo mã UUID chuẩn (ví dụ: `2a42082b-b9b2-4ee1-bcf3-406a3e2e8316.pdf`) để bảo mật tuyệt đối, không lộ tên file gốc.
   * Mở file PDF lên kiểm tra: Các vùng Họ tên, SĐT, Email, Ảnh chân dung đã được bôi đen/trắng và dán nhãn `[FULL_NAME]`, `[+84_PHONE]`, `[EMAIL]`. Bôi đen thử chuột sẽ thấy text gốc đã bị xóa vĩnh viễn.
2. **Kiểm tra Báo cáo kiểm duyệt (Review Artifact):**
   * Nằm tại thư mục: **`protected_reviews/`**
   * Mỗi file có dạng `<document_id>.review.json` tổng hợp số lượng thông tin đã che (`pii_replacement_counts`) và cờ rủi ro (`risk_flags`).

---

## 5. Xem lại bảng Mapping đối chiếu thế nào?

Vì file đầu ra được đặt tên theo mã UUID để bảo mật danh tính, khi cần biết **file ẩn danh này là của ứng viên nào trong file gốc**, hãy xem file:

👉 **`mapping.csv`** (nằm ngay tại thư mục `src/anonymize/mapping.csv`)

### Cấu trúc file mapping:
```csv
anonymized_file,original_file,document_id,timestamp
2a42082b-b9b2-4ee1-bcf3-406a3e2e8316.pdf,Nguyen_Van_A_CV.pdf,2a42082b-b9b2-4ee1-bcf3-406a3e2e8316,2026-10-24 13:30:00
0c72489a-943d-472e-85eb-92cba972e391.pdf,Tran_Thi_B_CV.pdf,0c72489a-943d-472e-85eb-92cba972e391,2026-10-24 13:30:05
```

### Lệnh xem nhanh bảng mapping:
* **Trên Linux:**
  ```bash
  # Xem 10 file gần nhất dạng bảng đẹp
  tail -n 10 mapping.csv | column -s, -t
  ```
* **Trên Windows PowerShell:**
  ```powershell
  Get-Content mapping.csv -Tail 10
  ```
* **Trên Excel / VS Code:** Mở file `mapping.csv` trực tiếp để lọc và tìm kiếm theo tên file gốc.

