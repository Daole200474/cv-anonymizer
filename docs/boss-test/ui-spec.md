# Đặc tả giao diện test che CV (bản tối thiểu cho sếp)
- Trang thai: accepted
- Ngay: 2026-10-29
- Doi tuong doc: AI implement, Nguoi review
- Pham vi: Yeu cau giao dien anonymize boss-test. File nay KHONG mo ta recruiter UI.
- File lien quan: [Boss-test map](README.md), [API va storage](api-va-luu-tru.md)

- Ngày: 2026-10-26
- UI hiện hành: `../../src/anonymize/ui/index.html` — được FastAPI phục vụ cùng API.
- Phạm vi: chỉ phục vụ đợt test bước anonymize. Không làm scoring, không làm JD, không làm UI recruiter đầy đủ (đó là bước 5 của pipeline, làm sau).

## 1. Một trang duy nhất, 3 khối

1. **Upload CV cần che**
2. **Danh sách job đã gửi**
3. **Ghi chú cho người test**

Không làm nhiều trang, không làm đăng nhập phức tạp cho bản test — API chạy trong mạng nội bộ, có API key riêng cho sếp là đủ. Nếu sau này public thì mới thêm đăng nhập.

## 2. Khối Upload

- Chọn 1 hoặc nhiều file, kéo-thả được, chỉ nhận PDF và DOCX.
- Giới hạn: 20MB/file, 50 file/job (đề xuất cho bản test, khớp với máy server 3.8GB RAM / 2 CPU — chạy lô nhỏ, tuần tự).
- Hiển thị tên file + dung lượng từng file, có nút xóa từng file trước khi gửi.
- Nút "Bắt đầu che" chỉ bật khi đã chọn ít nhất 1 file hợp lệ.

### Chế độ che (policy)

- Checkbox: Che tên trường — mặc định BẬT cho lần test đầu.
- Checkbox: Che tên công ty — mặc định BẬT cho lần test đầu.
- Không có checkbox che tỉnh/thành trong UI boss-test; policy này chỉ còn trong cấu hình CLI cũ.
- Luôn che, không cần chọn, hiển thị dạng danh sách cố định: họ tên, SĐT, email, CCCD/CMND, địa chỉ chi tiết, ảnh chân dung, tên người tham chiếu. Ngày sinh và giới tính có checkbox policy riêng.
- Ghi rõ ngay dưới checkbox: chế độ blind (che trường + công ty) chỉ để kiểm tra độ sạch của che, chưa dùng để chấm điểm. Muốn test chấm điểm phải chạy lại đợt khác với chế độ giữ trường + công ty.

## 3. Khối Danh sách job

Mỗi lần upload là một job. Mỗi job hiển thị:
- Mã job, số file, thời gian gửi, chế độ che đã dùng (phải ghi rõ, không giấu default).
- Trạng thái tổng + trạng thái từng file.
- Nút tải: Tải tất cả (ZIP) và Tải từng file — chỉ tải file ĐÃ CHE.
- Nút xóa job (xóa cả file đã che của job đó).

### Các trạng thái phải có

| Trạng thái | Ý nghĩa | Nút hiển thị |
|---|---|---|
| QUEUED | Đang chờ xử lý | Tải lại trạng thái |
| PROCESSING | Đang che, có thanh tiến trình / số file đã xong | Tải lại trạng thái |
| DONE | Xong hết | Tải ZIP, Tải từng file, Xóa job |
| REVIEW_REQUIRED | CV scan, OCR chưa đủ tin cậy, cần review thủ công — KHÔNG tự xuất file | Xem file review, Xóa job |
| FAILED (từng file) | File lỗi / không đọc được — không làm hỏng cả lô | Gửi lại file đó, Xóa job |

### Những thứ KHÔNG được có trong UI này

- Không có nút tải CV gốc.
- Không hiển thị tên file gốc (tên file gốc có thể lộ tên ứng viên) — chỉ hiển thị tên file đã che dạng UUID hoặc "CV đã che 1, 2, 3".
- Không hiển thị bảng mapping UUID ↔ thông tin gốc.
- Không hiển thị nội dung CV trong trình duyệt nếu không cần — chỉ tải file về.

## 4. Ánh xạ sang API (để team implement nối)

| Hành động trên UI | API |
|---|---|
| Bấm "Bắt đầu che" | `POST /jobs` (multipart: files + bốn policy `redact_school`, `redact_company`, `redact_dob`, `redact_gender`) → trả `job_id` |
| Tải lại trạng thái | `GET /jobs/{job_id}` |
| Liệt kê file đã che | `GET /jobs/{job_id}/files` |
| Tải tất cả | `GET /jobs/{job_id}/download` (ZIP) |
| Tải 1 file | `GET /jobs/{job_id}/download/{file_id}` |
| Xóa job | `DELETE /jobs/{job_id}` |

