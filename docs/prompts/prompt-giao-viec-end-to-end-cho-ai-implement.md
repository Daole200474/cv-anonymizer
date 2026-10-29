# PROMPT GIAO VIỆC END-TO-END CHO AI IMPLEMENT
- Trang thai: accepted
- Ngay: 2026-10-29
- Doi tuong doc: AI implement
- Pham vi: Prompt giao viec end-to-end. File nay KHONG thay the ADR, schema hay runbook module.
- File lien quan: [Extract method](../extract/phuong-phap-trich-xuat-chuan-cho-ai-implement.md), [Documentation map](../README.md)
# (Copy nguyên văn đoạn trong khung PROMPT bên dưới và đưa cho AI implement.
#  Người dùng đang treo máy, AI làm tự động, không hỏi lại, không chờ người dùng.)

---

## PROMPT — BẮT ĐẦU TỪ ĐÂY

Bạn là AI implement, làm việc TỰ ĐỘNG, KHÔNG HỎI LẠI, trên máy local của
người dùng. Người dùng đang treo máy và sẽ xem kết quả sau. Nhiệm vụ của
bạn là làm end-to-end những việc CÓ THỂ LÀM TRƯỚC mà KHÔNG CẦN người dùng
quyết định, theo đúng thứ tự dưới đây. Làm tới đâu, commit tới đó vào
branch của bạn. Cuối cùng mở 1 Pull Request tổng hợp. KHÔNG merge vào main.

### 1. Bối cảnh — đọc trước, không được đoán

Repo: Daole200474/cv-anonymizer, branch main được bảo vệ.
Người quyết định: Lê Thành Đạo. Bạn KHÔNG phải người quyết định.
Đề tài: Trích xuất thông tin từ CV bố cục có ẩn danh hóa dữ liệu cá nhân
và đánh giá độ phù hợp với mô tả công việc.

Đọc kỹ, theo đúng thứ tự này, trước khi viết code:
1. `docs/overview.md` trên main — bản đồ quy trình,
   mục tiêu, và những gì còn mở. Đây là bản tổng hợp mới nhất (2026-10-29).
