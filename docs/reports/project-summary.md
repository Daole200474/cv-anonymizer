# Tổng hợp toàn bộ quy trình và mong muốn của dự án

*Tài liệu tổng hợp tới ngày 2026-10-29, viết cho Đạo và cho AI implement
đọc để nắm toàn bộ bức tranh trước khi làm tiếp. Tài liệu này chỉ tổng
hợp những gì đã chốt, đã làm, đang làm và còn mở. Những gì chưa chốt thì
ghi rõ là chưa chốt, không tự suy ra là đã chốt.
Repo: Daole200474/cv-anonymizer, branch main được bảo vệ, chỉ merge qua PR,
Đạo là người merge.*

## 0. Người làm và vai trò

- Người quyết định và làm chính: Lê Thành Đạo, sinh viên CNTT IUH FIT,
  khóa 2022-2027.
- Bạn cùng làm khóa luận: Ngô Văn Ninh.
- Giảng viên hướng dẫn: ThS. Nguyễn Ngọc Lễ.
- AI implement: một AI khác, viết code theo tài liệu. AI này (Muse) làm
  nghiên cứu, viết tài liệu, kiểm tra code và số liệu theo quyết định đã
  chốt, không tự đổi quyết định.
- Quy tắc chung: không commit CV thật, dữ liệu cá nhân thật, file mapping,
  API key, token hay file `.env` vào git. Không tự merge PR. Không tự
  bịa thông tin cá nhân hay chi tiết chưa có trong tài liệu.

## 1. Đề tài và mục tiêu cuối cùng

Tên tiếng Việt: Trích xuất thông tin từ CV bố cục có ẩn danh hóa dữ liệu
cá nhân và đánh giá độ phù hợp với mô tả công việc.
Tên tiếng Anh: Privacy-Preserving Information Extraction from Resumes
with Job Description Matching.

Mục tiêu cuối cùng, chốt ngày 2026-10-29, là một phần mềm chạy được thật,
người dùng truy cập được qua domain, không chỉ là code chạy trên máy cá
nhân:

- Nhà tuyển dụng đăng JD lên hệ thống.
- Ứng viên gửi CV vào JD đó.
- Hệ thống tự động che thông tin cá nhân trong CV, rồi trích xuất ra JSON,
  rồi chấm điểm so với JD, rồi xếp hạng ứng viên phù hợp cho nhà tuyển
  dụng xem.
- Nhà tuyển dụng chỉ thấy bản CV đã che và điểm số kèm giải thích, không
  thấy bản CV thật.

Đây là mở rộng so với boss test nội bộ trước đó. Boss test nội bộ vẫn
giữ nguyên vai trò riêng của nó, xem mục 6.

## 2. Pipeline tổng thể, theo đúng thứ tự

```
CV thật
  -> Che thông tin cá nhân (anonymize, chạy bằng luật, trên máy chủ)
  -> CV đã che
  -> Trích xuất ra JSON (extract, schema v1.0)
  -> Chấm điểm với JD (score, theo rubric)
  -> Xếp hạng ứng viên (rank)
  -> Giao diện cho nhà tuyển dụng xem (UI)
```

Fine-tune không nằm trong pipeline bắt buộc. Fine-tune là bước nâng cấp
sau này, xem mục 7. Nếu không kịp fine-tune thì hệ thống vẫn chạy được
bằng rubric và prompt, xem mục 8.

## 3. Bước che thông tin (anonymize) — đã có code, đang kiểm tra

Chính sách đã chốt:

- Che: họ tên đầy đủ, ngày sinh, số điện thoại, email, địa chỉ chi tiết,
  số CCCD/CMND, ảnh chân dung, link Facebook/LinkedIn cá nhân, tên người
  tham chiếu.
