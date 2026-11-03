# CV Anonymizer — Hướng dẫn Vận hành & Kiểm thử trên Server VM Công ty

# CV Anonymizer — Hướng dẫn Sử dụng trên Server VM

Tài liệu này hướng dẫn chi tiết cách sử dụng, kiểm thử và cập nhật module **CV Anonymizer** trên máy chủ ảo (**Server VM — IP `192.168.1.185` / Linux Ubuntu/Debian**) của công ty.
Tài liệu hướng dẫn nhanh cho Sếp / Tester chạy ẩn danh toàn bộ CV trên máy chủ nội bộ (`192.168.1.185`).

---

## ⚡ Hướng dẫn Nhanh dành cho Sếp & Tester (Quick Start)

## ⚡ 4 Bước Sử Dụng Nhanh (Không Cần Cài Đặt Thêm Gì)

> **Môi trường ảo Python và các thư viện đã được cài đặt sẵn 100% trên server.** Sếp/Tester không cần cài đặt thêm bất kỳ phần mềm hay thư viện nào!

Quy trình kiểm thử CV trọn gói gồm 4 bước:

### 1. Kết nối vào Server

Mở PowerShell (hoặc Terminal) trên máy tính của bạn và gõ:

### Bước 1: Vào Server

Mở PowerShell hoặc Terminal trên máy tính, đăng nhập vào server:

```bash
ssh devops@192.168.1.185
```

*(Nhập mật khẩu tài khoản `devops` khi được hỏi)*.
*(Nhập mật khẩu `devops`)*

Di chuyển vào thư mục code:

```bash
cd ~/cv-anonymizer
```

### 2. Đưa các file CV cần test vào Server

Copy các file CV của ứng viên (`.pdf`, `.docx`, `.png`) vào thư mục:
👉 **`~/cv-anonymizer/data/private/cv/raw/`**

