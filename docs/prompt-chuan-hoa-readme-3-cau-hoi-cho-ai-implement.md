# PROMPT CHUẨN HÓA README — MỖI README CHỈ TRẢ LỜI ĐÚNG 3 CÂU HỎI
# (Bản đã chốt theo quyết định của Đạo ngày 2026-10-29, xem mục Quyết định đã chốt.
#  AI làm trên branch riêng, mở PR, KHÔNG merge.)

## Quyết định đã chốt của Đạo ngày 2026-10-29 — AI không được tự đổi
1. Phạm vi: CHỈ làm trong repo cv-anonymizer trên GitHub. KHÔNG làm
   thư mục local cv-parsing-research (đó là bàn nháp của Muse, không
   phải tài liệu chính thức của repo).
2. Ngưỡng: Đạo đồng ý ngưỡng đề xuất — thư mục có từ 3 file trở lên,
   hoặc từ 2 thư mục con trở lên, hoặc là module thì cần README.
3. Ngôn ngữ: Song ngữ Anh-Việt, như README gốc hiện tại.
4. Phần thừa: Đạo đồng ý chuyển quy tắc an toàn sang AGENTS.md /
   CONTRIBUTING.md / docs/security.md, và GIỮ LẠI 1 dòng cảnh báo an
   toàn kèm link trong README.
5. Thư mục nhạy cảm: VẪN TẠO README, nhưng README đó phải an toàn
   (xem mục 2, phần Thư mục nhạy cảm).

---

## PROMPT — BẮT ĐẦU TỪ ĐÂY

Bạn là AI implement, làm việc TỰ ĐỘNG trên repo Daole200474/cv-anonymizer.
Nhiệm vụ DUY NHẤT của bạn trong prompt này là CHUẨN HÓA README.md,
không viết code tính năng, không sửa logic anonymize / extract / scoring,
không deploy, không đổi quyết định ADR, không đổi schema v1.0.

### 1. Quy tắc vàng — một README chỉ trả lời đúng 3 câu hỏi

Mọi file README.md, từ README gốc ở đầu repo cho tới README của từng
thư mục con, đều CHỈ có đúng 3 mục, theo đúng thứ tự này, không thêm mục
thứ 4, không thêm mục phụ ngoài 3 mục này:

1. Thư mục / dự án này làm gì?
   - Trả lời: mục đích là gì, giải quyết vấn đề gì, đầu vào là gì,
     đầu ra là gì, ai dùng nó.
   - Chỉ viết ở mức của chính thư mục đó, không viết chi tiết của thư
     mục con.
2. Thư mục / dự án này chứa những gì?
   - Trả lời: liệt kê các file và thư mục con trực tiếp bên trong nó,
     mỗi cái đúng 1 dòng mô tả + 1 link.
   - Đây là bản đồ, không phải tài liệu chi tiết. Không giải thích sâu
     chức năng bên trong của thư mục con, không liệt kê file ở sâu hơn
     1 cấp, không copy nội dung của file con vào đây.
3. Cách sử dụng như thế nào?
   - Trả lời: lệnh chạy nhanh nhất, điều kiện cần có trước khi chạy,
     và ví dụ chạy tối thiểu để thấy nó hoạt động.
   - Chỉ ghi lệnh ở mức của chính thư mục đó. Lệnh chi tiết của thư mục
     con thì để trong README của thư mục con đó, ở đây chỉ link tới.

Ngoài tiêu đề của file, KHÔNG được có tiêu đề mục nào khác ngoài 3 mục
trên. Bảng, danh sách và link chỉ được nằm bên trong 1 trong 3 mục đó.
Tiêu đề file vẫn giữ tên dự án hoặc tên thư mục, ví dụ `# CV Anonymizer`
hoặc `# src/anonymize`.

Ví dụ về mức độ sâu, đây là ĐÚNG và SAI:
- ĐÚNG, trong README gốc: `src/anonymize/ — Che thông tin định danh
  trong CV. Xem [src/anonymize/README.md](src/anonymize/README.md).`
  Chỉ 1 dòng, không nói nó dùng detector nào, không nói lệnh chi tiết.
- SAI, trong README gốc: giải thích detector tên, regex, NER, cách che
  từng loại PII, lệnh chạy từng bước của anonymize. Những thứ đó phải
  nằm trong `src/anonymize/README.md`, không nằm ở README gốc.
- ĐÚNG, trong `src/anonymize/README.md`: giải thích chi tiết anonymize
  làm gì, chứa file nào, chạy lệnh nào, vì đó là phạm vi của chính nó.
- SAI, trong `src/anonymize/README.md`: giải thích chi tiết extract
  hay scoring làm gì, vì đó là thư mục khác, ở đây chỉ được nhắc tới
  bằng 1 dòng là đầu ra của anonymize sẽ đưa sang extract, kèm link.

### 2. Thư mục nào cần có README.md