- Giữ lại để chấm điểm: trường học, ngành học, năm tốt nghiệp, GPA, tên
  công ty, chức danh, thời gian làm việc, mô tả công việc, kỹ năng,
  chứng chỉ, ngoại ngữ, mục tiêu nghề nghiệp, giải thưởng. Trong vùng
  giữ lại thì khái quát hóa tên dự án hoặc khách hàng cụ thể và giải
  thưởng quá đặc biệt.
- Kỹ thuật đã chọn theo ADR-005: dùng tag ngữ nghĩa, ví dụ `[FULL_NAME]`,
  `[+84_PHONE]`, `[EMAIL]`, `[ORGANIZATION_1]`, giữ nguyên tag làm giá
  trị, không bịa dữ liệu giả thay thế. Hệ quả cần nhớ: sau khi che thì
  text không còn email hay số điện thoại dạng thật nữa, nên regex bắt
  email và số điện thoại ở bước sau sẽ không khớp, phải xử lý tag riêng.

Trạng thái kiểm tra: QA vòng 1 ngày 2026-10-24 kết luận NOT PASS, vì code
mặc định che cả trường và công ty, mâu thuẫn với chính sách giữ trường
và công ty để chấm điểm. Vấn đề này gắn với ADR-006, vẫn còn mở, xem
mục 9.

## 4. Tài khoản AWS Free để chạy sản phẩm — đã tạo, đang dùng

Tài khoản AWS được tạo ngày 2026-10-27, sau khi đăng ký Azure for Students
không xác minh được trường IUH.

- Gói Free Plan, Basic Support, không bị tính phí khi ở trong điều khoản
  Free Tier.
- Ban đầu có 100 USD credit. Tới ngày 2026-10-29, sau khi hoàn thành hoạt
  động tạo ngân sách, tổng credit còn lại là 120 USD, số tiền phải trả
  là 0 USD, còn 182 ngày tới ngày 27/04/2027, hoặc tới khi hết credit,
  cái nào tới trước thì tính cái đó.
- Đã làm xong: tạo cảnh báo ngân sách ở 50 USD và 80 USD, hoạt động tạo
  ngân sách đã được tính là Completed và cộng 20 USD.
- Chưa làm hoặc chưa xác nhận xong: bật MFA cho tài khoản root, các hoạt
  động kiếm thêm credit còn lại là tạo EC2, thử Bedrock playground, tạo
  web app bằng Lambda, tạo database Aurora hoặc RDS, mỗi hoạt động 20 USD.
- Mốc phải nhớ: tới khoảng tháng 3/2027, tức tháng thứ 5, phải sao lưu
  hết database và file trên S3 về, vì hết hạn free plan là tài khoản
  đóng, dữ liệu chỉ giữ thêm 90 ngày rồi xóa.
- Kiến trúc chạy trên AWS cho sản phẩm công khai: domain trỏ về máy EC2,
  Nginx làm reverse proxy, HTTPS bằng Let's Encrypt, backend FastAPI,
  database nhỏ, file đã che lưu trong S3 private bucket với tên file là
  UUID, không để bucket public. Ban đầu nên chọn máy EC2 loại 2GB RAM,
  ví dụ t3.small hoặc t4g.small ở region Singapore, và phải kiểm tra
  trước xem loại máy đó có được dùng trong Free Plan không. Không chạy
  MinIO nặng trên cùng máy EC2 này, vì trên AWS thì dùng luôn S3.

## 5. Bước trích xuất (extract) — phương pháp đã chọn và đã có bản chạy được

Vấn đề ban đầu là trích xuất chưa ổn, còn nhiều thông tin chưa trích ra
được, và mỗi phần làm ra đều phải kiểm tra bằng mắt rất mệt. Hiện tại
module đã có pipeline chạy được trên CV đã anonymize, JSON schema v1.0,
LLM enrichment tùy chọn, normalization và validation tự động.

Phương pháp đã chọn, viết trong tài liệu
`docs/research/giai-phap-trich-xuat-da-layout.md`,
được ghi lại trong `docs/research/` và đã được tích hợp một phần vào
`src/extract/`:

