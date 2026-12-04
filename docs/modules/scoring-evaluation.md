# Thực nghiệm so khớp CV và JD

## 1. Mục tiêu và phạm vi

Đánh giá module Scoring bằng đáp án do người kiểm tra xác nhận: hệ thống công nhận đúng yêu cầu nào và điểm lệch bao nhiêu so với cùng rubric. Áp dụng [policy scoring](03-scoring.md) và [hướng dẫn chạy](../../src/scoring/README.md).

Bốn chỉ số chính: **Precision, Recall, F1, MAE**. Đây là kế hoạch và bộ công cụ thực nghiệm, chưa phải kết quả đánh giá trên CV thật. Benchmark synthetic so khớp từ ngữ đã có trong `evaluate_matching.py` không thay thế thực nghiệm CV–JD có người gán nhãn.

Pilot đã chọn nhóm **QA/Tester**: 30 CV khác nhau, 3 JD, mỗi JD ghép 10 CV, tổng 30 cặp. Không cần ghép tất cả CV với tất cả JD. Dùng pilot để hoàn thiện cách gán nhãn, sửa rule và ước lượng công sức; đánh giá cuối cần CV và JD giữ riêng chưa dùng để chỉnh hệ thống. Không gọi kết quả trên 30 cặp pilot là kết quả final test.

## 2. Chuẩn bị pilot

Chọn 3 JD QA/Tester có yêu cầu khác nhau, ví dụ Manual QA, API QA và Automation QA. Mỗi JD có 10 CV gồm hồ sơ đáp ứng nhiều, một phần và ít yêu cầu. Ghi số CV theo mức khi đã kiểm tra; không dùng điểm hệ thống để xác định đáp án. Tránh tập toàn CV khác ngành vì không chứng minh được khả năng phân biệt hồ sơ gần nhau.

Trước khi chạy scoring:

1. Người kiểm tra xác nhận CV JSON và JD JSON đúng với tài liệu đã che. Trường bị che hoặc không có trong CV không được tự khôi phục hay suy diễn.
2. Chốt yêu cầu, mức `required`/`preferred`, nhóm và trọng số cho từng JD. Không thay đổi trong cùng một lần so sánh.
3. Gán mã cố định CV/JD; ghi manifest cặp, phiên bản code/rule/model, threshold, cấu hình semantic, ngày chạy và tập development/test tại phần mô tả lần chạy, không lặp trong từng dòng nhãn.
4. Lập đáp án trước khi xem điểm và kết luận của hệ thống.

Mẫu manifest (mỗi dòng là một cặp; thay mã minh họa bằng `document_id` và `jd_id` thực tế):

| Nhóm cặp | Mã JD | Mã CV | Số cặp |
|---|---|---|---:|
| 01–10 | JD-QA-01 | CV-QA-001 đến CV-QA-010 | 10 |
| 11–20 | JD-QA-02 | CV-QA-011 đến CV-QA-020 | 10 |
| 21–30 | JD-QA-03 | CV-QA-021 đến CV-QA-030 | 10 |

Các mã trên chỉ là mẫu tổ chức, không khẳng định đã chọn hoặc đọc các CV này.

Đã chuẩn bị ba JD synthetic tại `src/scoring/examples/jd/qa-pilot-manual.json`, `qa-pilot-api.json` và `qa-pilot-automation.json`. Có thể dùng làm điểm bắt đầu sau khi người kiểm tra xác nhận yêu cầu. Chúng chỉ có skills, tools và kinh nghiệm tổng thể; không dùng kết quả pilot này để kết luận về học vấn, chứng chỉ, ngoại ngữ hoặc kinh nghiệm theo mảng chuyên sâu. Muốn đo các nhóm đó cần thêm JD có yêu cầu tương ứng. Chưa gán 30 mã CV mẫu cho hồ sơ thật.

## 3. Nội dung cần kiểm tra

| Nhóm | Đối chiếu |
|---|---|
| skills | Kỹ năng cụ thể, từ đồng nghĩa và diễn đạt Việt–Anh; phân biệt công nghệ khác nhau. |
| tools | Công cụ đúng tên hoặc lựa chọn được policy chấp nhận; không coi công cụ cùng nhóm là luôn thay thế nhau. |
| experience | Số năm đủ ngưỡng, đúng phạm vi kinh nghiệm, có mốc thời gian; tránh cộng trùng thời gian chồng lấn. |
| education | Bậc học và chuyên ngành theo JD; không dùng tên trường. |
| certifications | Chứng chỉ phù hợp; không tự công nhận chứng chỉ chỉ vì tên gần giống. |
| languages | Có mức/điểm rõ và đạt ngưỡng; tên ngôn ngữ đơn thuần không chứng minh đạt mức. |

