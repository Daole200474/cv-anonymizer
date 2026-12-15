# Mở rộng dữ liệu xác nhận ngưỡng semantic

> **Cập nhật cấu hình 14/12/2026:** Tài liệu dưới đây ghi lại nghiên cứu trước đó; các mốc 0,72 hoặc 0,50 là cấu hình/kết quả tại thời điểm nghiên cứu, không phải mặc định hiện tại. Mã nguồn hiện dùng **0,70**, được chọn theo F1 micro cao nhất sau khảo sát 0,50–0,70 (bước 0,05) trên 330 cặp với rubric tham chiếu tự động. Xem [thực nghiệm mới và giới hạn](scoring-evaluation.md#10-thực-nghiệm-5-tầng-và-lựa-chọn-ngưỡng-trên-330-cặp).

Ngày chuẩn bị: **04/12/2026**. Cần tăng dữ liệu đại diện, chất lượng nhãn và số CV/JD độc lập. Sinh thêm nhiều câu bằng cùng AI không tự xác nhận ngưỡng tốt cho thực tế.

Theo chỉ đạo tiếp theo của Đạo, đã chạy [pilot Gemini giới hạn 15 CV](gemini-threshold-pilot.md) trên một phần development/calibration. Nhãn vẫn chưa được người xác nhận; không gộp kết quả đó vào bảng ground truth của gói lớn.

## 1. Gói dữ liệu local đã chuẩn bị

Đạo đã cho phép đọc `data/private/cv/extracted/`; JD raw đã được phép dùng ở task trước. Công cụ không gọi Gemini, Ollama hoặc model so khớp, không đọc `.env` và không đưa nội dung hồ sơ ra terminal. Chỉ import bộ tách section local, với `LLM_ENV_ONLY=1` để chặn cơ chế tự tìm `.env`.

Gói sử dụng: `data/private/results/evaluation/threshold-corpus-20261204-v3/`. Các bản không có hậu tố `v3` là bản chuẩn bị trước.

| Hạng mục | Số lượng |
|---|---:|
| CV JSON có cấu trúc hồ sơ tìm thấy | 117 |
| CV record sau loại id/fingerprint trùng và hồ sơ quá ít bằng chứng | 112 |
| JD raw được khảo sát | 182 |
| JD có phần qualification nhận diện được | 171 |
| JD sau loại template trùng/gần trùng | 166 |
| CV chọn vào gói | **90** |
| JD chọn vào gói | **60** |
| Cặp CV–JD được phân công | **270** |
| Đơn vị nguồn từ yêu cầu/nhiệm vụ của 60 JD | **1.174** |
| Lượt đối chiếu đơn vị nguồn với CV | **5.124** |
| Nhãn đáp án đã được người xác nhận | **0** |

**5.124 lượt nguồn không phải 5.124 tiêu chí scoring đã xác nhận.** Một câu có thể chứa nhiều điều kiện, chỉ là soft skill hoặc không thuộc semantic. Cần chuẩn hóa mới biết số requirement thực sự. Chưa tính accuracy hay chọn ngưỡng mới từ gói này.

## 2. Lấy mẫu và tránh rò rỉ

Chọn phân tầng theo họ vai trò, seed 42, không dùng score hay prediction. CV cùng `document_id` hoặc cùng fingerprint kỹ thuật bị gộp, giữ phiên bản có mtime mới nhất. Đây chưa phải xác minh danh tính: hai bản của cùng người có cả id và nội dung khác nhau vẫn có thể lọt. Không đọc mapping PII để xử lý; cần kiểm tra thêm từ nguồn đã được phép dùng.

JD được loại trùng dựa trên yêu cầu/nhiệm vụ: trùng chính xác hoặc Jaccard word trigram từ 0,85. Đây là heuristic loại template, **không phải ngưỡng semantic**; cần kiểm tra các bản gộp trước nghiên cứu chính thức.

| Partition | CV record | JD | Cặp CV–JD | Mục đích |
|---|---:|---:|---:|---|
| Development | 52 | 36 | 156 | Sửa parser, alias, guard và hướng dẫn nhãn |
| Calibration | 17 | 12 | 51 | Chọn ngưỡng sau khi khóa code/rules/model |
| Final test | 21 | 12 | 63 | Đánh giá sau khi khóa ngưỡng |

Không dùng chung mã CV hoặc JD giữa các partition. Không chia ngẫu nhiên từng dòng requirement vì nhiều dòng thuộc cùng hồ sơ có tương quan. Tham khảo nguyên tắc giữ nhóm độc lập của [scikit-learn GroupKFold](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupKFold.html); tool này chia trực tiếp cả CV và JD, không gọi lớp đó.

Mỗi CV được ghép tối đa 3 JD cùng partition: ưu tiên tối đa 2 JD cùng họ vai trò rồi thêm JD khác. Có 182 cặp cùng họ và 88 cặp khác họ. **Cùng vai trò không tự là matched; khác vai trò không tự là negative.** Phải chấm từng yêu cầu theo bằng chứng.

CV chọn gồm 25 QA, 26 Frontend, 15 Fullstack, 8 Backend và 16 Other. JD gồm 10 cho mỗi họ QA, Frontend, Backend, Fullstack, Data và Other. Họ vai trò do heuristic tạo, chưa phải nhãn chuyên gia. Không có CV được heuristic xếp riêng vào Data; chưa thể khẳng định Recall cho ứng viên Data chuyên biệt. Báo độ phủ và metric từng miền, không chỉ số tổng.

Đây là mẫu phân tầng chủ động, không phải mẫu ngẫu nhiên đại diện tỷ lệ hồ sơ ngoài thực tế. Tỷ lệ cùng/khác họ vai trò cũng là lựa chọn thiết kế; không diễn giải metric gộp thành hiệu năng toàn thị trường nếu chưa có phân bố mục tiêu và cách cân đối tương ứng.

## 3. Tạo ground truth

### Xác nhận tiêu chí JD

Mở `jd-normalization.json`, đối chiếu `source_units`, tạo các yêu cầu độc lập trong `atomic_requirements`. Giữ AND/OR, priority và nguồn; không tự biến ví dụ minh họa thành bắt buộc. Đơn vị không dùng phải có lý do ở `excluded_units`.

Ví dụ cấu trúc tổng hợp:

```json
{
  "confirmed": true,
  "atomic_requirements": [
    {"id": "api-testing", "name": "API Testing", "criterion": "skills",
     "priority": "required", "source_unit_ids": ["q-001"]}
  ],
  "excluded_units": [{"id": "q-002", "reason": "Không phải yêu cầu năng lực"}]
}
```

Chỉ xác nhận sau khi đã kiểm tra, không thay cờ đồng loạt. Nguồn hiện là tách section bằng rule, **chưa được trích lại bằng Gemini hoặc xác nhận JD extraction đúng hoàn toàn**. CV cũng có thể thuộc nhiều phiên bản extractor; cần xác nhận bằng chứng trước khi quy lỗi cho matching.

### Xuất phiếu chấm độc lập

Sau khi mọi JD đã xác nhận:

```powershell
.\src\extract\.venv\Scripts\python.exe src/scoring/scripts/prepare_threshold_corpus.py --materialize --output data/private/results/evaluation/threshold-corpus-20261204-v3
```

Tool xuất `annotation-cases.jsonl`, `reviewer-a.jsonl`, `reviewer-b.jsonl`. Hai phiếu đều trống, không chứa prediction/cosine/nhãn AI. CV kỹ thuật ở `cv/CV-xxx.json`; snapshot bỏ các field định danh như tên, công ty, tên trường, nhưng **vẫn là dữ liệu private**, không được commit hoặc chia sẻ ra ngoài.

Tool từ chối JD chưa xác nhận, câu nguồn bị bỏ sót, requirement thiếu nguồn, id trùng, snapshot thiếu hoặc file nhãn đã tồn tại. Kiểm soát này chỉ thuộc **thực nghiệm offline**, không chặn luồng sản phẩm.

### Gán nhãn và đối chiếu

- `matched`: có bằng chứng đáp ứng đầy đủ.
- `not_matched`: có bằng chứng rõ nhưng dưới điều kiện yêu cầu.
- `not_evidenced`: chưa đủ bằng chứng, không kết luận ứng viên không biết.

Ghi field và trích bằng chứng tối thiểu. Không dùng điểm hệ thống để chốt đáp án. Nếu dùng AI local đề xuất ở một nghiên cứu khác, vẫn phải giữ nguồn nhãn và xác nhận của người trước khi gọi là ground truth.

Ưu tiên hai người chấm độc lập toàn final test. Nếu không đủ nguồn lực, người thứ hai kiểm tra một mẫu ngẫu nhiên phân tầng, gồm cả dòng đồng ý và bất đồng; công bố tỷ lệ kiểm tra, đồng thuận trước phân xử và cách phân xử. Không gọi nhãn sinh viên là nhãn chuyên gia khi chưa có chuyên gia tham gia. Không bỏ các cặp khó chỉ vì model so sai.

## 4. Bao nhiêu mẫu mới đáng tin hơn?

Không có số CV cố định đảm bảo ngưỡng đúng. Precision cần đủ mẫu trong **quyết định model công nhận**; Recall cần đủ **positive theo đáp án**. Có 1.000 dòng nhưng chỉ 15 quyết định công nhận thì Precision vẫn được ước lượng từ 15 dòng.

Minh họa Wilson hai phía 95% dưới giả định Bernoulli độc lập, theo [NIST: Confidence intervals](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm):

| TP / (TP+FP) | Precision quan sát | Khoảng Wilson 95% |
|---|---:|---:|
| 9/11 | 81,82% | 52,30%–94,86% |
| 90/100 | 90,00% | 82,56%–94,48% |
| 360/400 | 90,00% | 86,67%–92,57% |
| 190/200 | 95,00% | 91,04%–97,26% |

Đây là ví dụ tính toán, **không phải metric của corpus mới**. Dòng 9/11 trùng số đếm pilot, nhưng không tạo ra khoảng tin cậy hợp lệ về hiệu năng thật vì nhãn AI chưa xác nhận và mẫu cùng nhóm không độc lập.

Công thức lập kế hoạch xấp xỉ khi giả định độc lập: `n = z² × p(1-p) / e²`, với `z=1,96`. Nếu dự kiến `p≈0,9`, sai số khoảng ±5 điểm phần trăm cần 139 quyết định đúng loại mẫu cần đo; ±3 điểm cần 385. Nếu chưa biết p, chọn `p=0,5` bảo thủ: tương ứng khoảng 385 và 1.068.

Đây **không phải số CV**, không được áp dụng nguyên xi cho các dòng cùng CV/JD. Tương quan làm số thông tin độc lập thấp hơn số dòng. Cần công bố CV/JD/requirement counts và cách đánh giá bất định có tính đến cụm, ví dụ bootstrap nhiều chiều. Không báo Wilson theo từng dòng như thể mọi dòng độc lập.

Cơ sở tham khảo cho dữ liệu có hai chiều phụ thuộc là Art B. Owen, [The pigeonhole bootstrap](https://arxiv.org/abs/0712.1111), *Annals of Applied Statistics*, 2007, DOI 10.1214/07-AOAS122. Bài báo xét lấy mẫu lại hàng/cột trong dữ liệu crossed random effects. Vận dụng vào CV/JD cần nêu giả định và kiểm tra riêng cho metric dùng; công cụ chuẩn bị hiện tại **chưa triển khai hoặc báo khoảng tin cậy bootstrap**.

Mục tiêu coverage thực dụng: vài trăm positive và negative **có nhãn xác nhận trong nhánh semantic** ở calibration/test, trên nhiều CV/JD. Không đếm alias matches để làm mẫu semantic có vẻ lớn. Đây là mục tiêu lập kế hoạch, không phải điều kiện đủ đã được chứng minh cho corpus này.

## 5. Chốt ngưỡng chính thức

1. Chốt mục tiêu trước: F1 hay ưu tiên Precision. Muốn công bố Precision từ 90% phải xét cả bất định, không chỉ trung bình quan sát.
2. Khóa model/tokenizer/span logic/alias/guard sau development. Dùng cùng phiên bản với môi trường áp dụng; pilot đã có chênh FastEmbed local 0.9.1 và pin 0.7.4.
3. Chọn ngưỡng chỉ trên calibration, kiểm tra độ ổn định bằng các khối CV/JD ở đó. Không dùng nhãn final test để chọn.
4. So requirement với **toàn bộ bằng chứng CV được phép dùng**, đúng production. Không chọn trước một field thuận lợi theo đáp án rồi chỉ đo field đó.
5. Báo toàn hybrid và riêng semantic; tách lỗi alias/rule, guard và threshold. Threshold không sửa được lỗi ở tầng trước.
6. Chấm final test sau khi khóa; báo TP/FP/FN/TN, Precision/Recall/F1, theo miền và bất định theo cụm. Nếu kết quả kém, giữ báo cáo và dùng final test mới cho phiên bản sửa tiếp.

Không thêm mẫu tuần tự tới khi metric đẹp rồi dừng. Khi thiếu coverage, lập trước một đợt lấy mẫu cố định mới, giữ nguyên kết quả đợt cũ.

## 6. Tái lập và trạng thái

Tạo gói ở đường dẫn mới dưới `data/private/results/evaluation/`, với quyền đọc dữ liệu tương ứng:

```powershell
.\src\extract\.venv\Scripts\python.exe src/scoring/scripts/prepare_threshold_corpus.py --cv-dir data/private/cv/extracted --jd-dir data/private/jd/raw --cv-limit 90 --jd-limit 60 --pairs-per-cv 3 --seed 42 --output data/private/results/evaluation/threshold-corpus-new-run
```

Manifest ghi source path/hash local, seed, partition và hash script. Nếu nguồn/mtime thay đổi, mẫu có thể đổi; dùng snapshot và manifest đã khóa cho cùng thực nghiệm.

Gói `v3` gồm `manifest.json`, `summary.json`, `assignments.json`, `jd-normalization.json`, `cv/`. Đã xác minh 270 id phân công không trùng, mã CV/JD không giao giữa partition và hash script khớp manifest. **501 test extraction/scoring pass**, Ruff/diff check pass. Structure checker vẫn báo thư mục runtime `data/private/inputs/` chưa tồn tại.

Đã mở rộng **dữ liệu nguồn thực local** và chuẩn bị gán nhãn có kiểm soát. **Chưa có calibration chính thức trên nhãn người và chưa có ngưỡng mới được xác nhận.** Kết quả [pilot cũ](semantic-threshold-study.md) giữ nguyên phạm vi đã công bố. Bước tiếp theo là xác nhận tiêu chí và gán nhãn, không sinh thêm câu rồi gọi là accuracy thực tế.