Layout-first XY-Cut theo từng trang và từng vùng, cộng chia section
song ngữ, cộng trích theo từng section bằng LLM theo schema v1.0, cộng
trích bù lần 2 cho field còn trống, cộng kiểm tra bằng luật.

Giải thích ngắn gọn:

- Đừng đưa cả CV lộn xộn cho LLM. Phải sắp xếp lại CV theo đúng thứ tự
  mắt người đọc trước, tách sidebar ra khỏi cột chính, tách bảng ra
  khỏi văn bản, rồi mới trích.
- Trích theo từng section, không trích cả CV một lần, vì trích cả CV
  một lần hay bỏ sót field ở cuối.
- Field nào còn trống thì hỏi lại riêng field đó, kèm text gốc của
  section đó.
- Cuối cùng kiểm tra bằng luật: ngày tháng chỉ một kiểu `YYYY-MM`,
  đang làm thì `end_date: null` và `is_current: true`, `null` khác `[]`,
  placeholder đã che được giữ nguyên và tính là giá trị hợp lệ, không
  bịa, không cắt cụt text.

Các phương pháp không chọn làm chính:

- Đổ text phẳng bằng `pdftotext` rồi trích cả CV một lần: chỉ giữ làm
  baseline để so sánh.
- Fine-tune LayoutLM hoặc LayoutLMv3: cần gán nhãn từng từ cho hàng trăm
  CV, với chỉ 15 CV mẫu thì không đủ, chỉ để làm hướng phát triển.
- Chỉ dùng mô hình vision, render CV thành ảnh rồi đọc: tốt cho CV scan
  và infographic, nhưng hay bịa số liệu, chỉ làm fallback cho file scan.
- Bê nguyên SmartResume, Docling hoặc MinerU: dùng làm baseline so sánh,
  không bê nguyên schema của chúng về thay schema v1.0 của luận văn.

Dữ liệu và giới hạn hiện có:

- 15 CV mẫu tổng hợp, 10 PDF và 5 DOCX, từ `cv-01` tới `cv-15`.
- Ground truth hiện tại mới chỉ có tên, chức danh, email, phone và
  section, chưa đủ cho toàn bộ schema v1.0.
- Bước 0 bắt buộc trước khi trích: chỉ chạy trên CV đã anonymize; dữ liệu
  runtime nằm trong `data/private/` và không commit lên Git.
- Kết quả QA hiện phân biệt `PASS`, `REVIEW`, `FAIL`; `REVIEW` là trường
  thiếu bằng chứng hoặc suy luận, không phải lỗi schema.

## 6. Boss test — mục đích thật sự, đã làm rõ ngày 2026-10-29

Boss test không phải là sản phẩm cuối cùng, và không phải là bước chấm
điểm. Mục đích của boss test là:

- Kiểm tra xem việc che CV có ổn không, có còn sót thông tin cá nhân
  không, và che xong thì CV còn đọc được không.
- Khi boss test đạt rồi, dùng chính code che đó che toàn bộ CV, rồi
  đưa lại bản đã che cho Đạo. Lúc đó Đạo mới có data đã che để làm
  bước sau.

Boss test trước đó chạy trong công ty, trên máy chủ nội bộ
192.168.1.185, chỉ dùng trong công ty, không đưa ra ngoài, dùng MinIO
trên máy chủ đó, và có các issue #25 tới #29 trên GitHub. Phần làm việc
trên máy chủ công ty đang tạm dừng vì Đạo hiện không có mạng công ty,
khi nào về lại mạng công ty thì mới làm tiếp bước pull code, tạo bucket
MinIO và trỏ domain nội bộ.

Sản phẩm công khai trên AWS ở mục 1 và mục 4 là một phạm vi mới, khác
với boss test nội bộ, và có quy tắc riêng tư mới: CV thật chỉ ở trên
server AWS trong thời gian ngắn để xử lý, sau đó xóa, nhà tuyển dụng
chỉ thấy bản đã che.