UI phải poll (hỏi lại) trạng thái mỗi vài giây khi job còn PROCESSING/QUEUED, vì job chạy ngầm, người dùng có thể đóng trang rồi quay lại sau.

## 5. Thông báo lỗi (viết bằng tiếng Việt, nói rõ cách sửa)

- "Chỉ nhận file PDF và DOCX." — khi chọn sai loại file.
- "File quá 20MB, hãy nén hoặc tách file." — khi quá dung lượng.
- "Tối đa 50 file/lần, hãy chia thành nhiều lần gửi." — khi quá số file.
- "Hệ thống đang bận, thử lại sau vài phút." — khi API lỗi chung, không hiện mã lỗi kỹ thuật dài.
- "File scan này cần review thủ công trước khi xuất." — khi REVIEW_REQUIRED.

## 6. Thứ tự làm cho team implement

1. Chốt UI hiện hành với sếp (sửa chữ, sửa thứ tự nút nếu sếp muốn).
2. Làm API `POST /jobs` + worker + `GET /jobs` + download trước, UI nối vào đúng 5 endpoint ở mục 4.
3. Thêm MinIO (bucket tách raw/anonymized), API key, retention/xóa.
4. Sau khi sếp test ok đợt blind này, mới bàn UI recruiter đầy đủ (bước 5: xem CV + điểm + lọc theo JD).

## 7. Các vấn đề để sau (theo ý Đạo ngày 2026-10-26)

- Cloudflare Tunnel: chỉ làm nếu sếp muốn test từ ngoài mạng công ty.
- OVHcloud free: không làm trong đợt test này vì đã có server nội bộ.
- "japc": chưa xác định được là gì, cần hỏi lại sếp chính tả/tên đầy đủ trước khi đưa vào kiến trúc.

## 8. Code giao diện bằng gì, và sếp truy cập bằng cách nào?

- **Bản demo hiện tại:** HTML + CSS + JavaScript thuần, 1 file duy nhất, không cần framework, không cần cài gì thêm. Mở file bằng trình duyệt là xem được, nhưng đây mới là bản mẫu với dữ liệu giả, chưa nối API thật.
- **Bản thật cho đợt test (khuyến nghị):** giữ nguyên HTML + CSS + JavaScript thuần, để FastAPI phục vụ luôn file tĩnh đó (StaticFiles) trên cùng server 192.168.1.185. Lý do: không cần bước build, không cần Node, nhẹ cho server 3.8GB RAM, team chỉ cần biết Python + HTML cơ bản là làm được, và UI với API cùng một nguồn (same origin) nên không vướng CORS.
- **Các lựa chọn khác, và vì sao chưa dùng lúc này:**
  - React / Vue: mạnh, đẹp, nhưng cần Node + build + deploy phức tạp hơn, thừa cho một trang upload + xem trạng thái + tải file.
  - Streamlit / Gradio (Python thuần): làm prototype rất nhanh, nhưng khó tùy biến đúng ý sếp (policy, trạng thái từng file, tải ZIP) và khó kiểm soát bảo mật file như làm tay bằng FastAPI.
  - FastAPI + Jinja2 template: cũng là lựa chọn tốt nếu team không muốn viết JavaScript nhiều — trang do server render sẵn, JavaScript chỉ lo upload và tải lại trạng thái.
- **Sếp truy cập bản thật bằng cách nào:**
  1. Code UI nằm trong repo tại `src/anonymize/ui/`, push lên GitHub, pull về server 192.168.1.185.
  2. Chạy API + UI trên server đó (Docker Compose, 1 container API phục vụ cả UI tĩnh).
  3. Sếp ở trong mạng công ty mở trình duyệt, gõ địa chỉ dạng `http://192.168.1.185:8000` (cổng cuối cùng do team chốt khi triển khai; 8000 là cổng mặc định thường dùng của FastAPI, còn muốn dùng cổng 80 thì cần thêm Nginx).
  4. Mở firewall trên server cho cổng đó (VD: `sudo ufw allow 8000/tcp`), nếu không sếp sẽ không vào được dù server đã chạy.
  5. Muốn sếp truy cập từ ngoài công ty (ở nhà) thì mới cần thêm VPN hoặc Cloudflare Tunnel — đã gác lại theo quyết định ngày 2026-10-26.
