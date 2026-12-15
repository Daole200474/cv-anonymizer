# Thực nghiệm lựa chọn ngưỡng so khớp ngữ nghĩa

> **Cập nhật cấu hình 14/12/2026:** Tài liệu dưới đây ghi lại nghiên cứu trước đó; các mốc 0,72 hoặc 0,50 là cấu hình/kết quả tại thời điểm nghiên cứu, không phải mặc định hiện tại. Mã nguồn hiện dùng **0,70**, được chọn theo F1 micro cao nhất sau khảo sát 0,50–0,70 (bước 0,05) trên 330 cặp với rubric tham chiếu tự động. Xem [thực nghiệm mới và giới hạn](scoring-evaluation.md#10-thực-nghiệm-5-tầng-và-lựa-chọn-ngưỡng-trên-330-cặp).

Ngày thực nghiệm: **04/12/2026**. Mục tiêu: tìm ngưỡng có căn cứ cho Tier 5 của module Scoring, với model và luật đang có. Không thay đổi alias, rule hoặc ngưỡng mặc định trong nghiên cứu này.

Giai đoạn tiếp theo đã có [gói mở rộng từ CV/JD local](threshold-validation-plan.md). Gói này chưa có nhãn người xác nhận và không thay đổi kết quả pilot dưới đây.

## 1. Kết luận áp dụng

**Ngưỡng đạt F1 cao nhất trên phần development được phép chạy semantic là 0,445**, trong lưới được kiểm tra, đối với tiêu chí ngắn. Tuy nhiên, **chưa có bằng chứng đủ để gọi nó là ngưỡng tốt nhất cho production**: Precision của toàn bộ nhóm giữ riêng chỉ đạt 65%. Giữ `0,72` như cấu hình tạm thời hiện có, không mô tả nó là ngưỡng đã được xác nhận tối ưu.

Khuyến nghị cho tài liệu: công bố mục tiêu chọn ngưỡng, dữ liệu, cách chia và số đếm TP/FP/FN/TN; nêu rõ kết quả này là **pilot tổng hợp**, không phải accuracy trên CV–JD thật. Muốn chốt ngưỡng triển khai cần nhãn có người xác nhận trên dữ liệu đại diện và một tập test chưa dùng để chỉnh bất kỳ thành phần nào.

## 2. Cơ sở phương pháp

- Scikit-learn tách bài toán tạo score khỏi việc chọn điểm cắt; khuyến nghị chọn metric theo mục tiêu và tách dữ liệu hiệu chỉnh để tránh overfitting [R1]. Đề tài áp dụng nguyên tắc này, không dùng `TunedThresholdClassifierCV` như thư viện chạy thực nghiệm.
- Sentence Transformers cung cấp đánh giá nhị phân từ cặp câu có nhãn, với các metric và ngưỡng theo similarity [R2]. Ngưỡng minh họa trong tài liệu không phải ngưỡng dùng sẵn cho CV–JD.
- Model card xác định model embedding đang dùng [R3]. Tài liệu này không cung cấp một ngưỡng tối ưu riêng cho nghiệp vụ tuyển dụng của đề tài.

Ngưỡng cosine **không phải phần trăm xác suất đáp ứng JD**. `0,72` không có nghĩa “chắc đúng 72%”. “Tốt nhất” chỉ có nghĩa theo metric, tập dữ liệu, phiên bản và lưới ứng viên đã nêu.

## 3. Đúng vị trí cần hiệu chỉnh trong hệ thống

Alias, capability, phrase và token rules được xét trước semantic. Một tiêu chí khớp bằng alias không phải vượt ngưỡng cosine. Các yêu cầu ngoại ngữ, số năm, tên sản phẩm hoặc điều kiện bị guard chặn cũng không trở thành khớp chỉ vì hạ ngưỡng.

Trong `match_detail`, score semantic dùng ra quyết định là **giá trị lớn nhất** qua các query gốc/canonical và các đoạn bằng chứng do `candidate_spans` tạo ra. Vì vậy không được chỉ đo cosine của hai chuỗi gốc rồi gọi đó là đánh giá đúng pipeline. Script mới ghi nhận các lần gọi model ngay trong đường chạy production và dùng score trước khi làm tròn.

Quy tắc:

```text
Nếu một rule phía trước đã khớp: giữ nguyên kết quả.
Nếu bị chặn trước semantic: ngưỡng không thay đổi được kết quả.
Nếu được phép chạy semantic: khớp khi max_cosine >= threshold.
```

Tool từ chối chạy nếu backend semantic không có thật hoặc trả score không hợp lệ. Không gọi fallback chỉ có rule là một lần hiệu chỉnh MiniLM thành công.

## 4. Dữ liệu và thứ tự nghiên cứu

| Tập | Quy mô | Cách dùng |
|---|---:|---|
| [Tiêu chí ngắn](../../src/scoring/tests/fixtures/semantic_threshold_terms.json) | 120 cặp; 20 nhóm nhiệm vụ; 60 positive, 60 negative | Thực nghiệm chính, gần dạng tên tiêu chí được trích xuất |
| [Câu mô tả](../../src/scoring/tests/fixtures/semantic_threshold_qa.json) | 120 cặp với cùng bằng chứng và nhãn | Kiểm tra độ nhạy theo cách viết query |
| [Benchmark cũ](../../src/scoring/tests/fixtures/semantic_benchmark_pairs.json) | 80 cặp; 45 positive, 35 negative | Kiểm tra thăm dò trên tập đã dùng trước đây |

Hai tập 120 cặp **dùng lại cùng 120 đoạn bằng chứng**, không phải 240 hồ sơ hoặc 240 bằng chứng độc lập. Tổng số phép đối chiếu model là 320 cặp, không phải 320 ứng viên.

Mỗi nhóm có 3 positive và 3 negative. Các nhóm gồm lập kế hoạch, test case, báo lỗi, retest, phân tích yêu cầu, functional, integration, regression, API, đối soát dữ liệu, UI, exploratory, UAT, risk, load, security, automation, test data, reporting và mobile compatibility. Negative bao gồm hoạt động gần chủ đề nhưng không chứng minh đúng năng lực, không chỉ các công nghệ hoàn toàn khác nhau.

**Các câu và nhãn do AI soạn cho nghiên cứu, chưa có người gán nhãn độc lập xác nhận.** Ví dụ “thực thi test case có sẵn” được gán không chứng minh khả năng thiết kế test case. Những phân biệt này cần người đánh giá xác nhận trước khi dùng làm ground truth chính thức.

Chia nhóm bằng `random.Random(42)` trước lần chấm đầu: 12 nhóm development = 72 cặp; 8 nhóm holdout = 48 cặp. Không tách các cách diễn đạt cùng nhiệm vụ sang hai partition. Danh sách nhóm được lưu trong report.

Thứ tự thực hiện cần công bố trung thực: pilot câu mô tả được chạy trước; sau khi xem kết quả, nghiên cứu bổ sung dạng tên tiêu chí ngắn, giữ cùng group split. Do đó holdout là **tập chẩn đoán tách nhóm**, không phải một final test hoàn toàn mù. Hàm chọn ngưỡng không đọc nhãn holdout, nhưng toàn bộ quy trình nghiên cứu vẫn có giới hạn này. Không dùng kết quả trên holdout để sửa câu/nhãn hoặc tuyên bố đã đánh giá độc lập.

## 5. Tiêu chí chọn và môi trường

Chọn trên **các cặp development thực sự đi tới semantic**, nhằm đo đúng phần ngưỡng có thể tác động. Các cặp bị guard chặn hoặc đã khớp rule được báo riêng. Nếu tối ưu trên toàn bộ cặp mà không tách, độ đúng của alias/product guard có thể che chất lượng semantic.

```text
Ứng viên: 0,000; 0,001; ...; 1,000 (1.001 ngưỡng).
Mục tiêu chính: tối đa F1 trên development semantic fallback.
Nếu bằng F1: chọn Precision cao hơn.
Nếu vẫn bằng: chọn ngưỡng cao hơn.
Không dùng holdout để chọn ngưỡng.
```

`Precision = TP/(TP+FP)`, `Recall = TP/(TP+FN)`, `F1 = 2TP/(2TP+FP+FN)`. Mẫu số không có thì ghi N/A. F1 là mục tiêu cân bằng được lựa chọn cho pilot; không chứng minh chi phí công nhận nhầm và bỏ sót trong tuyển dụng bằng nhau. Nếu ưu tiên hạn chế khớp nhầm, cần chốt mục tiêu khác, chẳng hạn tối đa Recall với ràng buộc Precision, rồi hiệu chỉnh lại trên development.

Môi trường đo local:

| Thành phần | Giá trị ghi nhận |
|---|---|
| Python | 3.12.10 |
| Model logic | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` |
| FastEmbed | 0.9.1 |
| ONNX Runtime | 1.32.0, CPU |
| NumPy | 2.5.4 |
| Model cache | Qdrant `paraphrase-multilingual-MiniLM-L12-v2-onnx-Q`, snapshot `faf4aa4225822f3bc6376869cb1164e8e3feedd0` |
| Inference | Local-only; không gọi Gemini hoặc embedding API |

Lưu ý: `src/scoring/pyproject.toml` đang pin FastEmbed **0.7.4**, khác bản cài local được đo. Report lưu hash file ONNX, tokenizer, input, rubric và code. **Không chuyển kết luận sang deployment khác phiên bản/cache mà chưa chạy lại.** Tên model giống nhau chưa chứng minh backend/export giống nhau.

## 6. Kết quả thực nghiệm chính

Development có **30/72** cặp tới semantic, 1 cặp khớp rule và 41 cặp dừng trước semantic. Holdout có **33/48** cặp tới semantic, 3 cặp khớp rule và 12 cặp dừng trước semantic.

Trong phần fallback, development có 21 positive và 9 negative; holdout có 18 positive và 15 negative. Đây không phải tỷ lệ năng lực đáp ứng đại diện của ứng viên thực tế. Mẫu nhỏ và nhãn chưa được xác nhận không cho phép suy từ các tỷ lệ này sang bảo đảm xác suất đúng ngoài mẫu.

### 6.1. Ngưỡng được chọn

Các điểm lưới **0,440–0,445** đạt cùng F1 và Precision tốt nhất trên development fallback. Quy tắc hòa chọn **0,445**. Ba chữ số thập phân là độ phân giải lưới, không phải độ chính xác thống kê của một hằng số phổ quát.

| Development, chỉ 30 cặp semantic | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Ngưỡng chọn 0,445 | 20 | 3 | 1 | 6 | 86,96% | 95,24% | 90,91% |
| Mặc định 0,72 | 8 | 0 | 13 | 9 | 100% | 38,10% | 55,17% |

**F1 90,91% này chỉ thuộc phần development fallback**, không phải điểm cuối trên test hoặc accuracy toàn hệ thống.

### 6.2. Đối chiếu trên cả 48 cặp holdout

| Ngưỡng | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0,445, được chọn từ development | 13 | 7 | 11 | 17 | 65,00% | 54,17% | 59,09% |
| 0,50 | 13 | 5 | 11 | 19 | 72,22% | 54,17% | 61,90% |
| 0,60 | 12 | 3 | 12 | 21 | 80,00% | 50,00% | 61,54% |
| 0,65 | 9 | 3 | 15 | 21 | 75,00% | 37,50% | 50,00% |
| 0,72, mặc định | 9 | 2 | 15 | 22 | 81,82% | 37,50% | 51,43% |
| 0,80 | 6 | 1 | 18 | 23 | 85,71% | 25,00% | 38,71% |

Các dòng bổ sung là phân tích chẩn đoán; **không chọn lại 0,50 chỉ vì nó có F1 cao hơn trên bảng holdout**. Nếu quyết định dùng thông tin này để thiết kế phiên bản tiếp theo, tập này trở thành development và phải chuẩn bị test mới.

Xét riêng 33 cặp holdout tới semantic: tại 0,445, TP=11, FP=6, FN=7, TN=9, F1=62,86%; tại 0,72, TP=7, FP=1, FN=11, TN=14, F1=53,85%.

### 6.3. Độ ổn định và kiểm tra phụ

- Bỏ lần lượt một trong 12 nhóm development rồi chọn lại ngưỡng trên 11 nhóm còn lại cho kết quả từ **0,353 đến 0,544**; 9/12 lần chọn 0,445. Đây là độ nhạy theo nhóm, không phải khoảng tin cậy hay kết quả test độc lập.
- Với câu mô tả và cùng group split, ngưỡng chọn là **0,466**; trên 48 cặp holdout của dạng này, Precision=77,78%, Recall=87,50%, F1=82,35%. Không gộp kết quả này với tiêu chí ngắn thành một tập lớn hơn vì dùng chung bằng chứng.
- Trên benchmark cũ 80 cặp, ở 0,445: TP=33, FP=0, FN=12, TN=35, F1=84,62%; ở 0,72: TP=19, FP=0, FN=26, TN=35, F1=59,38%. Đây là tập đã được dùng để phát triển; nhiều negative là sản phẩm riêng biệt đã được guard bảo vệ. Không lấy Precision 100% của tập này để khẳng định hệ thống không khớp nhầm trong thực tế.

### 6.4. Những lỗi ngưỡng không giải quyết được

- `qa-term-case-design-04`: JD Test Case Design, bằng chứng chỉ thực thi test case có sẵn, nhưng rule vẫn công nhận. Chỉnh threshold không thay được quyết định đã có từ tầng trước.
- Có 14 positive development và 4 positive holdout dừng trước semantic. Hạ ngưỡng cũng không giúp model xét chúng; cần phân tích guard, chuẩn hóa hoặc cách gán nhãn riêng.
- `qa-term-automation-06`: bằng chứng mua giấy phép công cụ có cosine tối đa khoảng **0,7799**, nhưng không chứng minh bảo trì script automation. Cosine cao chưa chứng minh quan hệ đáp ứng.

Không sửa rule, alias hoặc đáp án sau khi quan sát các lỗi trong lần nghiên cứu này. Khi sửa chúng ở task khác, cần chạy lại hiệu chỉnh vì phân bố những cặp được chuyển tới semantic sẽ thay đổi.

## 7. Tái lập và các artifact

Từ repository root, dùng môi trường có cache model:

```powershell
$env:SCORING_MODEL_LOCAL_ONLY = '1'
.\src\anonymize\.venv\Scripts\python.exe .\src\scoring\scripts\calibrate_semantic_threshold.py --output .\data\private\results\evaluation\threshold-study-20261204\report.json --plot
```

`--plot` cần Matplotlib; lần đo dùng bản 3.10.7. Có thể bỏ `--plot` để chỉ tạo JSON. Script không cài thư viện và không sửa cấu hình production. Tham số local-only được đặt cho tiến trình shell hiện tại; model thiếu cache sẽ gây lỗi thực nghiệm, không tự tải.

Output local-only:

- `data/private/results/evaluation/threshold-study-20261204/report.json`: 1.001 dòng sweep development cho mỗi dạng query, score từng cặp, quyết định rule, so sánh ngưỡng, folds, phiên bản và SHA-256.
- `threshold-curve.png` và `threshold-curve.svg`: biểu đồ xuất độc lập từ report.
- `description-pilot.json`: bản ghi pilot trước khi bổ sung dạng tiêu chí ngắn; không được tái tạo bởi lệnh chính.

![Đường cong development và đối chiếu holdout](../../data/private/results/evaluation/threshold-study-20261204/threshold-curve.png)

Hình là output local bị Git ignore; khi clone repository mới, chạy lại lệnh để tạo hình. Không chép dữ liệu CV thật vào fixture. Các test của công cụ kiểm tra điểm biên `>=`, score chưa làm tròn, không rò nhãn holdout vào selector, chia nhóm không giao nhau, và việc từ chối backend không hoạt động.

Xác minh lần chạy cuối: **493 test extraction/scoring pass**, Ruff cho tool/test mới và `git diff --check` pass. Tool còn đối chiếu **640 quyết định** với `match_detail` chạy trực tiếp (320 cặp ở ngưỡng đã chọn và mặc định), tất cả trùng kết quả replay từ score ghi nhận. Kiểm tra SHA-256 của 7 file input/code/rubric đều khớp report. Đây là xác minh công cụ, không thay thế đánh giá đúng/sai nhãn thực tế. Structure checker vẫn báo thiếu thư mục runtime `data/private/inputs/` có từ trước; không tự tạo để làm mất cảnh báo.

Script cũ `evaluate_matching.py` cũng được bổ sung các mốc 0,72 trở lên và đổi thông báo “best” thành “exploratory” để tránh hiểu nhầm kết quả trên 80 cặp cũ là validation độc lập.

## 8. Cách chốt ngưỡng chính thức cho dự án

1. Chốt metric trước: ưu tiên hạn chế công nhận nhầm hay cân bằng Precision/Recall. Không tự đặt một hệ số chi phí rồi gọi là kết quả nghiên cứu.
2. Xác nhận CV JSON/JD JSON đúng nguồn trước khi gán nhãn đáp ứng từng yêu cầu. Lấy cả cặp gần nghĩa nhưng không đủ bằng chứng và những cặp bị guard chặn.
3. Gán nhãn trước khi xem prediction, có người thứ hai kiểm tra một phần và ghi mức đồng thuận. Dùng [protocol CV–JD](scoring-evaluation.md) đã có cho pilot QA/Tester; pilot không phải final test.
4. Chia theo CV, JD và họ khái niệm để hạn chế rò rỉ. Chỉ chọn ngưỡng trên development với model, alias, guard, tokenizer, span logic được cố định.
5. Chốt ngưỡng, sau đó mới chấm test giữ riêng; báo TP/FP/FN/TN, Precision/Recall/F1 theo nhóm và MAE nếu đánh giá điểm CV–JD. Chưa có nhãn độc lập thì kết luận là chưa xác nhận, không điền một con số accuracy giả định.

## 9. Đoạn có thể đưa vào báo cáo

> Đề tài hiệu chỉnh ngưỡng quyết định của bước so khớp ngữ nghĩa bằng cách tối đa F1 trên các cặp development được phép đi tới model. Ngưỡng được khảo sát từ 0 đến 1 với bước 0,001; các rule và model được giữ cố định. Pilot sử dụng 120 cặp tiêu chí ngắn và bằng chứng tổng hợp, chia theo 20 nhóm nhiệm vụ thành 72 cặp development và 48 cặp chẩn đoán giữ riêng. Ngưỡng được chọn là 0,445, đạt F1 90,91% trên 30 cặp development semantic fallback. Trên toàn bộ 48 cặp giữ riêng, Precision, Recall và F1 lần lượt là 65,00%, 54,17% và 59,09%. Do nhãn do AI soạn và tập giữ riêng chưa phải final test mù, kết quả chưa đủ xác nhận ngưỡng tối ưu khi triển khai. Cấu hình 0,72 hiện tại được giữ tạm thời trong khi chuẩn bị dữ liệu có nhãn xác nhận. Phương pháp lựa chọn điểm cắt tham khảo [R1, R2].

Giữ đầy đủ các hạn chế khi trích; không chỉ trích riêng “F1 90,91%”.

## Tài liệu tham khảo

- **[R1]** Scikit-learn, [Tuning the decision threshold for class prediction](https://scikit-learn.org/stable/modules/classification_threshold.html), đặc biệt phần chọn metric và validation.
- **[R2]** Sentence Transformers, [BinaryClassificationEvaluator](https://www.sbert.net/docs/package_reference/sentence_transformer/evaluation.html#sentence_transformers.evaluation.BinaryClassificationEvaluator).
- **[R3]** Sentence Transformers, [Model card: paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2).

Ngày truy cập: 04/12/2026. Nguồn cung cấp cơ sở phương pháp/model; số ngưỡng và metric trong tài liệu này là kết quả thực nghiệm local của dự án, không phải số được công bố trong các nguồn trên.
