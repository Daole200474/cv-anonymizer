# CV Anonymizer — Hướng dẫn Sử dụng trên Server VM

Tài liệu hướng dẫn nhanh cho Sếp / Tester chạy ẩn danh toàn bộ CV trên máy chủ nội bộ (`192.168.1.185`).

---

## ⚡ 4 Bước Sử Dụng Nhanh (Không Cần Cài Đặt Thêm Gì)

### Bước 1: Vào Server
Mở PowerShell hoặc Terminal trên máy tính, đăng nhập vào server:
```bash
ssh devops@192.168.1.185
```
*(Nhập mật khẩu `devops`)*

Di chuyển vào thư mục code:
```bash
cd ~/cv-anonymizer
```

---

### Bước 2: Bỏ file CV vào thư mục nào?
Đặt toàn bộ file CV cần test (`.pdf`, `.docx`, `.png`) vào thư mục:
👉 **`private_inputs/`**

**Cách đưa file từ máy tính lên thư mục này:**
* **Cách 1 (Dễ nhất):** Dùng phần mềm **WinSCP**, đăng nhập vào server rồi kéo thả các file CV từ máy tính vào thư mục `cv-anonymizer/private_inputs/`.
* **Cách 2 (Bằng lệnh PowerShell trên máy bạn):**
  ```powershell
  scp D:\ThuMucCV\* devops@192.168.1.185:~/cv-anonymizer/private_inputs/
  ```

---

### Bước 3: Dùng lệnh gì để chạy toàn bộ file?
Tại màn hình SSH của server, gõ đúng **1 lệnh**:
```bash
bash scripts/run-cv-test.sh
```
*(Hệ thống sẽ tự động quét và che sạch toàn bộ Họ tên, SĐT, Email, CMND, Địa chỉ, Ảnh chân dung... của tất cả CV trong `private_inputs/`)*.

---

### Bước 4: Tải kết quả về máy tính để kiểm tra
Mở một cửa sổ PowerShell trên máy tính cá nhân của bạn, chạy lệnh kéo toàn bộ kết quả về:

```powershell
# 1. Tải toàn bộ file PDF đã che về một thư mục (ví dụ ngoài Desktop)
scp devops@192.168.1.185:~/cv-anonymizer/private_outputs/* "$HOME\Desktop\KetQua_CV\"

# 2. Tải file đối chiếu mapping.csv về để tra cứu
scp devops@192.168.1.185:~/cv-anonymizer/mapping.csv "$HOME\Desktop\KetQua_CV\"
```

---

## 📋 Cách Đọc Kết Quả
Mở thư mục vừa tải về trên máy tính:
1. **File PDF (`private_outputs/`):** Tên file là mã UUID (ví dụ `2a42082b...pdf`). Mở lên sẽ thấy toàn bộ thông tin cá nhân đã được bôi đen và xóa khỏi file. Kỹ năng và kinh nghiệm vẫn giữ nguyên.
2. **File `mapping.csv`:** Mở bằng Excel hoặc Notepad để tra cứu: File UUID này là của ứng viên nào trong CV gốc.

---

## 🔄 Dành cho Dev: Cách Cập nhật Code mới lên Server
Khi có code mới ở máy tính, chạy 3 lệnh sau để cập nhật (không làm mất `.venv` và dữ liệu test):
```powershell
# Tại PowerShell máy bạn:
git archive --format=zip HEAD:src/anonymize -o cv_anonymizer.zip
scp cv_anonymizer.zip devops@192.168.1.185:~/

# Trên SSH của server:
python3 -m zipfile -e ~/cv_anonymizer.zip ~/cv-anonymizer/
```