- **Lưu ý phân biệt:** file demo Muse tạo trong chat này không tự động thành trang web trên server của sếp. Muốn sếp dùng được thì phải đưa file đó vào repo rồi triển khai lên server như các bước trên. Còn nếu chỉ muốn sếp xem mẫu giao diện thì gửi file demo cho sếp mở trực tiếp trên máy sếp là đủ.

## 9. Gắn domain riêng — được, nhưng phải chọn đúng cách theo phạm vi truy cập

- **Domain chỉ là cái tên dễ nhớ trỏ tới server, không thay đổi API hay cách lưu file.** VD: thay vì sếp gõ `http://192.168.1.185:8000` thì gõ `https://che-cv.tencongty.vn`.
- **Chỉ dùng trong công ty:** trỏ domain nội bộ tới `192.168.1.185` qua DNS nội bộ của công ty hoặc file hosts trên máy sếp. Cách này không cần IP public, nhưng người ngoài công ty không vào được.
- **Muốn truy cập từ ngoài công ty mà vẫn giữ server nội bộ:** dùng Cloudflare Tunnel (free). Server tự nối ra Cloudflare, domain trỏ về Cloudflare, không cần mở port hay có IP public, và có sẵn HTTPS. Đây là cách hợp nhất với server hiện tại.
- **Muốn truy cập từ ngoài mà không dùng Tunnel:** cần server có IP public (VPS) rồi trỏ bản ghi A của domain tới IP public đó, cộng Nginx + chứng chỉ Let's Encrypt (free) để có HTTPS.
- **Không nên:** trỏ domain public thẳng tới `192.168.1.185` — IP này là IP riêng, trình duyệt ở ngoài công ty sẽ hiểu nhầm là mạng của chính nó và không vào được.
- **Nên dùng subdomain cho đợt test** (VD: `che-cv.tencongty.vn`) thay vì domain gốc, để không ảnh hưởng website chính của công ty.
- **Bắt buộc HTTPS khi đi qua internet:** CV thật mà gửi qua `http://` thì dữ liệu đi dạng thô, rất rủi ro. Cloudflare Tunnel hoặc Let's Encrypt đều cho HTTPS miễn phí.
- **Không đưa MinIO console ra domain public** — chỉ đưa UI/API ra, MinIO giữ nội bộ.
- Trạng thái ngày 2026-10-26: Đạo mới hỏi khả năng gắn domain, chưa chốt domain nào, chưa chốt truy cập nội bộ hay từ ngoài.

## 10. Quy trình triển khai đã chốt (2026-10-26)

Boss chỉ dùng trong công ty, không dùng ở nhà. Đạo đã có sẵn domain.

1. **Code ở VSCode (máy Đạo):** viết API FastAPI bọc lấy core anonymize hiện có (không viết lại core), viết thêm UI HTML/CSS/JS tối thiểu trong `src/anonymize/ui/`, API phục vụ luôn file tĩnh đó.
2. **Test ở máy Đạo trước khi push:** chạy API local, test bằng CV synthetic trước, kiểm tra output đã che, trạng thái REVIEW_REQUIRED với CV scan, tải ZIP.
3. **Push lên GitHub:** theo đúng quy tắc repo — làm trên branch riêng, mở Pull Request, merge vào `main`, không push thẳng lên `main`. Không push `.env`, key MinIO, API key, CV thật, file output.
4. **Mở server, pull về:** SSH vào 192.168.1.185, vào folder `cv-anonymizer`, `git pull` (lần pull sau vẫn cần token GitHub hoặc SSH key như lúc clone).
5. **Tạo chỗ lưu trữ trên MinIO:** chạy MinIO bằng Docker Compose cùng với API (2 service: api + minio). Tạo 2 bucket: `cv-raw` (CV gốc, private tuyệt đối) và `cv-anonymized` (CV đã che, chỉ tải qua API). Đặt tài khoản/mật khẩu MinIO mạnh, không để mặc định, chỉ mở console MinIO (cổng 9001) cho người quản trị trong nội bộ, không đưa cho sếp.
6. **Gắn domain nội bộ:** nhờ IT trỏ subdomain (VD: `che-cv.tencongty.vn`) tới 192.168.1.185 trong DNS nội bộ của công ty, rồi sếp mở domain đó trên trình duyệt trong công ty. Vì chỉ dùng nội bộ nên không cần Cloudflare Tunnel, và `http://` trong mạng LAN cho đợt test là chấp nhận được; muốn HTTPS nội bộ thì cần chứng chỉ nội bộ riêng, bàn sau nếu sếp yêu cầu.
7. **Sếp test:** bắt đầu bằng lô nhỏ CV thật, kiểm tra rò rỉ trong text layer của PDF đã che, rồi mới chạy lô lớn.