Ngưỡng ĐÃ CHỐT theo Đạo:
- README gốc ở đầu repo: bắt buộc phải có, và phải chuẩn hóa đầu tiên.
- Mọi thư mục con là module hoặc là nhóm tài liệu: bắt buộc phải có
  README, ví dụ `src/anonymize/`, `src/extract/`, `src/scoring/`,
  `src/ui/`, `docs/`, `docs/decisions/`, `docs/boss-test/`, `data/`.
- Thư mục con khác: chỉ tạo README khi thư mục đó có từ 3 file trở lên,
  hoặc có từ 2 thư mục con trở lên. Thư mục chỉ có 1-2 file và không
  có thư mục con thì KHÔNG tạo README mới, chỉ liệt kê nó trong README
  của thư mục cha bằng 1 dòng.

Thư mục nhạy cảm — VẪN TẠO README, nhưng README phải an toàn:
- Vẫn tạo README cho thư mục nhạy cảm, ví dụ `data/private/` và các
  thư mục chứa dữ liệu local, nhưng README đó CHỈ được mô tả chung,
  không được liệt kê tên file dữ liệu thật, không được chứa dữ liệu
  cá nhân thật, không được chứa secret, không được paste nội dung file
  thật vào.
- Mục 2 (Chứa gì) của README nhạy cảm chỉ được ghi ở mức loại dữ liệu,
  ví dụ: `Chứa file CV gốc chỉ dùng local, không commit lên GitHub.`
  Không liệt kê từng file CV thật.
- Mục 3 (Cách sử dụng) của README nhạy cảm chỉ được ghi quy tắc truy
  cập, quy tắc không commit, và cách xóa sau khi dùng, kèm link tới
  file quy tắc an toàn.
- Nếu thư mục nhạy cảm bị `.gitignore` chặn thì README trong đó sẽ
  không vào được PR. AI KHÔNG được force-add file bị ignore. AI ghi rõ
  trong bảng đối chiếu là README đó chỉ tồn tại local, và ghi rõ lý do.

Nếu một thư mục đã có README nhưng README đó đang trả lời quá 3 câu hỏi,
ví dụ đang chứa thêm quy tắc an toàn, quy trình đóng góp, ownership,
lịch sử, thì AI phải tách phần thừa ra, không được giữ nguyên vì tiện.

### 3. Nội dung thừa hiện tại trong README gốc thì chuyển đi đâu

README gốc hiện tại đang chứa thêm, ngoài 3 câu hỏi:
- Bảng điểm bắt đầu và ownership (file nào là nguồn chuẩn).
- Luồng pipeline chi tiết.
- Quy tắc an toàn repository và danh sách tuyệt đối không upload.

AI xử lý phần thừa theo nguyên tắc sau, không xóa thông tin:
- Phần nào là bản đồ và link thì giữ lại, nhưng phải đưa vào đúng mục 2
  (Chứa những gì), mỗi file chỉ 1 dòng, không giữ bảng dài giải thích
  chi tiết từng file.
- Phần quy tắc an toàn, quy trình làm việc, chỉ dẫn cho AI: CHUYỂN sang
  file đã có sẵn và đúng vai trò của nó, ví dụ `AGENTS.md` cho chỉ dẫn
  AI, `CONTRIBUTING.md` cho quy trình đóng góp, hoặc `docs/security.md`
  nếu cần tạo mới cho quy tắc an toàn. Trong README gốc, ở mục 3
  (Cách sử dụng) chỉ được giữ tối đa 1 dòng cảnh báo ngắn kèm link tới
  file quy tắc đó, ví dụ: `Trước khi commit, xem quy tắc an toàn tại
  [docs/security.md](docs/security.md).`
- Phần pipeline chi tiết: chuyển vào `docs/pipeline.md` và
  `docs/architecture.md`. Trong README gốc, ở mục 1 (Làm gì) chỉ được
  giữ 1 dòng luồng tổng thể, ví dụ `CV thật -> Che -> Trich -> Cham
  voi JD -> Giao dien`, kèm link tới `docs/pipeline.md`.
- Nếu một phần thừa không có file đích rõ ràng, AI KHÔNG tự tạo file
  đích mới một cách tùy tiện. AI ghi phần đó vào bảng đối chiếu ở Gói 0
  và đánh dấu `TODO (can Dao quyet dich)`, rồi làm tiếp phần khác.

Ngôn ngữ ĐÃ CHỐT: Song ngữ Anh-Việt, như README gốc hiện tại. Mỗi mục
trong 3 mục đều viết song ngữ, tiếng Anh trước rồi tiếng Việt sau, cùng
một nội dung, không tách thành 6 mục. Không được viết chỉ tiếng Anh
hoặc chỉ tiếng Việt, và không được để bản tiếng Anh và bản tiếng Việt
lệch nội dung nhau.

### 4. Thứ tự làm việc

#### Gói 0 — Kiểm kê và bảng đối chiếu
- Liệt kê toàn bộ thư mục trong repo, kèm số file và số thư mục con
  trực tiếp, và README hiện tại của thư mục đó có hay không, đang trả
  lời mấy câu hỏi, đang chứa thêm mục gì ngoài 3 câu hỏi.
