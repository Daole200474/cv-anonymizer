# Phương pháp trích xuất chuẩn cho AI implement — bước Extract
- Trang thai: accepted
- Ngay: 2026-10-29
- Doi tuong doc: AI implement
- Pham vi: File nay la prompt/phuong phap extract. File nay KHONG noi ve anonymize, scoring hay UI.
- File lien quan: [Extract module](../modules/extract.md), [Schema sample](../../src/extract/extracted_cv_sample.json)

*Tài liệu tự chứa, đưa nguyên văn cho AI implement bước trích xuất.
Phạm vi duy nhất: bước Extract. Không sửa bước Anonymize, không làm Scoring,
không làm UI, không đổi schema nếu chưa có quyết định của Đạo.
Ngày viết: 2026-10-28. Schema chuẩn dùng ở đây là schema v1.0 trong file
`extracted_cv_sample_v1.json` (PR #32, bản đã sửa) và trong tài liệu prompt
`prompt-trich-xuat-cv.md` ngày 2026-10-24.*

## 0. Kết luận trước: dùng phương pháp nào

**Phương pháp được chọn: Layout-first + trích theo từng section bằng LLM +
trích bù lần 2 + kiểm tra bằng luật.**

Nói một câu: đừng đưa cả CV lộn xộn cho LLM rồi hy vọng nó tự hiểu.
Phải sắp xếp lại CV theo đúng thứ tự mắt người đọc trước, tách nó thành
từng section sạch, rồi mới cho LLM trích từng section một, field nào còn
trống thì hỏi lại riêng field đó, cuối cùng kiểm tra bằng luật trước khi
trả JSON.

Tại sao không chọn các phương pháp khác:

- Đổ text phẳng bằng `pdftotext` rồi cho LLM trích cả CV một lần: đơn giản
  nhất, nhưng là baseline để so sánh, không phải phương pháp chính. CV
  2-3 cột và sidebar bị trộn dòng, kỹ năng chui vào mô tả công việc, nên
  thiếu field là chuyện đương nhiên.
- Fine-tune LayoutLM / LayoutLMv3: mạnh về lý thuyết, nhưng cần gán nhãn
  từng từ kèm tọa độ cho hàng trăm CV. Với chỉ 15 CV mẫu hiện tại thì
  không đủ dữ liệu, chỉ nhắc tới trong luận văn như hướng phát triển.
- Chỉ dùng mô hình vision, render CV thành ảnh rồi đọc: tốt cho CV scan
  và infographic, nhưng hay bịa số liệu và ngày tháng, tốn chi phí.
  Chỉ dùng làm fallback cho file scan, không dùng làm chính.
- Bê nguyên SmartResume của Alibaba về: nó đúng pipeline layout + LLM,
  dùng được làm baseline so sánh, nhưng schema của nó khác schema v1.0
  của luận văn, và nó nặng (cần RAM từ 8GB, tải model). Không bê nguyên
  schema của nó về thay schema luận văn.

## 1. Ví dụ trước: cùng một CV, hai cách đọc cho hai kết quả khác nhau

CV mẫu: 2 cột. Cột trái hẹp là sidebar: Kỹ năng, Ngôn ngữ. Cột phải rộng
là cột chính: Kinh nghiệm, Học vấn.

Cách đọc phẳng, sai:

```
Python, Công ty A 2022, SQL, Backend Developer, Tiếng Anh, Đại học B...
```

LLM nhìn chuỗi này sẽ khó biết `SQL` là kỹ năng hay là mô tả công việc,
`Tiếng Anh` là ngôn ngữ hay là tên dự án. Kết quả: thiếu kỹ năng, sai
mô tả, hoặc gộp nhầm hai công việc lại.

Cách đọc theo layout, đúng:

```
[Section: skills | region: sidebar]
Python, SQL

[Section: work_experience | region: main]
Công ty A, Backend Developer, 2022 - 2024
- Xây API đơn hàng

[Section: education | region: main]
Đại học B, Công nghệ Thông tin, 2019 - 2023
```

Lúc này mỗi section đã sạch, LLM chỉ cần trích đúng section đó, không
còn phải đoán `SQL` thuộc về đâu nữa. Toàn bộ pipeline dưới đây chỉ để
tạo ra được dạng text sạch này một cách tự động, rồi mới trích.

Ví dụ JSON đầu ra cho một công việc, đúng schema v1.0:

```json
{
  "schema_version": "1.0",
  "document_id": "cv-01",
  "work_experience": [
    {
      "id": "exp-1",
      "company": "Công ty A",
      "role": "Backend Developer",
      "start_date": "2022-03",
      "end_date": "2024-06",
      "is_current": false,
      "date_granularity": "month",
      "projects": []
    }
  ],
  "uncertain_fields": []
}
```

Quy tắc vàng trong ví dụ này: ngày tháng chỉ một kiểu `YYYY-MM`,
đang làm thì `end_date: null` và `is_current: true`, không bao giờ dùng
chuỗi `"Present"` hay `"Hiện tại"`.

## 2. Đầu vào, đầu ra, và điều cấm

Đầu vào:

- 15 CV mẫu tổng hợp, `cv-01` đến `cv-15` (10 PDF, 5 DOCX). Đây là CV giả,
  không phải CV thật của công ty.
- Bước 0 bắt buộc: chạy bước Anonymize có sẵn lên 15 CV này để tạo ra
  15 CV đã che thật sự, rồi mới trích xuất trên bản đã che. Trích trên
  bản chưa che thì kết quả không chứng minh được gì cho pipeline
  anonymize -> extract của luận văn.
- Không dùng CV thật của công ty ở bước này, dưới mọi hình thức.

Đầu ra cho mỗi CV:

- Một file JSON đúng schema v1.0, `schema_version: "1.0"`, có
  `document_id`, `extraction_metadata`, `contact`, `skills`,
  `work_experience`, `personal_projects`, `education`, `certifications`,
  `awards`, `activities`, `uncertain_fields`.
- Một báo cáo so sánh: baseline so với phương pháp mới, trên cùng 15 CV,
  tính riêng tỷ lệ thiếu theo từng field, tỷ lệ JSON parse được, tỷ lệ
  ngày tháng đúng định dạng.

Điều cấm, AI implement không được tự quyết:

- Không đổi schema, không thêm field, không đổi tên field. Schema có
  mâu thuẫn thì dừng lại và hỏi Đạo, không tự sửa.
- Không merge PR. Chỉ tạo branch và PR, Đạo là người merge.
- Không commit CV thật, file output chứa thông tin thật, file mapping,
  API key, token, file `.env` vào git. Key chỉ đọc từ biến môi trường.
- Không dùng file thật để test, kể cả test nhanh.

## 3. Pipeline chi tiết, làm theo đúng thứ tự

### Bước 0: Input router

Phân loại file trước khi xử lý. PDF có text thì đi đường native.
PDF ít chữ, chữ rác nhiều, hoặc file ảnh thì đi đường OCR và đánh dấu
là cần review tay, không được tự ý đoán rồi trả JSON như bình thường.
DOCX thì đọc paragraph và bảng bằng `python-docx`, không áp logic ngắt
trang của PDF cho DOCX.

### Bước 1: Lấy text kèm layout, không vứt tọa độ

Dùng PyMuPDF. Với mỗi trang, lấy từng từ kèm `page`, `bbox`
`(x0, y0, x1, y1)`, `font_size`, có in đậm hay không. Mọi block sau này
phải mang theo 4 thông tin này tới cuối pipeline. Đây là điểm khác biệt
lớn nhất so với baseline `pdftotext`, và là cơ sở để luận văn chứng minh
đóng góp về đa layout.

### Bước 2: Loại header và footer lặp lại

Với CV từ 2 trang trở lên, so sánh dải trên và dải dưới của các trang.
Block nào có nội dung giống nhau, ở cùng vị trí, xuất hiện trên từ 50%
số trang trở lên thì loại khỏi luồng chính trước khi chia section.
Ngoại lệ: trang 1 chứa tên và liên hệ ở đầu trang là nội dung thật,
không phải header, không được loại.

### Bước 3: Khôi phục thứ tự đọc theo từng trang, từng vùng

Đây là bước quan trọng nhất, làm sai thì các bước sau không cứu được.

- Phát hiện layout theo từng trang, không giả định cả CV cùng một số cột.
  Một CV có thể đầu 1 cột, giữa 2 cột, cuối 3 cột.
- Dùng Recursive XY-Cut trên bbox của trang để tách vùng. Nếu XY-Cut
  không tách được một vùng khó, fallback là chiếu block lên trục X tìm
  khe trống, rồi gán block vào cột bằng K-Means trên tọa độ X.
- Gán nhãn vùng cho mỗi block: `sidebar` hoặc `main`. Sidebar đọc thành
  một luồng độc lập, không xen kẽ vào cột chính.
- Thứ tự đọc trong một vùng: block full-width như tiêu đề đọc trước,
  sau đó các cột từ trái sang phải, trong mỗi cột đọc từ trên xuống
  dưới. Các block có y chênh dưới 3-5pt coi như cùng dòng, sắp theo x.
- Mở rộng từ bài báo về phát hiện số cột: bài báo gốc chỉ làm 1-2 cột,
  luận văn này mở rộng lên 3 cột, sidebar, bảng và CV 2 trang. Đây là
  điểm mới cần nêu rõ trong báo cáo, không được giấu đi.

Nếu một layout cụ thể làm XY-Cut thất bại hoàn toàn, AI ghi lại trường
hợp đó vào báo cáo, không được âm thầm đổi toàn bộ pipeline sang một
thư viện nặng như Docling. Docling hoặc MinerU chỉ dùng làm baseline
so sánh trên 3 CV khó, không phải phương pháp chính.

### Bước 4: Tách bảng, giữ nguyên hàng và cột

Bảng có kẻ khung thì tách theo đường kẻ. Bảng không kẻ thì tách theo
vị trí x thẳng hàng, và chỉ chạy trên vùng trông giống bảng, tránh nhầm
2 cột văn bản thành bảng. Mỗi hàng phải đủ số cột như header, hàng thiếu
hoặc thừa ô thì đánh dấu confidence thấp, không đoán gán ô.

Bảng bị cắt qua trang thì nối lại nếu cùng số cột và header giống nhau
hoặc trang sau không có tiêu đề mới. Header lặp ở trang sau thì chỉ
giữ một lần.

Bảng sau khi tách thì đưa cho LLM dưới dạng khối bảng, không bẹp thành
một dòng chữ dài.

### Bước 5: Chia section, chuẩn hóa tiêu đề song ngữ

Nhận diện tiêu đề bằng 2 lượt:

- Lượt 1: khớp từ điển song ngữ, sau khi viết thường và bỏ dấu tiếng
  Việt để tăng recall.
- Lượt 2: heuristic cho tiêu đề không có trong từ điển: dòng ngắn dưới
  6 từ, viết hoa toàn bộ hoặc Title Case, cỡ chữ lớn hơn hoặc đậm hơn
  xung quanh, đứng một mình một dòng.

Từ điển chuẩn hóa tối thiểu phải có:

- `experience`: experience, work experience, work history, employment,
  professional experience, kinh nghiệm, kinh nghiệm làm việc, quá trình
  công tác
- `education`: education, academic background, học vấn, học tập, trình
  độ học vấn
- `skills`: skills, technical skills, kỹ năng, chuyên môn
- `projects`: projects, personal projects, dự án, dự án cá nhân
- `certifications`: certifications, certificates, chứng chỉ
- `summary`: summary, profile, objective, mục tiêu, giới thiệu
- `contact`: contact, liên hệ, thông tin liên hệ
- `awards`: awards, achievements, giải thưởng, thành tích
- `activities`: activities, hoạt động

Mọi bước sau chỉ làm việc với tên section chuẩn, không quan tâm CV gốc
ghi tiêu đề gì. Section lồng nhau thì phân cấp theo cỡ chữ: cỡ lớn nhất
là section, cỡ nhỏ hơn nhưng vẫn nổi bật là sub-section như từng công
ty hoặc từng dự án.

Section bị cắt qua trang thì nối tiếp: duy trì biến `current_section`
khi duyệt các trang. Trang mới không mở đầu bằng tiêu đề thì toàn bộ
nội dung đầu trang thuộc về section của trang trước.

### Bước 6: Gộp block rời rạc thành đơn vị hoàn chỉnh

- Bullet bị tách dòng: dòng không bắt đầu bằng ký tự bullet nhưng thụt
  lề sâu hơn bullet gần nhất thì gộp vào bullet trước đó.
- Label-value: block kết thúc bằng `:` hoặc khớp từ điển label như
  công ty, vị trí, email thì value là block kề tiếp theo thứ tự đọc,
  cùng dòng bên phải hoặc dòng ngay dưới. Không tìm được value gần thì
  để trống và ghi confidence thấp, không gán bừa block xa.
- Timeline: ngày tháng và mô tả cùng hàng ngang, vùng y overlap nhau,
  ngày ở bên trái, mô tả ở bên phải thì ghép thành một cặp.

### Bước 7: Trích theo từng section bằng LLM

Đây là bước duy nhất dùng LLM, và phải hỏi theo từng section, không
hỏi cả CV một lần.

- Một lần gọi LLM chỉ trích một section, ví dụ chỉ trích
  `work_experience`, hoặc chỉ trích `skills`.
- Prompt gồm 5 khối đã có trong `prompt-trich-xuat-cv.md`: vai trò,
  input là text của section đó đã sắp xếp theo layout, schema output
  v1.0, 11 quy tắc chi tiết, ví dụ rút gọn và checklist tự kiểm tra.
- Cấu hình LLM: đọc từ biến môi trường `LLM_BASE_URL`, `LLM_API_KEY`,
  `LLM_MODEL`, tương thích OpenAI API để đổi model mà không đổi code.
  Nhiệt độ bằng 0 để kết quả ổn định. Không hard-code key, không ghi
  key vào code hay git. Chưa có key thì dừng lại và hỏi Đạo, không dùng
  key giả, không tự chuyển sang train model local nặng trên máy yếu.
- Nội dung field giữ nguyên ngôn ngữ gốc, gắn nhãn `lang` là `vi`
  hoặc `en` cho từng đoạn text tự do. Chỉ chuẩn hóa tiêu đề section,
  không dịch nội dung field.

Quy tắc riêng cho file đã che, bắt buộc đưa vào prompt:

- Mọi chuỗi trong ngoặc vuông như `[FULL_NAME]`, `[+84_PHONE]`,
  `[EMAIL]`, `[ORGANIZATION_1]`, `[SCHOOL]` đều là placeholder, không
  phải dữ liệu thật.
- Giữ nguyên chuỗi placeholder đó làm giá trị field, không bịa tên thật,
  không bịa email thật, không bịa số điện thoại thật.
- Placeholder được tính là giá trị hợp lệ, không phải là thiếu. Chỉ ghi
  vào `uncertain_fields` khi placeholder đó ảnh hưởng tới việc chấm điểm
  với JD, kèm confidence thấp và ghi rõ lý do.
- Chế độ che mù, tức che cả trường và công ty để test độ sạch, thì
  việc thiếu trường và công ty là đúng thiết kế, không phải lỗi trích
  xuất. Báo cáo phải phân biệt rõ chế độ che mù và chế độ giữ trường và
  công ty để chấm điểm.

### Bước 8: Trích bù lần 2 cho field còn trống

Sau lần trích đầu tiên, liệt kê các field còn `null` trong khi section
đó có text liên quan, ví dụ section Kinh nghiệm có công việc nhưng
thiếu ngày kết thúc, hoặc section Kỹ năng có text nhưng danh sách trống.

Gọi LLM lần 2, chỉ hỏi đúng những field đó, kèm theo text gốc của
section đó. Gộp kết quả lần 2 vào kết quả lần 1. Field nào sau lần 2 vẫn
trống thì để `null` và ghi vào `uncertain_fields`, không bịa.

Đây là bước sửa lỗi thiếu thông tin rẻ nhất, và là bước mà phương pháp
hỏi cả CV một lần không có.

### Bước 9: Kiểm tra bằng luật và gộp qua trang

Trước khi trả JSON, chạy kiểm tra tự động, field nào vi phạm thì sửa
bằng luật hoặc đưa vào `uncertain_fields`, không im lặng bỏ qua:

- JSON parse được, không thừa hoặc thiếu dấu ngoặc.
- Mọi ngày tháng đúng `YYYY-MM`, hoặc `YYYY` kèm
  `date_granularity: "year"`. Không có chuỗi `"Present"`, `"Hiện tại"`.
- Công việc đang làm phải có `end_date: null` và `is_current: true`.
- `null` nghĩa là không tìm thấy hoặc không chắc chắn, `[]` nghĩa là
  CV chắc chắn không có mục này. Không dùng lẫn lộn hai khái niệm này.
- Không có text bị cắt cụt bằng dấu `...`.
- ID ổn định: kinh nghiệm `exp-1`, `exp-2`, dự án `exp-1-proj-1`,
  dự án cá nhân `pproj-1`.
- GPA và điểm thi dạng `{value, scale}`, không phải chuỗi `"3.3/4.0"`.
- Trường suy luận như `target_role` phải gắn `inferred: true` kèm
  confidence và lý do, `total_years_experience` phải gắn `derived: true`
  và tính từ `work_experience`.
- Trình độ ngoại ngữ: có bằng chứng như TOEIC 750 thì quy về thang
  chuẩn kèm `evidence`, không có bằng chứng thì giữ nguyên chữ trong CV
  và ghi `scale: "self-reported"`, không tự bịa trình độ B2.
- Công việc hoặc dự án bị cắt qua trang thì gộp thành một mục, không
  tạo thành hai mục trùng nhau.

## 4. Đánh giá: làm sao biết phương pháp này tốt hơn

Chạy cùng 15 CV trên 2 bản và báo cáo cạnh nhau, không chỉ báo cáo
bản mới:

- Bản baseline: text phẳng từ PyMuPDF cộng một prompt trích cả CV.
- Bản mới: pipeline ở mục 3.

Đo:

- Giai đoạn 1, dùng ground truth hiện có: F1 cho 5 field đã gán nhãn là
  tên, chức danh, email, phone và section.
- Giai đoạn 1 bổ sung, kiểm tra tay trên 3 CV khó nhất, một CV 2 cột,
  một CV sidebar, một CV có bảng: đếm riêng tỷ lệ thiếu theo từng field
  như kỹ năng, kinh nghiệm, học vấn, dự án, chứng chỉ.
- Giai đoạn 2, khi có thời gian: mở rộng ground truth lên đủ schema
  v1.0 rồi đo F1 theo từng field cho cả 15 CV.
- Luôn báo cáo thêm: tỷ lệ JSON parse được phải là 15/15, tỷ lệ ngày
  tháng đúng định dạng phải là 100%, thời gian chạy trung bình mỗi CV,
  và danh sách các CV còn lỗi kèm lý do.

Không được báo cáo kiểu chung chung là độ chính xác 100% khi chưa có
tập ground truth đầy đủ. Con số nào chưa đo được thì ghi rõ là chưa đo,
không tự suy ra.

## 5. Cấu trúc code gợi ý

Giữ module nhỏ, mỗi module một nhiệm vụ, để dễ test từng bước:

- `input_router.py`: phân loại file
- `text_extract.py`: lấy text kèm bbox và font
- `header_footer.py`: loại header và footer lặp
- `layout_order.py`: XY-Cut, gán vùng sidebar và main, sắp xếp thứ tự đọc
- `section_detect.py`: tiêu đề và chuẩn hóa song ngữ
- `table_extract.py`: bảng và nối bảng qua trang
- `crosspage.py`: nối section và bullet qua trang
- `refine.py`: gộp bullet, label-value, timeline
- `llm_extract.py`: gọi LLM theo từng section, trích bù lần 2
- `validate.py`: kiểm tra schema, ngày tháng, null và placeholder
- `evaluate.py`: so sánh với ground truth và baseline

Mỗi module đều phải có test nhỏ chạy được trên ít nhất một CV mẫu,
không chỉ test trên toàn bộ tập rồi mới biết lỗi ở đâu.

## 6. Điều kiện dừng, AI implement phải dừng và hỏi Đạo khi

- Chưa có API key hoặc model cho LLM.
- Schema v1.0 mâu thuẫn với dữ liệu thực tế trong CV mẫu.
- Sau 2 vòng sửa mà tỷ lệ thiếu không giảm so với baseline.
- Phát hiện nguy cơ rò rỉ dữ liệu thật, ví dụ test nhầm CV thật.
- Cần đổi phương pháp chính sang Docling, MinerU hoặc fine-tune model.

Trong các trường hợp này, AI ghi rõ vấn đề và phương án đề xuất vào
báo cáo, không tự quyết đổi phương pháp rồi mới báo cáo sau.

## 7. Bàn giao

- Code trong repo, trên branch riêng, ví dụ `extract/layout-first-llm`,
  tạo PR về main, không merge.
- Kèm theo: hướng dẫn chạy bằng một lệnh, ví dụ chạy trên một CV mẫu
  và trên cả 15 CV, file `.env.example` chỉ chứa tên biến, không chứa
  key thật.
- Kèm theo: báo cáo so sánh baseline và bản mới, danh sách CV còn lỗi,
  và danh sách các quyết định mà AI đã tự gặp nhưng chưa dám quyết,
  để Đạo quyết trước khi merge.
