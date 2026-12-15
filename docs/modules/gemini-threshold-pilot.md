# Pilot giới hạn Gemini: 15 CV

> **Cập nhật cấu hình 14/12/2026:** Tài liệu dưới đây ghi lại nghiên cứu trước đó; các mốc 0,72 hoặc 0,50 là cấu hình/kết quả tại thời điểm nghiên cứu, không phải mặc định hiện tại. Mã nguồn hiện dùng **0,70**, được chọn theo F1 micro cao nhất sau khảo sát 0,50–0,70 (bước 0,05) trên 330 cặp với rubric tham chiếu tự động. Xem [thực nghiệm mới và giới hạn](scoring-evaluation.md#10-thực-nghiệm-5-tầng-và-lựa-chọn-ngưỡng-trên-330-cặp).

Ngày chạy: **04/12/2026**. Đạo cho phép dùng Gemini cho pilot tối đa 15 CV và cho script nạp riêng `LLM_API_KEYS` từ `.env`. Cấu hình production, alias và ngưỡng mặc định **0,72 không thay đổi**.

## 1. Đã chạy những gì?

| Hạng mục | Kết quả |
|---|---:|
| CV được Gemini đọc phần kỹ thuật đã ẩn danh | **15** |
| CV development / calibration | 10 / 5 |
| JD nguồn liên quan | 32 |
| Cặp CV–JD | 45 |
| Câu yêu cầu nguồn được gán nhãn | **204** |
| Câu trả lời qua kiểm tra id/field/trích dẫn | 180 |
| Câu trả lời chưa qua kiểm tra trích dẫn | 24 |
| Nhãn người đã xác nhận | **0** |
| CV/JD final test dùng để chọn ngưỡng hoặc gửi gán nhãn | **0** |

Model đề xuất nhãn là **Gemini 3.1 Flash Lite**. MiniLM local thực hiện bước đối chiếu; Gemini không thay model chấm điểm trong sản phẩm.

15 CV được chọn từ các nhóm vai trò trong corpus local, chỉ từ development/calibration. Không trích lại PDF. Payload gửi Gemini chỉ gồm các field bằng chứng kỹ thuật và câu yêu cầu cần đối chiếu; không gửi tên ứng viên, công ty hoặc trường từ các field định danh.

## 2. Giới hạn quota và thay đổi phương án

Đã sử dụng đúng **20 HTTP request** trong budget riêng của đợt này:

- 2 request kiểm tra metadata/model, trong đó một request dùng cấu hình môi trường cũ trả HTTP 400.
- 3 request chuẩn hóa JD không tạo kết quả dùng được: HTTP 503 với 3.5 Flash Lite, phản hồi không hoàn tất với 3.1 Flash Lite, HTTP 404 với endpoint 2.5 Flash Lite.
- 15 request gán nhãn thành công, mỗi CV một batch gồm các yêu cầu của tối đa ba JD.

Như vậy có **18 generation attempts**, không phải 20 lượt CV hay 20 lượt trích PDF. Script không retry tự động; sau các lỗi đã điều chỉnh phương án trong cùng trần 20 request. Khi đủ budget, mọi bước tiếp theo chỉ đọc cache/chạy local. Không tự tăng trần hoặc xoay key để tiếp tục.

15 phản hồi thành công báo tổng cộng 48.618 token qua `usageMetadata`: 34.303 prompt, 12.782 candidate và 1.533 thinking. **Chưa bao gồm token có thể phát sinh ở phản hồi lỗi**; không dùng số này để khẳng định tổng tiền, tổng quota đã tính hoặc quota còn lại của tài khoản.

Để không tiêu tốn thêm quota chuẩn hóa, pilot chuyển sang tối đa năm **câu yêu cầu kỹ thuật nguyên văn mỗi JD**, chọn bằng marker kỹ thuật và hash xác định trước khi xem prediction. Không có câu phù hợp thì giữ một câu nguồn và công bố giới hạn. Có 142 câu nguồn khác nhau của 32 JD được tái sử dụng qua 45 cặp.

Đây là thay đổi phạm vi cần công bố: **chưa phải yêu cầu atomic đã được parser/Gemini chuẩn hóa đúng hoàn toàn**. Có câu chứa AND/OR, số năm hoặc nhiều năng lực. Không thể coi kết quả này là hiệu năng pipeline production trên JD JSON chuẩn.

Trong phép thăm dò này, câu nguồn được thử như truy vấn của trục `skills`; chưa phân loại lại đầy đủ skill, tool, kinh nghiệm và điều kiện số. Đây không phải chạy lại toàn bộ pipeline nhận CV hoặc đo điểm tổng/MAE. Hạn chế này phải được giữ khi trích số liệu vào báo cáo.

## 3. Cách tạo và kiểm tra nhãn

Gemini không được cung cấp alias table, prediction hay cosine của MiniLM. Model trả mã `M` (đủ bằng chứng), `N` (có bằng chứng không đạt), `U` (thiếu/không chắc), kèm chỉ số field và trích dẫn ngắn. Chỉ số field phải tồn tại; với M/N, quote phải xuất hiện nguyên văn trong field được trỏ tới, sau chuẩn hóa khoảng trắng/chữ thường.

Kết quả ban đầu: 81 M, 4 N, 119 U. Trong đó **22 M và 2 N không vượt kiểm tra quote**. Các nhãn đó được giữ nguyên, đánh dấu `annotation_valid: false`; không đổi thành đáp án thuận lợi cho model và không gọi lại Gemini để chữa. 180 câu trả lời còn lại gồm 59 M, 2 N, 119 U.

**Quote tồn tại không chứng minh nhãn đúng ngữ nghĩa.** Những câu trả lời vượt kiểm tra vẫn chỉ là nhãn AI chưa có người xác nhận. Ngược lại, quote không nguyên văn cũng chưa chứng minh toàn bộ kết luận AI sai; đây là lý do ưu tiên kiểm tra lại.

Metric dưới đây chỉ trên 180 câu trả lời vượt kiểm tra. Loại 24 câu còn lại có thể gây thiên lệch lựa chọn; phải giữ cả số lượng loại và phân bố trạng thái. Không báo đây là accuracy của toàn 204 mẫu.

## 4. Kết quả đối chiếu chính

Đối chiếu từng câu với toàn bộ nhóm bằng chứng kỹ thuật do hàm production `_candidate_evidence` thu thập. Gọi `_evaluate` với ngưỡng lớn hơn 1 để ghi nhận quyết định rule và cosine cực đại qua các field được phép dùng; sau đó replay các ngưỡng trên score gốc, không dùng số đã làm tròn.

Chỉ chọn ngưỡng trên **26 câu calibration thực sự được chuyển tới semantic**, gồm 10 M và 16 non-M theo nhãn AI. Lưới 0–1, bước 0,001; tối đa F1, hòa chọn Precision rồi ngưỡng cao hơn. 26 câu vẫn là mẫu nhỏ, không phải 204 mẫu semantic độc lập.

| Calibration semantic fallback | TP | FP | FN | TN | Precision đồng thuận | Recall đồng thuận | F1 đồng thuận |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0,50, được chọn | 6 | 3 | 4 | 13 | 66,67% | 60,00% | 63,16% |

“Đồng thuận” là so với nhãn Gemini nháp, không phải nhãn người.

Trên cả 60 câu calibration vượt kiểm tra quote:

| Ngưỡng | TP | FP | FN | TN | Precision đồng thuận | Recall đồng thuận | F1 đồng thuận |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0,50 | 7 | 3 | 16 | 34 | 70,00% | 30,43% | 42,42% |
| 0,72 hiện tại | 1 | 1 | 22 | 36 | 50,00% | 4,35% | 8,00% |

Ngưỡng tối ưu theo F1 của riêng fallback không nhất thiết tối ưu F1 toàn hybrid. Không chọn lại ngưỡng chỉ vì thấy một dòng khác có metric gộp cao hơn sau khi xem bảng.

**Không dùng các số thấp này để kết luận module production có accuracy tương ứng.** Query đang là câu nguồn, không phải tiêu chí atomic; nhãn do AI tạo, proof bị lọc, input hai bên còn khác độ phủ và chưa có final test độc lập. Đây là kết quả chẩn đoán để sửa thiết kế thí nghiệm.

## 5. Những nguyên nhân không phải do ngưỡng

- Có **34 câu mang nhãn M vượt kiểm tra quote nhưng dừng trước semantic**. Không kết luận guard sai chỉ từ nhãn AI; tuy nhiên hạ threshold không thay đổi được các quyết định dừng trước model.
- **17 lượt câu nguồn chứa dạng số năm/tháng**. Chúng không phù hợp để xử lý toàn bộ như một tên kỹ năng có threshold cosine.
- Gemini được cung cấp snapshot có dự án và vai trò công việc. Đường thu thập bằng chứng skills/tools của production hiện tại không sử dụng toàn bộ những field đó theo cùng cách. Do đó một nhãn AI có proof ở dự án chưa tạo ra một phép so sánh chỉ khác threshold.

Report có thêm `same_input_coverage_ablation`: cho matcher thử đúng các field trong snapshot đã đưa cho Gemini. Đây là **cấu hình thí nghiệm**, không phải thay đổi production. Mục đích là tách ảnh hưởng độ phủ input; không lấy ngưỡng hoặc metric của cấu hình này để tự triển khai.

Tại 0,50 trên cùng 60 câu calibration, cấu hình snapshot có TP=12, FP=11, FN=11, TN=26, F1 đồng thuận=52,17%. Đường production có TP=7, FP=3, FN=16, TN=34. Thêm field giúp nhận thêm nhãn M nhưng cũng tăng khớp nhầm so với nhãn AI; không thể kết luận chỉ cần mở thêm field là đủ.

Tăng số CV mà không chuẩn hóa query và đồng nhất evidence sẽ không giải quyết được các nhiễu trên. Cần kiểm tra cả nguồn nhãn, parser, evidence coverage, guard và threshold riêng biệt.

## 6. Artifact, tái lập và bước tiếp theo

Output chỉ local tại `data/private/results/evaluation/gemini-threshold-pilot-15-20261204/`:

- `pilot-plan.json`: 15 CV đã chọn, 45 cặp, model, phạm vi và lịch sử thay đổi phương án.
- `api-budget.json`: trần 20 và số request thực tế; `cache/`: 15 phản hồi thành công có hash input và usage, không chứa API key.
- `normalization-local-source-draft.json`: các câu nguồn, chưa được xác nhận như yêu cầu atomic.
- `labels-gemini-draft.json`, `cases.json`: giữ toàn bộ nhãn/nguồn, gồm cả câu trả lời không qua kiểm tra.
- `report-ai-draft.json`: score, rule evidence, sweep, số mẫu bị loại, ablation, audit chất lượng và hash input/code.
- `human-review-blank.json`: 204 dòng để người chấm điền độc lập; không điền sẵn nhãn Gemini hoặc prediction. Chạy lại không ghi đè file này.

Chạy lại **chỉ phần local**, không cần key và không gọi Gemini:

```powershell
$env:LLM_ENV_ONLY = '1'
$env:SCORING_MODEL_LOCAL_ONLY = '1'
.\src\anonymize\.venv\Scripts\python.exe src/scoring/scripts/run_gemini_threshold_pilot.py --output data/private/results/evaluation/gemini-threshold-pilot-15-20261204 --score-only
```

Không chạy lại chế độ annotation trên input thay đổi hoặc tạo budget mới để vượt giới hạn. File `.env` không được commit; script chỉ đọc biến đã được Đạo cho phép và gửi key trong header, không đặt key trong URL hay kết quả.

Xác minh công cụ: **506 test extraction/scoring pass**, Ruff cho script/test mới và diff whitespace pass. Tests kiểm tra cache không gọi lại API, HTTP 429 bị đếm và không retry, hard cap 20, loader không nạp biến môi trường khác, và nhãn thiếu quote không tự trở thành nhãn người. Structure checker vẫn báo thiếu `data/private/inputs/` như trước.

Bước tiếp theo không tốn quota: xác nhận các câu nguồn thành tiêu chí atomic, đối chiếu evidence cùng phạm vi, chấm nhãn người trên mẫu và kiểm tra toàn bộ 24 câu bị đánh dấu. Chỉ sau đó mới hiệu chỉnh chính thức theo [quy trình mở rộng dữ liệu](threshold-validation-plan.md). Tập final test ban đầu vẫn dành cho lượt chốt sau này.

Kết luận hiện tại: **đã hoàn thành pilot 15 CV trong trần 20 request; chưa có ngưỡng production mới được xác nhận**. Giữ nguyên 0,72 như cấu hình tạm thời, không gọi 0,50 hoặc 0,72 là ngưỡng đã được chứng minh tối ưu.

## 7. Kiểm tra thêm độ chính xác và ổn định của điểm cắt

Đã chạy `audit_threshold_stability.py` hoàn toàn từ cache, **không inference, không đọc key, không gọi Gemini thêm**. API counter vẫn là 20. Audit chỉ sử dụng calibration của pilot, không sử dụng final test.

### Kiểm tra chính xác các điểm score

26 mẫu semantic calibration thuộc **5 CV và 7 JD**. Thay vì chỉ thử bước 0,001, audit xét mọi quyết định có thể đạt bằng cách đặt ngưỡng tại các score quan sát và hai biên 0/1. Có 26 điểm thử, tạo 25 tập quyết định khác nhau; hai điểm có thể cho cùng kết quả.

Kết quả tối đa F1/Precision vẫn là TP=6, FP=3, FN=4, TN=13. Tất cả ngưỡng trong khoảng:

```text
0,4964122176170349 < threshold <= 0,5006660223007202
```

đều cho cùng các quyết định đó. **0,50 nằm trong khoảng tối ưu của mẫu hiện có.** Không lấy giá trị nhiều chữ số ở biên làm “ngưỡng đúng” cho ứng viên mới: nó chỉ là score của một quan sát và có thể thay khi đổi dữ liệu/backend.

Trên chính 26 nhãn AI này, ngay cả lựa chọn tối ưu theo accuracy cũng chỉ đạt **19/26 = 73,08% đồng thuận**. Precision đồng thuận cao nhất khi vẫn có ít nhất một TP là **80%**. Không có điểm cắt nào đạt Precision đồng thuận 90% trong điều kiện đó. Đây là kết luận có điều kiện trên nhãn AI và query nguồn; không phải độ chính xác thực tế của sản phẩm.

### Bỏ từng cụm rồi chọn lại

| Cách bỏ cụm khỏi dữ liệu chọn ngưỡng | Số lượt | Các ngưỡng được chọn lại |
|---|---:|---|
| Bỏ một CV | 5 | 0,411; 0,500; 0,525 |
| Bỏ một JD | 7 | 0,411; 0,500; 0,525 |
| Bỏ đồng thời CV và JD của một cặp khỏi training | 11 | 0,411; 0,500; 0,525; 0,618 |

Ở lượt bỏ đồng thời, training không chứa bất kỳ dòng nào cùng CV **hoặc** cùng JD với cặp đang kiểm tra. Cộng các quyết định ngoài training của 26 mẫu cho TP=5, FP=8, FN=5, TN=8, F1 đồng thuận khoảng **43,48%**. Đây là cross-fit chẩn đoán trên calibration đã được khảo sát, chưa phải final test độc lập.

### Lấy mẫu lại theo cả CV và JD

Audit chạy 1.000 lần, seed 42, lấy mẫu lại CV và JD riêng rồi dùng tích số lần xuất hiện làm trọng số của mỗi dòng. Cách tổ chức tham khảo [Owen, The pigeonhole bootstrap](https://arxiv.org/abs/0712.1111); đây là vận dụng để khảo sát độ nhạy, không phải chứng minh coverage lý thuyết cho F1 trong mẫu nhỏ này.

Có **963 lần** còn cả hai lớp nhãn; 37 lần suy biến không được dùng để tuyên bố chọn được ngưỡng. Khoảng percentile 2,5%–97,5% của ngưỡng được chọn là **0,306–0,643**, median **0,411**. **Đây không phải khoảng tin cậy đã xác nhận của “ngưỡng đúng”.** Nó cho thấy lựa chọn nhạy với các cụm hiện có; không biến nhãn AI thành ground truth.

### “Tốt nhất” còn phụ thuộc mục tiêu

Trên cùng 26 dòng, dùng cùng lưới và quy tắc hòa:

| Mục tiêu minh họa | Ngưỡng tối ưu mẫu | TP | FP | FN | Precision đồng thuận | Recall đồng thuận |
|---|---:|---:|---:|---:|---:|---:|
| F1, cân bằng Precision/Recall | **0,500** | 6 | 3 | 4 | 66,67% | 60,00% |
| F0,5, nghiêng về Precision | 0,618 | 4 | 1 | 6 | 80,00% | 40,00% |
| F2, nghiêng về Recall | 0,306 | 10 | 15 | 0 | 40,00% | 100,00% |

F0,5 và F2 chỉ là phân tích nhạy; chưa có căn cứ nghiệp vụ để tự đổi policy sang một trong hai. Cơ sở lựa chọn metric/điểm cắt xem [scikit-learn](https://scikit-learn.org/stable/modules/classification_threshold.html). [Sentence Transformers](https://www.sbert.net/docs/package_reference/sentence_transformer/evaluation.html#sentence_transformers.evaluation.BinaryClassificationEvaluator) cũng đánh giá ngưỡng từ các cặp có nhãn; ví dụ của thư viện không phải hằng số cho CV–JD.

Khi thay phạm vi dữ liệu/mục tiêu, điểm được chọn cũng thay: F1 toàn bộ 60 dòng hybrid là 0,411; tin cả 4 nhãn không qua quote trong semantic calibration thì 30 dòng chọn 0,277; cấu hình thí nghiệm dùng cùng snapshot fields với Gemini chọn 0,593 trên 33 dòng fallback. Không chọn một trong các số này sau khi xem kết quả rồi gọi là tối ưu production. Sự khác biệt là bằng chứng cần xác nhận lại nhãn, tiêu chí và phạm vi input trước.

### Kết luận có thể bảo vệ trong tài liệu

> Ngưỡng 0,50 được chọn bằng tối đa F1 trên 26 mẫu calibration được chuyển tới semantic, với đáp án AI chưa được người xác nhận. Kiểm tra chính xác các score cho thấy khoảng (0,496412; 0,500666] tạo cùng quyết định tối ưu trên mẫu này. Khi bỏ các cụm CV/JD hoặc lấy mẫu lại theo cụm, ngưỡng thay đổi đáng kể. Do đó nghiên cứu chưa xác nhận một ngưỡng tối ưu cho dữ liệu thực tế; 0,50 chỉ là tham số thí nghiệm theo mục tiêu và tập nhãn đã nêu.

Kết quả không chứng minh 0,72 đúng hơn. Mặc định đó được giữ để chưa triển khai một thay đổi chưa xác nhận, không phải vì nó đã được hiệu chỉnh tốt hơn.

### Artifact và bước kiểm chứng tiếp theo

Audit lưu tại `data/private/results/evaluation/threshold-stability-20261204/report.json`, có hash input/script. Chạy lại không cần model hoặc credentials:

```powershell
.\src\extract\.venv\Scripts\python.exe src/scoring/scripts/audit_threshold_stability.py --input data/private/results/evaluation/gemini-threshold-pilot-15-20261204/report-ai-draft.json --output data/private/results/evaluation/threshold-stability-20261204/report.json
```

Đã tách `critical-human-review-50.json`: **26 mẫu calibration semantic và 24 câu không qua quote**, không trùng nhau, thứ tự được trộn seed 42. Phiếu giữ nhãn người trống và không điền score/nhãn AI. Đây là tập cần kiểm tra trọng yếu, **không phải mẫu test ngẫu nhiên mới**. Xác nhận 50 trường hợp này giúp xử lý chất lượng nhãn trước khi chi thêm quota; vẫn cần chuẩn hóa tiêu chí và đồng nhất evidence để chốt ngưỡng production.

Sau bổ sung audit: **515 test extraction/scoring pass**, Ruff và diff check pass. Test mới kiểm tra điểm cắt inclusive, toàn khoảng quyết định tương đương, trọng số, loại đồng thời CV/JD khỏi training, tái lập bootstrap và từ chối nhãn/score sai kiểu. Structure checker vẫn báo thư mục runtime `data/private/inputs/` thiếu như trước.