- Tạo file `docs/reorg/README-MAPPING.md` trong branch của bạn, với 1
  dòng cho MỖI thư mục, ghi rõ: Thư mục -> Có README chưa -> Hành động
  (tao-moi | viet-lai-theo-3-cau-hoi | giu-nguyen | khong-tao-vi-duoi-nguong |
  tao-readme-an-toan-cho-thu-muc-nhay-cam | readme-nhay-cam-chi-local-vi-gitignore)
  và phần thừa chuyển đi đâu.
- Không được để thư mục nào trong phạm vi mà không có dòng trong bảng này.

#### Gói 1 — Viết lại README gốc trước
- Viết lại `README.md` ở đầu repo theo đúng 3 mục ở mục 1, theo đúng
  thứ tự đó, không thêm mục thứ 4.
- Mục 1 chỉ nói dự án làm gì ở mức tổng thể, không đi sâu vào module con.
- Mục 2 chỉ liệt kê file và thư mục con trực tiếp, mỗi cái 1 dòng + link.
- Mục 3 chỉ ghi lệnh chạy nhanh nhất ở mức toàn dự án, điều kiện cần có,
  và 1 dòng cảnh báo an toàn kèm link, không ghi toàn bộ quy tắc an toàn.
- Giữ lại thông tin đúng về dự án, không bịa lệnh chạy mới, không đổi
  tên module, không đổi luồng pipeline tổng thể.

#### Gói 2 — Viết README cho từng thư mục con, từ trên xuống dưới
- Làm theo thứ tự từ thư mục cha xuống thư mục con, để README cha không
  phải sửa lại vì README con thay đổi sau.
- Mỗi README con cũng chỉ có đúng 3 mục, trả lời 3 câu hỏi đó nhưng ở
  phạm vi của chính thư mục con đó.
- README con không được giải thích chi tiết chức năng của thư mục con
  khác, và không được giải thích lại toàn bộ dự án. Nếu cần nhắc tới
  thư mục khác thì chỉ 1 dòng + link.
- Khi viết xong README con, quay lại kiểm tra README cha: nếu README cha
  đang mô tả sâu hơn 1 dòng về thư mục con đó thì rút gọn README cha
  lại thành 1 dòng + link.

#### Gói 3 — Kiểm tra chéo và PR
- Kiểm tra chéo 3 điều, bằng cách đọc lại toàn bộ README đã sửa:
  a) Mỗi README có đúng 3 mục, đúng thứ tự, không có mục thứ 4.
  b) Không có README cha nào mô tả sâu hơn 1 dòng về thư mục con.
  c) Mọi link trong mục 2 đều trỏ tới file hoặc thư mục đang tồn tại.
- Mở 1 PR về main, mô tả PR phải có: bảng đối chiếu, danh sách README
  đã tạo mới, đã viết lại, đã giữ nguyên, danh sách phần thừa đã chuyển
  đi đâu, và danh sách TODO cần Đạo quyết (chỉ còn phần thừa nào chưa
  có đích chuyển rõ ràng, không còn TODO về ngưỡng hay ngôn ngữ vì Đạo
  đã chốt).
- Không merge, không deploy, không sửa code, không commit CV thật hay
  bí mật.

### 5. Tiêu chí chấp nhận

- [ ] README gốc và mọi README trong phạm vi đều chỉ có đúng 3 mục,
      đúng thứ tự: Làm gì, Chứa gì, Cách sử dụng.
- [ ] Không có README cha nào đi sâu vào chức năng của thư mục con khác
      quá 1 dòng mô tả + link.
- [ ] Mọi thư mục trong phạm vi và vượt ngưỡng đều có README, mọi thư
      mục dưới ngưỡng đều có lý do ghi trong bảng đối chiếu, và mọi
      thư mục nhạy cảm đều có README an toàn, không chứa dữ liệu thật.
- [ ] Mọi README đều song ngữ Anh-Việt, cùng nội dung, không lệch nhau.
- [ ] Mọi phần thừa trong README cũ đều có đích chuyển rõ ràng, hoặc
      đã đánh dấu TODO cho Đạo, không có thông tin nào bị xóa lặng lẽ.
- [ ] Mọi link trong mục Chứa gì đều trỏ tới file hoặc thư mục đang tồn tại.
- [ ] PR mô tả đủ: đã tạo gì, đã viết lại gì, đã chuyển phần thừa đi đâu,
      còn TODO gì cho Đạo.

## PROMPT — KẾT THÚC Ở ĐÂY

---

## Ghi chú cho Đạo (không đưa phần này cho AI implement nếu không cần)

- Prompt này đã chốt theo 5 quyết định của Đạo ngày 2026-10-29, xem
  đầu file. AI không còn phải hỏi lại 5 điểm đó nữa.
- Điểm cần Đạo lưu ý riêng ở câu 5: Đạo chọn VẪN TẠO README trong thư
  mục nhạy cảm. Prompt đã xử lý điểm này bằng cách bắt README nhạy cảm
  chỉ mô tả chung, không liệt kê file thật, và nếu thư mục đó bị
  `.gitignore` chặn thì README đó chỉ tồn tại local, AI không được
  force-add vào PR.