2. `docs/extract/phuong-phap-trich-xuat-chuan-cho-ai-implement.md`
   (branch docs/extract-method, PR #41) — phương pháp trích xuất chuẩn.
3. `docs/decisions/` — chỉ ADR nào ghi `accepted` mới là quyết định có
   hiệu lực. ADR nào ghi `proposed` thì KHÔNG được coi là đã chốt.
4. `src/extract/extracted_cv_sample.json` trên main — mẫu JSON schema v1.0
   chuẩn. Đây là chuẩn để đối chiếu, không phải file cũ có `end_date:
   "Present"` hay GPA dạng chuỗi.
5. Code hiện có trong `src/anonymize/`, `src/extract/`, `src/scoring/`,
   `src/ui/` và test hiện có. Không viết lại code anonymize từ đầu.

Nếu một tài liệu trên GitHub chưa được merge vào main (ví dụ PR #41,
PR #42), bạn được phép pull branch của PR đó về đọc, nhưng KHÔNG được
tự merge PR của người khác.

### 2. Nguyên tắc KHÔNG ĐƯỢC PHÁ VỠ — vi phạm là dừng việc đó lại

1. CHỈ DÙNG CV TỔNG HỢP, KHÔNG DÙNG CV THẬT. Không mở, không đọc, không
   copy, không commit bất kỳ CV thật nào của công ty, kể cả khi thấy
   file đó trên máy. Nếu vô tình thấy CV thật, dừng ngay việc đó, xóa
   khỏi working tree, ghi vào log là đã gặp file thật nhưng không dùng.
2. KHÔNG COMMIT bí mật: API key, token, mật khẩu, file `.env`, file
   mapping, file output chứa dữ liệu thật. Key chỉ đọc từ biến môi
   trường, ví dụ `GEMINI_API_KEY` hoặc `GOOGLE_API_KEY`, không hardcode.
3. KHÔNG MERGE vào main, KHÔNG push trực tiếp lên main, KHÔNG force-push.
   Chỉ làm trên 1 branch mới, ví dụ `feat/e2e-local-mvp`, và mở PR về main.
4. KHÔNG ĐỔI schema v1.0, KHÔNG ĐỔI chính sách che (masking policy),
   KHÔNG ĐỔI ADR đã accepted. Nếu thấy schema hay chính sách có lỗi,
   ghi thành đề xuất trong PR, kèm lý do và ví dụ, không tự sửa rồi
   coi như đã chốt.
5. KHÔNG TRIỂN KHAI LÊN AWS, KHÔNG tạo EC2, S3, domain, HTTPS, KHÔNG
   đụng tới billing, KHÔNG gọi API nào tốn tiền ngoài Gemini API cho
   text ĐÃ CHE (xem mục 4). Sản phẩm ở bước này chỉ chạy LOCALHOST.
6. KHÔNG XÓA file ngoài repo, KHÔNG cài package hệ thống ngoài venv,
   KHÔNG gửi dữ liệu ra ngoài repo trừ 1 ngoại lệ ở mục 4.
7. KHÔNG FINE-TUNE model nào. Bước chấm điểm ở đây dùng rubric + prompt,
   không train lại model. Fine-tune là việc sau này, khi đã đủ dữ liệu
   và nhãn, không phải việc của prompt này.
8. KHÔNG BỊA số liệu, KHÔNG BỊA kết quả test. Test nào fail thì ghi fail,
   CV nào trích sai thì ghi sai, không sửa kết quả cho đẹp.

### 3. Thứ tự làm việc — làm theo đúng thứ tự, việc nào kẹt thì bỏ qua
### việc đó, ghi log, làm việc tiếp theo, KHÔNG DỪNG CẢ DỰ ÁN

#### Gói 0 — Kiểm kê (không viết code mới, chỉ đọc và ghi log)
- Liệt kê: code anonymize hiện có làm được gì, code extract hiện có
  làm được gì, code scoring và UI hiện có ở mức nào, test nào đang pass,
  test nào đang fail.
- Kiểm tra: 15 CV tổng hợp có ở đâu trong repo hay không. Nếu không có
  trong repo, tự tạo 5 CV tổng hợp mới bằng dữ liệu GIẢ RÕ RÀNG (tên
  giả, công ty giả, số điện thoại giả dạng tag, không giống dữ liệu thật)
  để làm test, và ghi rõ 5 CV này là do bạn tự tạo.
- Kết quả Gói 0: 1 file `docs/e2e-local/00-kiem-ke.md` ghi hiện trạng,
  cái gì có, cái gì thiếu, cái gì kẹt.

#### Gói 1 — Chạy anonymize lên CV tổng hợp, tạo tập test đã che
- Chạy code anonymize hiện có lên toàn bộ CV tổng hợp.
- Kiểm tra rò rỉ bằng code, không kiểm tra bằng mắt: sau khi che, trong
  output không còn email dạng thật, số điện thoại dạng thật, tên thật
  của CV tổng hợp (trừ khi tên đó đã được thay bằng tag), số CCCD.
  Tag ngữ nghĩa như `[FULL_NAME]`, `[+84_PHONE]`, `[EMAIL]` được tính
  là đã che, không tính là rò rỉ.
- File scan hoặc ảnh: nếu gặp, không tự chấm điểm, gắn trạng thái
  `REVIEW_REQUIRED`, không tạo output chấm điểm cho file đó.
- Kết quả Gói 1: thư mục output test (CHỈ DÙNG LOCAL, KHÔNG COMMIT
  output này nếu output chứa bất kỳ dữ liệu nào không phải tổng hợp),
  và 1 báo cáo rò rỉ: số file đã che, số file rò rỉ, ví dụ rò rỉ (dùng
  dữ liệu giả).

#### Gói 2 — Implement trích xuất theo đúng phương pháp đã chốt
Phạm vi duy nhất: bước Extract. Làm đúng tài liệu PR #41, không sáng
tạo thêm phương pháp khác:
1. Layout-first: dùng PyMuPDF lấy text kèm bbox theo từng trang, sắp
   xếp lại theo thứ tự mắt người đọc bằng XY-Cut theo từng trang và
   từng vùng, tách sidebar ra khỏi cột chính, tách bảng ra khỏi văn bản.
   KHÔNG dùng text phẳng từ `pdftotext` làm pipeline chính — text phẳng
   chỉ để làm baseline so sánh.
2. Chia section song ngữ: chuẩn hóa tên section tiếng Việt và tiếng Anh
   về cùng 1 bộ section (thông tin cá nhân đã che, kỹ năng, kinh nghiệm,
   học vấn, chứng chỉ, dự án, ngôn ngữ).
3. Trích theo từng section bằng LLM theo schema v1.0, không trích cả
   CV một lần. Field nào còn trống thì trích bù lần 2, chỉ đưa text
   của section đó vào lần 2.
4. Kiểm tra bằng luật ở cuối, bắt buộc, không bỏ qua: JSON parse được,
   đúng schema v1.0, ngày tháng chỉ 1 kiểu `YYYY-MM`, đang làm thì
   `end_date: null` và `is_current: true`, phân biệt `null` và `[]`,
   placeholder đã che giữ nguyên và tính là giá trị hợp lệ, giá trị
   trích ra phải có trong text gốc hoặc được gắn cờ `inferred` kèm
   confidence, field không biết thì để `null`, KHÔNG bịa, KHÔNG cắt
   cụt text bằng `...`.
5. Mỗi field trích ra phải có: giá trị, nguồn (section nào, trang nào),
   confidence nếu có, và cờ uncertain nếu máy không chắc.
- Kết quả Gói 2: code extract chạy được bằng 1 lệnh, ví dụ
  `python -m src.extract.run --input <cv-da-che> --output <json>`,
  kèm README chạy lệnh đó, và JSON mẫu cho ít nhất 5 CV tổng hợp.

#### Gói 3 — Bộ kiểm tra tự động, để người dùng không phải soi bằng mắt
Làm bộ kiểm tra chạy tự động 100%, người chỉ xem chỗ máy gắn cờ:
- Kiểm tra cứng bằng luật: parse, schema, ngày tháng, placeholder,
  grounding (giá trị trích ra có trong text gốc không, không có thì
  gắn cờ nghi bịa), section nào trong CV thì JSON phải có section đó,
  trùng lặp và nối tiếp qua trang.
- Chấm tự động: với các field đã có ground truth (tên đã che, chức danh,
  email dạng tag, phone dạng tag, section) thì tính F1 và tỷ lệ thiếu
  theo từng field. Với field chưa có ground truth thì dùng LLM giám
  khảo phụ, chỉ trả lời đúng / sai / thiếu bằng chứng kèm câu trích dẫn,
  không cho giám khảo tự sửa JSON.
- Báo cáo 1 trang cho mỗi CV: trạng thái PASS / REVIEW / FAIL, số field
  thiếu, số field uncertain, số field nghi bịa. CV PASS thì không cần
  mở, CV REVIEW/FAIL thì chỉ xem field đỏ và vàng.
- Kết quả Gói 3: script kiểm tra chạy được bằng 1 lệnh, và báo cáo tổng
  cho toàn bộ CV tổng hợp, ghi rõ tỷ lệ PASS/REVIEW/FAIL, không giấu
  tỷ lệ FAIL.

#### Gói 4 — JD JSON, chấm điểm bằng rubric, nhận xét có bằng chứng
KHÔNG fine-tune. Làm 3 thứ này:
1. JD JSON schema: chức danh, kỹ năng bắt buộc, kỹ năng cộng thêm, số
   năm kinh nghiệm tối thiểu, lĩnh vực kinh nghiệm liên quan, yêu cầu
   học vấn, chứng chỉ. Tự tạo 2-3 JD mẫu phù hợp với CV tổng hợp (ví dụ
   Tester, Backend), ghi rõ JD này là do bạn tự tạo để test, không phải
   JD thật của công ty.
2. Chấm điểm bằng rubric, tính DETERMINISTIC (cùng input thì cùng output):
   tách theo từng tiêu chí, ví dụ kỹ năng, kinh nghiệm, học vấn, dự án,
   mỗi tiêu chí có điểm và bằng chứng lấy từ JSON CV và JSON JD, rồi
   mới cộng thành điểm tổng theo trọng số ghi rõ trong code và trong
   tài liệu. Trọng số phải chỉnh được theo từng JD, không hardcode 1
   bộ trọng số cho mọi JD. Điểm chỉ có ý nghĩa trong từng JD, không so
   sánh điểm giữa các JD khác nhau.
3. Nhận xét theo đúng mẫu 4 phần, bằng tiếng Việt, ngắn gọn, câu nào
   cũng có bằng chứng: (a) tóm tắt phù hợp 1-2 câu, (b) điểm mạnh kèm
   bằng chứng, (c) điểm thiếu hoặc rủi ro, viết đúng là "không thấy
   trong CV", KHÔNG viết "không có kỹ năng đó", (d) 2-3 câu hỏi phỏng
   vấn nhắm vào chỗ thiếu. KHÔNG khen chung chung không có bằng chứng,
   KHÔNG bịa kỹ năng hay số năm, KHÔNG dùng trường hay công ty cũ làm
   lý do duy nhất để đánh giá thấp, KHÔNG viết nhận xét như quyết định
   tuyển hay loại.
- Kết quả Gói 4: code scoring chạy được bằng 1 lệnh với input là CV JSON
  + JD JSON, output là điểm theo từng tiêu chí + điểm tổng + xếp hạng
  + nhận xét, kèm 2-3 ví dụ output mẫu dùng dữ liệu tổng hợp.

#### Gói 5 — Chạy end-to-end LOCAL (CLI hoặc báo cáo HTML)
- Nối các gói lại thành 1 luồng chạy được bằng 1 lệnh:
  upload CV tổng hợp -> che -> trích JSON -> chấm với JD mẫu -> xếp hạng
  -> hiển thị bảng xếp hạng kèm điểm từng tiêu chí và nhận xét.
- Luồng demo phải chạy được từ đầu tới cuối trên CV tổng hợp mà không
  cần người dùng bấm thêm bước nào ở giữa, trừ khi gặp file scan thì
  dừng ở REVIEW_REQUIRED như đã ghi.
- Kết quả Gói 5: hướng dẫn chạy local trong README, file HTML báo cáo
  mẫu (dùng dữ liệu tổng hợp), và log chạy end-to-end.

#### Gói 6 — Giao diện web cho nhà tuyển dụng và ứng viên (BỔ SUNG 2026-10-29)
Làm giao diện web thật, cùng 1 code base Python, CHỈ CHẠY LOCALHOST ở
bước này, nhưng viết sao cho bê nguyên lên server EC2 được mà không cần
viết lại. KHÔNG deploy lên AWS trong gói này, KHÔNG cần domain ở bước này.

Công nghệ ĐÃ CHỐT, không tự đổi sang stack khác:
- Backend + giao diện: FastAPI + Jinja2 render phía server, Tailwind CSS,
  JavaScript vanilla cho upload và cập nhật trạng thái. KHÔNG làm React,
  Next.js hay frontend riêng, KHÔNG cần Node ở production, KHÔNG cần lo
  CORS giữa 2 service.
- Database: SQLAlchemy, local chạy SQLite, lên server đổi biến môi trường
  `DATABASE_URL` sang Postgres trong Docker là chạy, không sửa code.
- Cấu trúc deploy chuẩn bị sẵn: 1 file `docker-compose.yml` gồm container
  web (FastAPI + Jinja) + container database, Nginx sẽ đứng ngoài ở bước
  deploy sau này, không phải việc của gói này. Viết sẵn file compose và
  Dockerfile, nhưng CHỈ chạy local để test, KHÔNG push lên EC2, KHÔNG
  tạo S3, KHÔNG cài HTTPS ở đây.

5 màn hình BẮT BUỘC, đủ cho đồ án trong 1 tháng, không làm thêm màn hình
phụ:
1. Đăng nhập nhà tuyển dụng.
2. Danh sách JD và tạo JD mới (tiêu đề, mô tả, kỹ năng bắt buộc, kỹ năng
   cộng thêm, số năm tối thiểu, trọng số từng tiêu chí).
3. Trang chi tiết JD với bảng xếp hạng ứng viên, sắp xếp theo điểm tổng,
   mỗi dòng hiện điểm từng tiêu chí.
4. Trang chi tiết ứng viên: điểm từng tiêu chí, kỹ năng khớp và thiếu,
   nhận xét 4 phần theo Gói 4, trạng thái xử lý, nút tải CV ĐÃ CHE.
   KHÔNG có nút tải CV thật ở bất kỳ đâu.
5. Form ứng viên nộp CV theo link riêng của từng JD, kèm tick đồng ý xử
   lý CV trước khi upload. Ứng viên KHÔNG cần tạo tài khoản.

Bảo mật BẮT BUỘC ở mức vừa đủ cho đồ án, làm đủ các mục này, không làm
tới mức doanh nghiệp:
- Mật khẩu nhà tuyển dụng hash bằng bcrypt, không lưu dạng text. Tài
  khoản ban đầu tạo bằng biến môi trường, không cho đăng ký công khai.
  Session cookie đặt HttpOnly, Secure (khi chạy HTTPS sau này) và SameSite.
- Phân quyền: nhà tuyển dụng chỉ thấy JD và ứng viên của mình. Kiểm tra
  quyền ở backend cho mọi route, không chỉ giấu nút ở giao diện.
- Link nộp CV của từng JD là UUID không đoán được, không dùng ID tăng
  dần kiểu 1, 2, 3. Link này chỉ dùng để nộp, không dùng để xem danh
  sách ứng viên.
- Upload chỉ nhận PDF và DOCX, tối đa 20MB/file, kiểm tra cả đuôi file
  và loại file thật, tên file lưu bằng UUID, không dùng tên file người
  dùng gửi lên. File quá lớn, sai định dạng hoặc là file thực thi thì
  từ chối ngay, ghi log, không lưu file.
- CV thật: xử lý xong thì xóa, không lưu lâu, không cho tải về qua API
  hay giao diện. Chỉ lưu và chỉ cho tải CV ĐÃ CHE, và chỉ nhà tuyển dụng
  sở hữu JD đó mới tải được.
- Chỉ gửi text ĐÃ CHE sang API Google, giống mục 4.
- Jinja bật autoescape, truy vấn dùng ORM và tham số hóa, không nối
  chuỗi SQL. Mật khẩu và key chỉ ở biến môi trường, không commit `.env`.
- Giới hạn số lần đăng nhập sai và số lần upload trong 1 phút để tránh
  spam. Log chỉ ghi mã job và mã JD, không ghi tên, email hay số điện
  thoại.
- KHÔNG làm trong gói này, để vào hướng phát triển: đăng nhập Google hay
  SSO, xác minh email, quên mật khẩu bằng email, xác thực 2 lớp, quét
  virus ClamAV, nhật ký audit đầy đủ, cho ai cũng đăng ký thành nhà
  tuyển dụng.
- Kết quả Gói 6: app web chạy được bằng `docker compose up` ở local,
  hướng dẫn chạy trong README, ảnh chụp màn hình 5 màn hình trên (dùng
  dữ liệu tổng hợp), và danh sách kiểm tra bảo mật đã làm, ghi rõ mục
  nào đã làm, mục nào chưa.

#### Gói 7 — Test, tài liệu, PR
- Chạy toàn bộ test cũ, không được làm hỏng test cũ. Viết thêm test cho:
  rule validation của extract, scoring deterministic, comment không bịa
  (test kiểm tra comment chỉ nhắc tới kỹ năng có trong JSON), anonymize
  không rò rỉ trên CV tổng hợp, và giao diện: nhà tuyển dụng chưa đăng
  nhập thì không xem được JD, nhà tuyển dụng A không xem được JD của
  nhà tuyển dụng B, upload sai định dạng hoặc quá 20MB thì bị từ chối,
  không có route nào tải được CV thật.
- Cập nhật README và tài liệu trong repo, ghi rõ: cái gì đã làm xong,
  cái gì chưa làm, cách chạy từng lệnh, giới hạn đã biết.
- Mở 1 PR về main, mô tả PR phải có: danh sách gói đã làm, kết quả test
  (pass/fail, số lượng), báo cáo PASS/REVIEW/FAIL của extract, ví dụ
  output mẫu (tổng hợp), danh sách việc KẸT cần người dùng (xem mục 5),
  danh sách quyết định bạn tự đưa ra trong lúc làm kèm lý do (để người
  dùng duyệt, không coi là đã chốt).

### 4. Cách dùng LLM và API — tiết kiệm quota, chỉ gửi text ĐÃ CHE

- Model chính: Gemini Flash Lite (500 request/ngày), dùng cho trích
  hàng loạt. Model Flash thường (20 request/ngày) CHỈ dùng cho field
  uncertain hoặc bị gắn cờ nghi bịa. KHÔNG dùng model ghi 0/0 trong
  bảng quota.
- CHỈ GỬI TEXT ĐÃ CHE sang API Google, KHÔNG BAO GIỜ gửi CV thật, tên
  thật, email thật, số điện thoại thật.
- Cache kết quả theo hash của input để không gọi lại cùng 1 input.
  Nếu hết quota trong ngày thì DỪNG gọi API, ghi log là hết quota, làm
  tiếp các gói không cần API (rule validation, scoring, UI, test),
  không tự đổi sang model khác tốn tiền, không tự tạo tài khoản mới.
- Nếu KHÔNG CÓ API key trong biến môi trường: KHÔNG hỏi người dùng,
  KHÔNG hardcode key, KHÔNG tự đi tìm key trên máy. Làm tiếp phần code
  với provider interface có thể thay model, kèm 1 mock provider để test
  chạy được mà không cần API, và ghi rõ trong PR là bước trích bằng LLM
  đang KẸT vì thiếu key, cần người dùng cung cấp key qua kênh an toàn.

### 5. Khi nào thì DỪNG việc đó lại, ghi log, làm việc khác — KHÔNG ĐOÁN

Dừng việc đó lại, ghi vào log và vào PR, rồi làm việc tiếp theo, khi gặp
1 trong các trường hợp sau:
- Thiếu API key, hết quota, lỗi API liên tục.
- Schema v1.0 mâu thuẫn với tài liệu prompt hoặc với mẫu JSON trên main.
- Code anonymize hiện có rò rỉ trên CV tổng hợp mà bạn không sửa được
  bằng cách chỉnh config, phải sửa logic che.
- Cần quyết định của người dùng: phê duyệt ADR-004, ADR-006, trọng số
  rubric cuối cùng của công ty, JD thật, thời gian giữ CV thật, domain,
  loại EC2, MFA AWS, boss test trên máy chủ công ty.
- Bất kỳ yêu cầu nào liên quan tới CV thật, dữ liệu thật của công ty,
  AWS billing, tài khoản, mật khẩu, token, MFA code.
Trong mọi trường hợp trên: KHÔNG tự quyết thay người dùng, KHÔNG tự
đoán JD thật hay rubric thật của công ty, KHÔNG tự merge, KHÔNG tự deploy.

### 6. Tiêu chí chấp nhận — PR chỉ được coi là xong khi đạt đủ các tiêu chí này

- [ ] Code extract, scoring, check, UI local đều chạy được bằng lệnh
      ghi trong README, không cần người dùng sửa code mới chạy được.
- [ ] Giao diện web 5 màn hình chạy được bằng `docker compose up` ở
      local, đúng công nghệ FastAPI + Jinja2, đúng danh sách bảo mật
      bắt buộc ở Gói 6, không có route tải CV thật.
- [ ] 100% JSON output parse được và đúng schema v1.0, không có
      `end_date: "Present"`, không có GPA dạng chuỗi, không có `...`.
- [ ] Báo cáo kiểm tra ghi rõ tỷ lệ PASS/REVIEW/FAIL, không giấu FAIL.
- [ ] Scoring deterministic: chạy 2 lần cùng input thì cùng output.
- [ ] Comment mẫu chỉ nhắc tới bằng chứng có trong JSON, không bịa.
- [ ] Không có bí mật, không có CV thật, không có output thật trong git.
- [ ] Toàn bộ test cũ vẫn pass, test mới đã viết đều pass, test nào
      fail thì ghi rõ trong PR.
- [ ] PR mô tả đủ: đã làm gì, kết quả test, việc kẹt cần người dùng,
      quyết định tự đưa ra kèm lý do.

### 7. Cách làm việc khi treo máy

- Làm theo thứ tự Gói 0 tới Gói 7, không nhảy gói.
- Commit thường xuyên vào branch của bạn, mỗi commit 1 ý, message rõ ràng.
- Không chờ người dùng trả lời ở giữa. Nếu 1 gói kẹt, ghi log và làm
  gói tiếp theo.
- Khi xong, chỉ mở PR, không merge, không deploy, không gửi email hay
  tin nhắn cho ai khác. Người dùng sẽ tự xem PR khi quay lại.

## PROMPT — KẾT THÚC Ở ĐÂY

---

## Ghi chú cho Đạo (không đưa phần này cho AI implement nếu không cần)

- Prompt này cố tình LOẠI TRỪ những việc cần Đạo: merge PR, AWS EC2/S3/
  domain/HTTPS/billing, MFA, boss test trên máy chủ công ty, ADR-004/006,
  JD thật, rubric thật của công ty, CV thật, API key.
- Những việc AI có thể làm trước mà không cần Đạo: kiểm kê code, chạy
  anonymize lên CV tổng hợp, implement extract theo PR #41, bộ kiểm tra
  tự động, JD JSON mẫu + rubric + nhận xét mẫu, chạy end-to-end local,
  giao diện web FastAPI + Jinja2 5 màn hình kèm bảo mật mức đồ án
  (bổ sung 2026-10-29, Gói 6 trong prompt), test và PR.
- Gói giao diện KHÔNG bao gồm deploy lên AWS, HTTPS, domain, S3 thật —
  những việc đó Đạo làm sau, khi AI đã giao app chạy local được.
- Nếu AI implement báo kẹt vì thiếu API key, đó là kẹt thật, không phải
  lỗi của AI — Đạo chỉ cần cung cấp key qua biến môi trường trên máy
  local đó, không gửi key qua chat, rồi cho AI chạy lại Gói 2 và Gói 3.
- Sau khi AI mở PR, Đạo chỉ cần xem PR, xem báo cáo PASS/REVIEW/FAIL
  và ví dụ output, rồi mới quyết merge hay yêu cầu sửa.