## 7. Bước chấm điểm, nhận xét và fine-tune — hiểu đúng thứ tự

Đạo đã hiểu đúng, và được xác nhận lại ngày 2026-10-29: chỉ fine-tune
khi đã có đủ 3 thứ cùng lúc:

1. File JSON CV đủ thông tin, đúng schema v1.0, đã kiểm tra chất lượng
   trích xuất.
2. File JSON JD đủ thông tin, không còn là text thô, mà đã cấu trúc hóa
   thành chức danh, kỹ năng bắt buộc, kỹ năng cộng thêm, số năm kinh
   nghiệm tối thiểu, lĩnh vực kinh nghiệm, yêu cầu học vấn và chứng chỉ.
3. Thang chấm điểm và nhãn đi kèm, tức là với mỗi cặp CV và JD phải có
   điểm theo từng tiêu chí, hoặc nhãn theo cặp là CV nào phù hợp hơn
   CV nào cho cùng một JD.

Thiếu một trong 3 thứ trên thì chưa fine-tune được, dù đã có đủ file
JSON. Số lượng cần có để fine-tune có ý nghĩa là ít nhất khoảng 100 cặp
CV và JD đã chấm, và các JD phải đa dạng, không chỉ có 1-2 JD, nếu không
model sẽ chỉ học thuộc vài JD cũ. Đánh giá fine-tune phải làm trên JD
hoàn toàn mới, chưa từng xuất hiện lúc train.

Thiết kế chấm điểm và nhận xét, chưa fine-tune cũng đã dùng được:

- Chấm điểm phải tách theo từng tiêu chí theo rubric, rồi mới cộng lại,
  mỗi tiêu chí phải có bằng chứng lấy từ JSON đã trích. Điểm chỉ có ý
  nghĩa trong từng JD, không so sánh trực tiếp điểm giữa các JD khác
  nhau.
- Nhận xét cho nhà tuyển dụng phải có 4 phần: tóm tắt phù hợp trong
  1-2 câu, điểm mạnh kèm bằng chứng, điểm thiếu hoặc rủi ro, và câu hỏi
  phỏng vấn gợi ý nhắm vào chỗ thiếu đó.
- Trong nhận xét phải viết đúng là không thấy trong CV, chứ không được
  viết là không có kỹ năng đó. Không khen chung chung không có bằng
  chứng, không bịa kỹ năng hay số năm kinh nghiệm, không dùng trường
  học hay công ty cũ làm lý do duy nhất để đánh giá thấp, và không viết
  nhận xét như một quyết định tuyển hay loại. Điểm và nhận xét chỉ là
  gợi ý, quyết định cuối cùng vẫn là người.

Cách thu thập nhãn được khuyên dùng là chấm theo cặp, cho nhà tuyển
dụng xem 2 CV cho cùng một JD và chọn CV phù hợp hơn, vì cách này người
chấm làm nhanh và nhất quán hơn là bắt họ cho điểm tuyệt đối từ 0 tới 10
cho từng CV. Tài liệu gán nhãn đã có từ ngày 2026-10-22, và vẫn còn nguyên
quy tắc quan trọng là CV chưa từng được xem không được ép thành điểm thấp.

## 8. Nếu không kịp fine-tune thì hệ thống có chạy được không — có

Câu trả lời đã chốt: có, hệ thống vẫn chạy được đầy đủ.

Không fine-tune thì thay bằng 2 thứ:

- Chấm điểm bằng rubric có sẵn, nhà tuyển dụng có thể tự chỉnh trọng số
  theo từng JD.
- Sinh nhận xét bằng prompt kèm 2-3 ví dụ mẫu tốt, dựa trên JSON CV và
  JSON JD, không cần train lại model.

Nhược điểm duy nhất là điểm và nhận xét sẽ kém tinh tế hơn model đã
được dạy riêng cho công ty, nhưng vẫn chạy được, giải thích được và
bảo vệ được. Trong báo cáo, fine-tune được ghi vào phần hướng phát triển,
kèm theo kế hoạch dữ liệu cần có, chứ không phải là lỗi thiếu sót.

