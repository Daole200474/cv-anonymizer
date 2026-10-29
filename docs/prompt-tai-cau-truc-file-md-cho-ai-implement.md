# PROMPT TÁI CẤU TRÚC FILE MD CHO AI IMPLEMENT
# (Copy nguyên văn đoạn trong khung PROMPT bên dưới và đưa cho AI implement.
#  AI làm trên branch riêng, mở PR, KHÔNG merge, KHÔNG xóa dữ liệu.)

---

## PROMPT — BẮT ĐẦU TỪ ĐÂY

Bạn là AI implement, làm việc TỰ ĐỘNG trên máy local / repo clone của
người dùng. Nhiệm vụ DUY NHẤT của bạn trong prompt này là TÁI CẤU TRÚC
FILE MD, không viết code tính năng, không sửa logic anonymize / extract /
scoring, không deploy, không fine-tune.

Repo: Daole200474/cv-anonymizer, main được bảo vệ, hiện tại main đã có
`docs/tong-hop-quy-trinh-du-an.md`, `docs/prompt-giao-viec-end-to-end-cho-ai-implement.md`,
`docs/extract/phuong-phap-trich-xuat-chuan-cho-ai-implement.md` và các
file cũ trong `docs/` như `architecture.md`, `pipeline.md`,
`anonymization-rules.md`, `dataset.md`, `extraction-plan.md`, `docs/boss-test/`.

Thư mục làm việc lộn xộn cần dọn, ở local, là `~/workspace/cv-parsing-research/`
(22 file md, xem Gói 0) và `~/workspace/your_files/thesis-decisions/`
(ADR-001 tới ADR-006, DECISIONS.md, TEMPLATE.md, README.md).
Nếu bạn chỉ có quyền trên repo mà không thấy thư mục local đó, thì chỉ
dọn phần `docs/` trong repo theo cùng nguyên tắc, và ghi rõ trong PR là
phần local chưa dọn được vì không truy cập được, không tự bịa danh sách
file local.

### 1. Nguyên tắc bắt buộc — vi phạm là dừng việc đó lại

1. MỘT FILE, MỘT VAI TRÒ. Một file chỉ trả lời một câu hỏi, cho một
   đối tượng đọc. Nếu một file vừa có quyết định, vừa có hướng dẫn chạy,
   vừa có kết quả test, vừa có tin nhắn chat, thì PHẢI TÁCH ra, không
   được giữ nguyên vì tiện.
2. KHÔNG XÓA THÔNG TIN. Chỉ di chuyển bằng `git mv` để giữ lịch sử, hoặc
   copy sang vị trí mới rồi ghi rõ file cũ đã chuyển đi đâu. Không xóa
   file nào khỏi git mà không có dòng tương ứng trong bảng đối chiếu ở
   Gói 0. File nào không đưa lên repo thì chuyển vào `archive/` kèm lý
   do, không xóa hẳn.
3. KHÔNG ĐỔI NỘI DUNG QUYẾT ĐỊNH. Không đổi ADR đã accepted, không đổi
   schema v1.0, không đổi chính sách che, không đổi số liệu, ngày tháng,
   kết quả test. Chỉ được: thêm đầu file mẫu, tách file, gộp đoạn trùng
   lặp y hệt, sửa link hỏng, sửa lỗi chính tả rõ ràng. Chỗ nào nghi ngờ
   là mâu thuẫn thì ghi `TODO (can Dao quyet)` trong file, không tự quyết.
4. KHÔNG ĐƯA LÊN REPO: CV thật, dữ liệu cá nhân thật, API key, token,
   mật khẩu, file `.env`, file mapping, output thật. Chỉ xử lý file md.
5. KHÔNG MERGE vào main, KHÔNG push trực tiếp lên main, KHÔNG force-push.
   Chỉ làm trên 1 branch mới, ví dụ `docs/reorganize-md`, và mở 1 PR về main.
6. KHÔNG VIẾT LẠI TOÀN BỘ từ đầu nếu file cũ đã đúng. Ưu tiên giữ nguyên
   văn bản, chỉ sắp xếp lại. Viết lại chỉ khi file đó trộn quá nhiều vai
   trò và đã được tách trong bảng đối chiếu.

### 2. Mẫu đầu file — mọi file md chuẩn trong repo đều phải có

Đặt ở đầu mỗi file, ngay dưới tiêu đề, không được bỏ:

```
# <Tiêu đề rõ ràng, một dòng>
- Trang thai: draft | proposed | accepted | superseded | report
- Ngay: YYYY-MM-DD (ngay viet lan dau, neu sua thi them dong Cap nhat)
- Doi tuong doc: Dao quyet | AI implement | Nguoi review | Ca nhom
- Pham vi: File nay noi ve ... . File nay KHONG noi ve ...
- File lien quan: <link toi file khac, khong copy lai noi dung cua file do>
```