*(Xem chi tiết 2 cách chuyển file bằng WinSCP hoặc lệnh SCP ở [Mục 1](#1-cach-dua-file-cv-len-server-va-tai-ket-qua-ve-may)).*

### 3. Bấm chạy chuyển đổi tự động 1-click

Trên màn hình dòng lệnh của server, chạy đúng **1 lệnh**:

```bash
bash scripts/run-cv-test.sh
```

Hệ thống sẽ tự động quét toàn bộ CV trong `data/private/cv/raw/`, che sạch thông tin nhạy cảm và xuất kết quả chỉ sau vài giây!

### 4. Tải kết quả về máy tính cá nhân để xem

Trên máy tính cá nhân của bạn (mở một tab PowerShell mới), chạy lệnh tải toàn bộ kết quả về Desktop:

```powershell
# Tải các file PDF đã che tên, SĐT, email...
scp devops@192.168.1.185:~/cv-anonymizer/data/private/cv/anonymized/*.pdf "$HOME\Desktop\"

# Tải file mapping để đối chiếu file gốc vs file ẩn danh
scp devops@192.168.1.185:~/cv-anonymizer/data/private/cv/audit/anonymize-mapping.csv "$HOME\Desktop\"
```

---

## 1. Cách đưa file CV lên Server và Tải kết quả về máy

### Bước 2: Bỏ file CV vào thư mục nào?

Đặt toàn bộ file CV cần test (`.pdf`, `.docx`, `.png`) vào thư mục:
👉 **`data/private/cv/raw/`**

Vì Server Linux không có giao diện đồ họa để click đúp mở file PDF, ta dùng một trong hai cách sau để truyền nhận file giữa máy tính và server:

### Cách A: Dùng phần mềm WinSCP (Khuyến nghị cho Sếp — Giao diện trực quan)

1. Tải và mở phần mềm **WinSCP**.
2. Chọn giao thức **SFTP** (Port `22`), Host name: `192.168.1.185`, User: `devops`, nhập Mật khẩu.
3. Màn hình bên trái là máy tính của bạn, màn hình bên phải là server:
   - **Để đưa CV lên:** Kéo thả các file CV từ máy tính thả vào thư mục `cv-anonymizer/data/private/cv/raw/`.
   - **Để lấy kết quả về:** Vào thư mục `cv-anonymizer/data/private/cv/anonymized/`, kéo các file PDF về máy tính của bạn để click đúp mở xem trực tiếp.

### Cách B: Dùng lệnh SCP trên PowerShell (Nhanh chóng cho Dev)

* **Đưa toàn bộ file CV từ máy tính lên Server:**
  **Cách đưa file từ máy tính lên thư mục này:**
* **Cách 1 (Dễ nhất):** Dùng phần mềm **WinSCP**, đăng nhập vào server rồi kéo thả các file CV từ máy tính vào thư mục `cv-anonymizer/data/private/cv/raw/`.
* **Cách 2 (Bằng lệnh PowerShell trên máy bạn):**
  ```powershell
  scp D:\ThuMucCV\* devops@192.168.1.185:~/cv-anonymizer/data/private/cv/raw/
  ```
* **Tải toàn bộ kết quả PDF và file tra cứu về máy tính:**
  ```powershell
  # Tải toàn bộ file PDF đã che
  scp devops@192.168.1.185:~/cv-anonymizer/data/private/cv/anonymized/* "$HOME\Desktop\KetQua_CV\"

  # Tải bảng đối chiếu file gốc vs file ẩn danh
  scp devops@192.168.1.185:~/cv-anonymizer/data/private/cv/audit/anonymize-mapping.csv "$HOME\Desktop\KetQua_CV\"
  ```

---

## 2. Hệ thống Anonymizer đang làm gì?

### Bước 3: Dùng lệnh gì để chạy toàn bộ file?

Tại màn hình SSH của server, gõ đúng **1 lệnh**:

```bash
bash scripts/run-cv-test.sh
```

*(Hệ thống sẽ tự động quét và che sạch toàn bộ Họ tên, SĐT, Email, CMND, Địa chỉ, Ảnh chân dung... của tất cả CV trong `data/private/cv/raw/`)*.

Module **CV Anonymizer** đóng vai trò là "bức tường lửa bảo mật dữ liệu" (Privacy Firewall) đầu vào của hệ thống tuyển dụng:

1. **Che thông tin định danh trực tiếp (Direct PII - Bắt buộc 100%):**
   * Tự động xóa vĩnh viễn: Họ tên (`[FULL_NAME]`), Số điện thoại (`[+84_PHONE]`), Email (`[EMAIL]`), Địa chỉ nhà/số nhà/tên đường (`[ADDRESS]`), CCCD/CMND/Hộ chiếu (`[NATIONAL_ID]`), Link mạng xã hội cá nhân (`[PROFILE_URL]`), Ảnh chân dung và Mã QR.
   * **Bảo vệ trên cả 2 lớp:** Xóa vật lý các ký tự trong Text Layer (chống copy/extract) và phủ Annotation che phủ vĩnh viễn trên file PDF.
2. **Cấu hình ẩn danh tùy biến theo nhu cầu tuyển dụng (`config/policy.yaml`):**
   * Cho phép nhà tuyển dụng chủ động **BẬT** (che đi) hoặc **TẮT** (giữ lại) các thông tin sau:
     * `redact_school`: Che tên trường đại học (`true`/`false`).
     * `redact_city`: Che tỉnh/thành phố (`true`/`false`).
     * `redact_company`: Che tên công ty cũ (`true`/`false`).
     * `redact_dob`: Che ngày/năm sinh (`true`/`false`).
     * `redact_gender`: Che giới tính (`true`/`false`).
3. **Bảo tồn năng lực chuyên môn:**
   * Giữ nguyên 100%: Kỹ năng kỹ thuật, công cụ, tên dự án, mô tả công việc, chuyên ngành, GPA, chứng chỉ chuyên môn để phục vụ so khớp với JD.
4. **Offline 100%:** Tuyệt đối không gửi dữ liệu ra ngoài Internet, tuân thủ Nghị định 13/2023/NĐ-CP.

---

## 3. Kiểm tra kết quả & Đọc bảng Mapping đối chiếu

### Bước 4: Tải kết quả về máy tính để kiểm tra

Mở một cửa sổ PowerShell trên máy tính cá nhân của bạn, chạy lệnh kéo toàn bộ kết quả về:

Sau khi chạy xong, kết quả được xuất ra:

```powershell
# 1. Tải toàn bộ file PDF đã che về một thư mục (ví dụ ngoài Desktop)
scp devops@192.168.1.185:~/cv-anonymizer/data/private/cv/anonymized/* "$HOME\Desktop\KetQua_CV\"

### A. File PDF đã ẩn danh (`data/private/cv/anonymized/`)
* Tên file đầu ra được đặt theo mã UUID chuẩn (ví dụ: `2a42082b-b9b2-4ee1-bcf3-406a3e2e8316.pdf`) để bảo mật tuyệt đối, không làm lộ tên ứng viên từ tên file gốc.
* Khi mở file PDF: Các vùng Họ tên, SĐT, Email, Ảnh chân dung đã được bôi đen và dán nhãn che phủ vĩnh viễn.

### B. Bảng đối chiếu `anonymize-mapping.csv`
Khi cần biết **file UUID này là của ứng viên nào trong file gốc**, hãy mở file `data/private/cv/audit/anonymize-mapping.csv`:
```csv
anonymized_file,original_file,document_id,timestamp
2a42082b-b9b2-4ee1-bcf3-406a3e2e8316.pdf,Nguyen_Van_A_CV.pdf,2a42082b-b9b2-4ee1-bcf3-406a3e2e8316,2026-10-24 14:00:00
# 2. Tải file đối chiếu mapping.csv về để tra cứu
scp devops@192.168.1.185:~/cv-anonymizer/data/private/cv/audit/anonymize-mapping.csv "$HOME\Desktop\KetQua_CV\"
```

* **Lệnh xem nhanh trên Server Linux:**
  ```bash
  cat data/private/cv/audit/anonymize-mapping.csv | column -s, -t
  ```

### C. Báo cáo kiểm duyệt chi tiết (`data/private/cv/reviews/`)

Mỗi file có dạng `<document_id>.review.json` ghi nhận số lượng từng loại thông tin đã che (`pii_replacement_counts`) và các cờ rủi ro (`risk_flags`).

---

## 4. Hướng dẫn Cập nhật (Update) Code mới lên Server (Dành cho Developer)

## 📋 Cách Đọc Kết Quả

Mở thư mục vừa tải về trên máy tính:

1. **File PDF (`data/private/cv/anonymized/`):** Tên file là mã UUID (ví dụ `2a42082b...pdf`). Mở lên sẽ thấy toàn bộ thông tin cá nhân đã được bôi đen và xóa khỏi file. Kỹ năng và kinh nghiệm vẫn giữ nguyên.
2. **File `data/private/cv/audit/anonymize-mapping.csv`:** Mở bằng Excel hoặc Notepad để tra cứu: File UUID này là của ứng viên nào trong CV gốc.

Khi Developer chỉnh sửa code ở máy cá nhân (Local) và muốn cập nhật thư mục `~/cv-anonymizer` trên Server:
------------------------------------------------------------------------------------------------------

> [!NOTE]
> Việc cập nhật đè code **hoàn toàn an toàn**: Nó chỉ ghi đè các file Python mới, **không hề làm mất môi trường `.venv`** và **không xóa các file CV test** của Sếp trong `data/private/cv/raw/`.

### Quy trình 3 lệnh để cập nhật:

#### Bước 1: Đóng gói code sạch tại máy Local

Mở PowerShell tại thư mục dự án trên máy bạn:

## 🔄 Dành cho Dev: Cách Cập nhật Code mới lên Server

Khi có code mới ở máy tính, chạy 3 lệnh sau để cập nhật (không làm mất `.venv` và dữ liệu test):

```powershell
# Tại PowerShell máy bạn:
git archive --format=zip HEAD:src/anonymize -o cv_anonymizer.zip
```

#### Bước 2: Bắn file zip lên Server

```powershell
scp cv_anonymizer.zip devops@192.168.1.185:~/
```

#### Bước 3: Đăng nhập Server và giải nén đè code mới

```bash
ssh devops@192.168.1.185
# Trên SSH của server:
python3 -m zipfile -e ~/cv_anonymizer.zip ~/cv-anonymizer/
```

Sau khi giải nén xong, server lập tức nhận các thay đổi mới nhất mà không cần cài đặt lại môi trường!