Thứ tự ưu tiên khi thời gian gấp: che sạch không rò rỉ, trích xuất JSON
đúng schema, chấm điểm bằng rubric và xếp hạng đúng, giao diện nhà
tuyển dụng và ứng viên chạy được trên AWS, báo cáo đánh giá trên mẫu thử.

## 9. Model LLM: API Google là chính, model local chỉ là thí nghiệm

Giới hạn API mà Đạo đang gặp:

- Gemini 3.6 Flash: 5 request một phút, 250K token một phút, 20 request
  một ngày, Đạo đã dùng 12 trên 20 trong ngày chụp ảnh.
- Gemini 3.8 Flash cũng chỉ có 20 request một ngày, Đạo đã dùng 16 trên 20,
  nên đổi từ 3.6 sang 3.8 không giải quyết được giới hạn ngày.
- Gemini 3.1 Flash Lite và Gemini 3.5 Flash Lite: 15 request một phút,
  250K token một phút, 500 request một ngày, gấp 25 lần Flash thường,
  là lựa chọn chính cho việc chạy hàng loạt trong luận văn.
- Các model ghi 0 trên 0 trong bảng quota thì tài khoản free của Đạo
  không có quota, gọi sẽ lỗi, không nên thử.

Cách dùng được khuyên: dùng Flash Lite chạy hết 15 CV trước, dùng Flash
thường chỉ cho những field uncertain hoặc bị gắn cờ nghi bịa. Ngoài ra
có thể giảm số lần gọi bằng cách cho máy tự chia section bằng luật trước,
rồi đưa cả CV đã sắp xếp theo layout và đã đánh dấu section vào một lần
gọi duy nhất cho mỗi CV, thay vì mỗi section gọi một lần.

Về model local, cần sửa một hiểu lầm: Ollama không phải là một mô hình,
Ollama là công cụ để chạy mô hình, giống như Docker để chạy phần mềm.
Mô hình chạy bên trong Ollama mới là Qwen, Llama, Gemma. Với trường hợp
của Đạo thì Ollama là công cụ chạy local phù hợp nhất, vì nó đơn giản,
có API local để code gọi vào, nhưng nó sinh ra cho một người dùng thử
nghiệm, không phải để phục vụ nhiều người cùng lúc. Muốn phục vụ nhiều
người trên máy chủ có GPU thì phải dùng vLLM, không phải Ollama.

Laptop của Đạo, kiểm tra ngày 2026-10-29:

- CPU Intel Core i5-10210U, 4 nhân 8 luồng, xung cơ bản 1.60GHz.
- RAM 12.0 GB DDR4, lúc kiểm tra đã dùng 9.8 trên 11.8 GB, tức 83%, chỉ
  còn trống 2.0 GB.
- GPU chỉ có Intel UHD Graphics, card onboard, không có card rời, không
  có VRAM riêng, chỉ có bộ nhớ chia sẻ 5.9 GB.
- Ổ C còn trống 99.4 GB trên 237 GB.

Kết luận từ thông số này: laptop chỉ chạy được model local khoảng 3-4B
đã lượng tử hóa, ví dụ `qwen3:4b` hoặc `qwen2.5:3b` qua Ollama, và phải
đóng bớt app nặng trước khi chạy. Model 7B trở lên sẽ rất chậm hoặc
hết RAM. Vì vậy model local chỉ nên làm thí nghiệm so sánh trong báo
cáo, không làm pipeline chính, và càng không làm model chính cho sản
phẩm chạy trên server.

## 10. Kiểm tra mà không phải soi bằng mắt hết — đã implement một phần

Vấn đề Đạo gặp: mỗi phần làm ra đều phải kiểm tra bằng mắt rất mệt.

Nguyên tắc đã chọn: máy kiểm tra cứng trước, mắt người chỉ kiểm tra
những chỗ máy không chắc.