JD không có yêu cầu thuộc nhóm nào thì nhóm đó không áp dụng, không tính 0. Kiểm tra thêm `A hoặc B`, `2 trong 3 lựa chọn`, thiếu bằng chứng, required/preferred và các bẫy Java/JavaScript, manual/automation. Không thêm yêu cầu không có trong JD chỉ để đủ sáu nhóm.

## 4. Bảng chấm tay và AI hỗ trợ

**Mỗi yêu cầu của một cặp CV–JD là một dòng**, không phải mỗi CV một dòng.

| Mã CV | Mã JD | Mã yêu cầu | Nhóm | Ưu tiên | Nội dung JD | Bằng chứng CV | Nhãn người kiểm tra | Nhãn hệ thống | Ghi chú |
|---|---|---|---|---|---|---|---|---|---|
| synthetic-cv-1 | synthetic-jd-1 | skill-sql | skills | required | SQL | skills: SQL | matched | Điền sau | Ví dụ tổng hợp, không phải CV thật. |

Nhãn thống nhất:

- `matched`: có bằng chứng đáp ứng đầy đủ yêu cầu.
- `not_matched`: có bằng chứng nhưng không đạt, ví dụ JD cần 3 năm, CV có 1 năm.
- `not_evidenced`: không có đủ bằng chứng để kết luận đạt. Không đồng nghĩa ứng viên không có năng lực đó.

AI chỉ đề xuất nhãn và evidence, người kiểm tra đọc tài liệu để sửa và xác nhận. Không mặc định nhãn AI là đáp án chuẩn. Cố gắng nhờ người thứ hai kiểm tra một phần nhãn; ghi rõ vai trò thực tế của người đánh giá. Không gọi nhãn của sinh viên là đánh giá chuyên gia tuyển dụng.

Prompt hỗ trợ gán nhãn:

> Đọc CV đã khử nhận dạng và yêu cầu JD được cung cấp. Với từng requirement_id, đề xuất matched, not_matched hoặc not_evidenced. Trích bằng chứng ngắn kèm field/trang; không có bằng chứng thì ghi rõ. Không tự bổ sung năng lực, không khôi phục tên hoặc thông tin đã che, không xem hoặc sử dụng kết quả scoring của hệ thống. Chỉ đề xuất nhãn, không tự xác nhận đáp án.

Chỉ dùng công cụ local hoặc môi trường đã được cho phép xử lý dữ liệu. Không gửi dữ liệu private ra ngoài máy nếu chưa có quyền cụ thể; không đọc CV gốc để khôi phục phần đã che.

## 5. Bốn chỉ số và cách tính điểm chuẩn

Đếm cho từng requirement của từng cặp:

| Số đếm | Cách đếm |
|---|---|
| TP | Người kiểm tra và hệ thống đều kết luận `matched`. |
| FP | Hệ thống kết luận `matched`, người kiểm tra không công nhận đáp ứng. |
| FN | Người kiểm tra kết luận `matched`, hệ thống không công nhận đáp ứng. |
| TN | Cả hai cùng không công nhận đáp ứng. Dùng đếm phạm vi, không phải chỉ số chính. |

Khi tính TP/FP/FN, gộp `not_matched` và `not_evidenced` thành không công nhận đáp ứng. Vẫn giữ hai nhãn gốc để phân tích lỗi; bảng đếm nhị phân không đo riêng khả năng phân biệt hai trạng thái này.

| Chỉ số | Công thức | Cách đọc |
|---|---|---|
| Precision | `Tổng TP / (Tổng TP + Tổng FP)` | Hệ thống công nhận đúng bao nhiêu trong các yêu cầu báo đáp ứng? |
| Recall | `Tổng TP / (Tổng TP + Tổng FN)` | Hệ thống nhận ra bao nhiêu trong các yêu cầu thực sự có bằng chứng đáp ứng? |
| F1 | `2 × Tổng TP / (2 × Tổng TP + Tổng FP + Tổng FN)` | Tổng hợp Precision và Recall. |
| MAE | `Tổng độ lệch tuyệt đối giữa điểm hệ thống và điểm chuẩn / Số cặp CV–JD` | Trung bình lệch bao nhiêu điểm trên thang 100? Càng thấp càng tốt. |