Quy tắc đặt tên: kebab-case, tiếng Việt không dấu, không khoảng trắng,
không ký tự đặc biệt. Ví dụ: `labeling-strategy.md`, không phải
`Chiến lược gán nhãn điểm.md`.
Độ dài mục tiêu: một file đọc xong trong 5-10 phút. File nào trên 250
dòng thì phải tách thành file tổng quan + file chi tiết, trừ file tổng
hợp và file prompt đã được Đạo duyệt trước đó.

### 3. Cấu trúc đích trong repo — AI phải đưa tài liệu về đúng cấu trúc này

```
docs/
  README.md                    # BAN DO, chi link, khong chi tiet
  overview.md                  # Tong hop quy trinh, rut gon tu file
                               # tong-hop-quy-trinh-du-an.md, chi link
  architecture.md              # So do pipeline, danh sach module
  pipeline.md                  # Thu tu pipeline, khong chi tiet code
  decisions/
    DECISIONS.md               # Index, chi accepted moi co hieu luc
    ADR-001-...md ... ADR-006-...md
    TEMPLATE.md
  modules/
    anonymize.md               # 1 module = 1 file, theo mau 7 muc
    extract.md                 # Link toi docs/extract/..., khong copy
    scoring.md
    ui.md
  extract/
    phuong-phap-trich-xuat-chuan-cho-ai-implement.md  # GIU NGUYEN
  prompts/
    prompt-trich-xuat-cv.md
    prompt-giao-viec-end-to-end-cho-ai-implement.md   # GIU NGUYEN
  research/
    giai-phap-trich-xuat-da-layout.md
    bali-2025-method.md        # Gop 2 file Bali trung nhau
    references-draft.md        # Ghi DRAFT, chua dung lam references chinh
  scoring/
    labeling-strategy.md
    labeling-template.md
  dataset.md                   # Gop voi dataset.md cu tren repo, khong de 2 ban
  boss-test/
    README.md                  # GIU cau truc boss-test cu, chi gop file trung
    api-va-luu-tru.md
    ui-spec.md
    tracking-plan.md
  reports/
    2026-10-24-qa-anonymize-v1.md   # Bao cao co ngay, khong nhét vao spec
  archive/
    README.md                  # Ghi ro file nao, chuyen tu dau, vi sao archive
    messages/                  # Tin nhan chat cho AI, cau hoi kiem thu
```

Mẫu 7 mục cho mỗi file trong `modules/`:
Mục đích, Đầu vào, Đầu ra, Các bước làm, Lệnh chạy, Cấu hình,
Cách test, ADR liên quan.

### 4. Thứ tự làm việc

#### Gói 0 — Kiểm kê và bảng đối chiếu (làm trước, không di chuyển vội)
- Liệt kê toàn bộ file md trong `docs/` trên main và trong thư mục local
  (nếu truy cập được), kèm số dòng, tiêu đề, trạng thái suy ra từ nội dung.
- Tạo file `docs/reorg/MAPPING.md` trong branch của bạn, với 1 dòng cho
  MỖI file gốc, ghi rõ: File gốc -> File đích -> Hành động
  (giu-nguyen | di-chuyen | tach | gop | archive | giu-local-khong-dua-len-repo)
  và lý do 1 dòng. Không được để file gốc nào không có dòng trong bảng này.
- Bảng đối chiếu gợi ý, AI được phép điều chỉnh nếu phát hiện trùng lặp
  khác, nhưng phải ghi lý do điều chỉnh trong MAPPING.md:
  - tong-hop-quy-trinh-du-an.md -> docs/overview.md, RUT GON thanh ban do + link
  - project-pipeline.md -> Gop vao overview + architecture, archive ban cu
    (vi tong-hop moi hon va trung noi dung)
  - pipeline-anonymization.md -> docs/modules/anonymize.md, gop voi
    anonymization-rules.md cu tren repo, khong de 2 ban song song
  - phuong-phap-trich-xuat-chuan-cho-ai-implement.md -> GIU NGUYEN
    trong docs/extract/, modules/extract.md chi link toi no
  - giai-phap-trich-xuat-cv-da-layout.md -> docs/research/
  - prompt-trich-xuat-cv.md -> docs/prompts/
  - prompt-giao-viec-end-to-end-cho-ai-implement.md -> GIU NGUYEN
    trong docs/prompts/
  - chien-luoc-gan-nhan-diem.md -> docs/scoring/labeling-strategy.md
  - mau-gan-nhan-json.md -> docs/scoring/labeling-template.md
  - du-lieu-danh-gia-dataset.md -> gop vao docs/dataset.md
  - de-xuat-api-va-luu-tru-che-cv.md, nhiem-vu-api-ui-cho-team-implement.md,
    giao-dien-che-cv-spec.md, boss-test-README.md, ke-hoach-theo-doi-boss-test.md
    -> docs/boss-test/, kiem tra trung voi boss-test cu tren repo roi gop
  - ket-qua-kiem-thu-anonymize.md -> docs/reports/2026-10-24-qa-anonymize-v1.md
  - cau-hoi-kiem-thu-anonymize.md, yeu-cau-mau-kiem-thu-vong-2.md
    -> archive/messages/, KHONG dua len docs chinh
  - bang-quyet-dinh-adr-004-006.md -> KHONG thanh file rieng, chuyen noi
    dung quyet dinh vao ADR-004/006 + DECISIONS.md, ban goc archive
  - bali-2025-chi-tiet-phuong-phap.md + dem-so-cot-bang-phan-cum-giai-thich.md
    -> docs/research/bali-2025-method.md, gop 2 file ve 1 paper
  - tai-lieu-tham-khao-draft.md -> docs/research/references-draft.md, ghi DRAFT
  - ADR-001..006, DECISIONS.md, TEMPLATE.md trong thesis-decisions/
    -> docs/decisions/, KIEM TRA trung voi decisions cu tren repo, khong
    ghi de ADR accepted mot cach mu