- Lớp 1, kiểm tra cứng bằng luật, không cần mắt và không cần LLM:
  JSON parse được không, đúng schema không, ngày tháng đúng định dạng
  không, placeholder đã che có bị bịa hay bị xóa không, giá trị trích ra
  có xuất hiện trong text gốc không, nếu không thì gắn cờ nghi bịa,
  section nào trong CV thì trong JSON phải có section đó.
- Lớp 2, chấm tự động với ground truth và dùng LLM làm giám khảo phụ:
  với 5 field đã có ground truth thì máy tự tính F1 và tỷ lệ thiếu theo
  từng field, với field chưa có ground truth thì LLM giám khảo chỉ trả
  lời đúng, sai hoặc thiếu bằng chứng kèm câu trích dẫn, Đạo chỉ xem
  những chỗ giám khảo nói sai hoặc thiếu bằng chứng và những field có
  confidence thấp.
- Lớp 3, giao diện review trực quan: một file HTML chạy offline, bên
  trái là ảnh trang CV với khung màu theo section, bên phải là JSON,
  field uncertain tô vàng, field nghi sai tô đỏ, Đạo bấm vào field thì
  khung tương ứng sáng lên, chỉ cần bấm đúng, sai hoặc sửa, bản sửa sẽ
  trở thành ground truth mới.

Quy trình mới: chạy hàng loạt, mở báo cáo tổng một trang với trạng thái
PASS, REVIEW hoặc FAIL cho từng CV, CV PASS thì không mở, chỉ lấy ngẫu
nhiên 1-2 CV kiểm tra mẫu, CV REVIEW hoặc FAIL thì chỉ xem field đỏ và
vàng, không đọc lại cả CV.

## 11. Những việc còn mở và bước tiếp theo

Các việc còn mở, không phải lỗi của pipeline hiện tại:

1. Bổ sung ground truth cho nhiều field hơn để đánh giá chất lượng ngữ nghĩa,
   thay vì chỉ kiểm tra schema.
2. Chạy benchmark nhiều reader/model và lưu báo cáo theo ngày.
3. Xác nhận MFA, IAM và retention policy trên AWS trước khi dùng dữ liệu thật.
4. Implement bộ kiểm tra tự động và giao diện review ở mục 10, để Đạo
   không phải soi bằng mắt hết.
5. Viết rubric chấm điểm và mẫu nhận xét ở mục 7, chạy thử trên 2-3 JD,
   rồi mới tính tới việc thu thập nhãn theo cặp để fine-tune.
6. Dựng sản phẩm công khai ở mục 4: tạo EC2 loại 2GB RAM ở Singapore,
   trỏ domain, cài HTTPS, triển khai FastAPI, S3 private và hàng đợi
   xử lý, với quy tắc xóa CV thật sau khi xử lý và chỉ gửi bản đã che
   sang API Google.
7. Kiểm tra xem máy chủ công ty có gọi được ra internet tới API Google
   không, nếu không thì hướng API cho boss test sẽ không chạy được và
   phải có phương án khác.
8. Quyết định các vấn đề còn mở từ trước: ADR-004 về schema v1.0 và
   ADR-006 về che theo cấu hình nhà tuyển dụng và tách dữ liệu chấm
   điểm khỏi dữ liệu hiển thị, thời gian giữ CV thật, và mặc định có
   che thành phố hay không.
9. Tới khoảng tháng 3/2027 thì sao lưu toàn bộ database và file trên
   AWS về trước khi hết hạn free plan ngày 27/04/2027.

Tài liệu này là bản tổng hợp, không thay thế các tài liệu chi tiết đã có
như tài liệu phương pháp trích xuất, tài liệu prompt trích xuất, tài liệu
gán nhãn và tài liệu boss test. Khi có mâu thuẫn thì lấy quyết định mới
nhất của Đạo làm chuẩn, và cập nhật lại tài liệu này.