Báo Precision/Recall/F1 chung bằng cách cộng TP/FP/FN trước (micro), kèm kết quả theo từng nhóm và số yêu cầu của nhóm. MAE báo cho tổng điểm và từng nhóm có yêu cầu. Mẫu số bằng 0 ghi `N/A` (JSON là `null`), không tự gán 100%.

Điểm chuẩn được công cụ tính từ nhãn người kiểm tra, không gọi lại matching engine:

1. Trong mỗi nhóm: đếm số yêu cầu `matched` chia tổng số yêu cầu của từng mức ưu tiên.
2. Nếu có cả required và preferred: điểm nhóm bằng tỷ lệ required đạt nhân 70, cộng tỷ lệ preferred đạt nhân 30.
3. Nếu chỉ có một mức ưu tiên: tỷ lệ đạt của mức đó nhân 100.
4. Điểm tổng bằng tổng điểm nhóm nhân trọng số đã chuẩn hóa trên các nhóm có trong JD. Giữ quy tắc làm tròn như rubric hiện tại.

Ví dụ synthetic: một nhóm có 2 required (đạt 1) và 1 preferred (đạt 1), điểm chuẩn là `1/2 × 70 + 1/1 × 30 = 65`. Người kiểm tra chỉ cần chốt nhãn, không phải tự cộng điểm.

MAE thấp chỉ chứng minh điểm gần đáp án theo rubric đã chốt, không chứng minh quyết định tuyển dụng đúng hoặc thứ hạng thực tế tốt. Chưa đưa ranking và ước lượng cấp bậc vào bốn chỉ số của pilot.

## 6. Cách dùng công cụ

Công cụ `src/scoring/evaluation.py` chỉ đọc JSON được truyền rõ đường dẫn, không tìm CV tự động, không gọi Gemini và không tiêu tốn quota. Các lệnh dưới chạy tại repository root bằng Python đã có trong môi trường dự án.

### Tạo nhãn trống

Lệnh này đọc JD JSON đã kiểm tra và tạo nhãn cho các mã CV chỉ định. Có thể thêm `--document-id` để đủ 10 CV cho một JD. Thay các mã và đường dẫn mẫu trước khi chạy.

```powershell
python -m src.scoring.evaluation prepare `
  --jd data/private/jd/normalized/JD-QA-01/normalized-jd.json `
  --document-id CV-QA-001 --document-id CV-QA-002 `
  --output data/private/results/evaluation/scoring-pilot/labels-jd01.json
```

Trong file nhãn, điền `human_status`, `human_evidence` cho từng yêu cầu. Để `confirmed: false` trong khi AI mới điền nháp; người kiểm tra chốt toàn bộ yêu cầu rồi mới đổi thành `true`. Không sửa id, priority, criterion hoặc weights sau khi chốt JD. Trường hợp matched phải có evidence, nên ghi thêm field hoặc trang để đối chiếu.

Tạo nhãn riêng cho từng JD; để tổng hợp cả pilot, gộp danh sách `pairs` vào một file `labels.json`, giữ `schema_version: 1`. Không trùng cặp CV–JD.

### Tổng hợp kết quả

Chạy scoring theo CLI hiện có để tạo `results.json` cho từng JD. Lệnh sau so sánh nhãn đã xác nhận với kết quả và tạo báo cáo mới; mỗi `--results` nhận một file danh sách kết quả scoring chuẩn.

```powershell
python -m src.scoring.evaluation summarize `
  --labels data/private/results/evaluation/scoring-pilot/labels.json `
  --results data/private/results/scoring/pilot-jd01/results.json `
  --results data/private/results/scoring/pilot-jd02/results.json `
  --results data/private/results/scoring/pilot-jd03/results.json `
  --output data/private/results/evaluation/scoring-pilot/summary-rules.json
```

Công cụ từ chối nhãn chưa xác nhận, thiếu/trùng cặp hoặc requirement, sai trạng thái, điểm không hợp lệ và trọng số không khớp. Không bỏ qua dòng thiếu rồi báo kết quả trên phần dễ. Mỗi lần chạy dùng đường dẫn output mới; công cụ không ghi đè file cũ. File summary có điểm chuẩn từng cặp, MAE, số đếm, chỉ số theo nhóm và danh sách mã yêu cầu bất đồng; không in evidence hoặc nội dung CV ra terminal.