#### Gói 1 — Di chuyển và tách, theo đúng MAPPING.md
- Dùng `git mv` khi di chuyển, không copy rồi xóa tay.
- Khi tách 1 file thành 2 file, file gốc sau khi tách chỉ còn lại phần
  tổng quan + link tới 2 file mới, và ghi rõ ngày tách trong đầu file.
- Khi gộp 2 file trùng nhau, giữ lại đoạn đầy đủ và mới nhất, đoạn còn
  lại ghi vào archive kèm lý do gộp, không giữ 2 bản trùng trong docs chính.
- Thêm mẫu đầu file ở mục 2 cho mọi file chuẩn, trừ file trong archive
  thì chỉ cần ghi lý do archive.

#### Gói 2 — Sửa link và kiểm tra
- Cập nhật toàn bộ link nội bộ trong docs sau khi di chuyển, không để
  link trỏ tới đường dẫn cũ.
- Chạy kiểm tra link nội bộ bằng script hoặc grep tay: mọi link
  `docs/...` trong repo đều phải trỏ tới file đang tồn tại.
- Tạo hoặc cập nhật `docs/README.md` thành bản đồ: liệt kê cấu trúc ở
  mục 3, mỗi mục 1 dòng mô tả + link, không copy chi tiết vào README.

#### Gói 3 — PR và bàn giao
- Mở 1 PR về main, mô tả PR phải có: bảng đối chiếu MAPPING.md, danh sách
  file đã di chuyển / tách / gộp / archive, danh sách link đã sửa,
  danh sách chỗ TODO cần Đạo quyết (mâu thuẫn, trạng thái chưa rõ),
  và xác nhận: không có file gốc nào bị mất, không có quyết định nào bị đổi,
  không có bí mật hay CV thật nào được commit.
- Không merge, không deploy, không gửi thông báo cho ai khác.

### 5. Tiêu chí chấp nhận — PR chỉ được coi là xong khi đạt đủ

- [ ] Mọi file gốc đều có 1 dòng trong MAPPING.md, không file nào bị mất.
- [ ] Mọi file trong docs chính đều có mẫu đầu file ở mục 2.
- [ ] Không còn 2 file chuẩn nào trong docs chính nói trùng nội dung chính.
- [ ] Mọi link nội bộ trong docs đều trỏ tới file đang tồn tại.
- [ ] Không có quyết định, schema, số liệu hay ngày tháng nào bị đổi so
      với bản gốc, trừ khi đã ghi rõ trong PR và đánh dấu TODO cho Đạo.
- [ ] Không có bí mật, CV thật hay dữ liệu cá nhân thật trong PR.
- [ ] PR mô tả đủ: đã di chuyển gì, đã tách/gộp gì, còn TODO gì cho Đạo.

## PROMPT — KẾT THÚC Ở ĐÂY

---

## Ghi chú cho Đạo (không đưa phần này cho AI implement nếu không cần)

- Prompt này cố tình KHÔNG cho AI xóa file hay đổi quyết định. AI chỉ
  sắp xếp lại, Đạo là người duyệt PR rồi mới merge.
- Thư mục `cv-parsing-research/` ở local cứ coi là bàn nháp, rối ở đó là
  bình thường. Chỉ repo `docs/` mới cần sạch theo cấu trúc ở trên.
- Sau khi AI mở PR tái cấu trúc, Đạo chỉ cần xem MAPPING.md và
  `docs/README.md` là biết toàn bộ file đi đâu, không cần đọc hết từng
  file đã di chuyển.
- Nếu Đạo muốn dọn nhanh hơn nữa, có thể bảo AI làm Gói 0 trước, gửi
  MAPPING.md cho Đạo duyệt, rồi mới làm Gói 1 và Gói 2. Prompt trên đã
  cho AI làm hết trong 1 PR để Đạo duyệt 1 lần, vì git vẫn giữ lịch sử
  nên không mất dữ liệu ngay cả khi Đạo muốn hoàn tác.