## 7. So sánh rules và hybrid

Chạy cùng CV JSON/JD JSON và nhãn ở hai cấu hình: rules (semantic tắt) và hybrid (semantic bật). Giữ nguyên code ngoài cấu hình thử nghiệm, trọng số, alias, dữ liệu và threshold đã chốt. Khởi chạy tiến trình mới cho mỗi cấu hình. Xác nhận semantic backend thực sự sẵn sàng; nếu fallback về rules thì không ghi kết quả đó là hybrid.

Tạo `summary-rules.json` và `summary-hybrid.json`, so sánh Precision, Recall, F1 và MAE chung/theo nhóm. Chỉ chỉnh threshold trên development. Lưu cấu hình và trạng thái backend trong mô tả lần chạy. Bộ tổng hợp chỉ đối chiếu kết quả đã cung cấp, không tự xác nhận backend hay chạy hai cấu hình.

## 8. Lưu trữ và giới hạn

- Tài liệu, công cụ và test synthetic được đưa lên GitHub.
- CV/JD thật, nhãn, manifest và kết quả giữ local tại các vị trí private theo policy, kết quả tại `data/private/results/evaluation/`.
- Không đưa PII, tên file chứa danh tính hoặc mapping vào nhãn/evidence. Dùng CV đã che và evidence chuyên môn tối thiểu.
- Nếu còn lỗi extraction, đo riêng lượt dùng JSON đã xác nhận và lượt pipeline tự động; không gộp kết quả rồi quy mọi lỗi cho scoring.
- Sau pilot mới chốt quy mô đánh giá cuối dựa trên thời gian gán nhãn thực tế. Không đặt ngưỡng đạt tùy ý sau khi đã nhìn kết quả test.

## 9. Chạy pilot bằng AI local trên output extractor hiện có

`src/scoring/scripts/run_local_pilot.py` chọn 30 CV QA theo vai trò trong JSON
đã có metadata `reader: layout-gemini` và `llm_enriched: true`, kiểm tra contract
bằng scoring hiện tại và chia 10 CV cho mỗi JD mẫu. Không gọi lại extraction,
không thay bằng extractor khác, không gọi Gemini và không đọc key để chạy pilot.
Metadata cho biết reader đã được dùng, chưa chứng minh output được tạo bằng
commit mới nhất; ghi nhận giới hạn này khi diễn giải kết quả.

AI Ollama tại `127.0.0.1:11434` đề xuất nhãn chỉ từ CV JSON và requirement,
không được cung cấp kết quả scoring. Công cụ giữ nhãn ở trạng thái chưa được
người xác nhận. Summary nháp chỉ đo mức đồng thuận với AI, không phải độ chính
xác theo nhãn người. Giữ cả các dòng AI và scoring đồng ý để người kiểm tra xem
lại, không chỉ những dòng bất đồng.

Chạy từ root với model local đã cài. Lệnh chỉ ghi dữ liệu runtime local, có thể
tiếp tục cùng thư mục khi gián đoạn; không dùng lại thư mục của thí nghiệm khác:

```powershell
.\src\anonymize\.venv\Scripts\python.exe `
  src/scoring/scripts/run_local_pilot.py `
  --output data/private/results/evaluation/qa-pilot-20261203-v2
```

Đầu ra gồm `manifest.json`, bản sao CV JSON, nhãn `labels-ai-draft.json`,
`results-rules.json`, `results-hybrid.json` khi semantic local sẵn sàng,
`summary-*-AI-DRAFT.json`, `conclusion-AI-DRAFT.md` và `review.html`.
Mở `review.html` bằng trình duyệt local để sửa nhãn/evidence, đánh dấu các cặp
đã kiểm tra và tải `labels-reviewed.json`. Nhãn AI không tự được xác nhận.
Trang dùng HTML/JavaScript nội bộ, không tải thư viện hoặc gửi dữ liệu ra ngoài.

Sau khi đã duyệt đủ, đặt file tải về vào thư mục kết quả rồi tính lại bằng
`src.scoring.evaluation summarize`; đây mới là kết quả dựa trên nhãn đã được
người kiểm tra xác nhận. Nếu AI thiếu nhãn hoặc gặp lỗi, runner ghi số lượng
lỗi và không xuất kết luận đủ 30 cặp.
