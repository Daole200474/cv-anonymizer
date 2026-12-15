# Lựa chọn và kiểm chứng alias cho so khớp CV–JD

> **Cập nhật cấu hình 14/12/2026:** Tài liệu dưới đây ghi lại nghiên cứu trước đó; các mốc 0,72 hoặc 0,50 là cấu hình/kết quả tại thời điểm nghiên cứu, không phải mặc định hiện tại. Mã nguồn hiện dùng **0,70**, được chọn theo F1 micro cao nhất sau khảo sát 0,50–0,70 (bước 0,05) trên 330 cặp với rubric tham chiếu tự động. Xem [thực nghiệm mới và giới hạn](scoring-evaluation.md#10-thực-nghiệm-5-tầng-và-lựa-chọn-ngưỡng-trên-330-cặp).

Ngày kiểm tra nguồn và thực nghiệm: **04/12/2026**. Phạm vi: thuật ngữ CNTT, ưu tiên QA/Testing. Đây là tài liệu kỹ thuật và thực nghiệm development; chưa phải chứng minh độ chính xác trên thị trường tuyển dụng.

## 1. Kết luận lựa chọn

Khuyến nghị **từ điển khái niệm có nguồn**, kết hợp ESCO, tài liệu ISTQB và tài liệu chính thức của từng công nghệ. ESCO cung cấp cách tổ chức nhãn thay thế theo khái niệm [S1]; ISTQB và hãng cung cấp bằng chứng cụ thể cho từng cặp. O*NET bổ sung tên nghề và công nghệ [S4], nhưng không biến mọi công nghệ cùng nghề thành đồng nghĩa.

Đây là lựa chọn về khả năng kiểm chứng, chạy local và bảo trì, **không phải kết luận ESCO có accuracy cao nhất**. Chưa có thực nghiệm đối chứng giữa các bộ từ điển trên một tập CV–JD độc lập của dự án.

| Nguồn | Dùng trong dự án | Giới hạn |
|---|---|---|
| ESCO [S1–S3] | Nền cho concept, nhãn chính và nhãn thay thế; lưu URI khi nhập một khái niệm thực tế | Danh sách ngôn ngữ công bố chưa có tiếng Việt; không gán URI bằng suy đoán |
| ISTQB CTFL [S5] | Xác nhận thuật ngữ và ranh giới QA/Testing | Không phải từ điển mọi lĩnh vực CNTT |
| Tài liệu hãng [S6–S12] | Tên chính thức, viết tắt, tên gọi khác và loại công cụ | Quan hệ sản phẩm/nhóm không tự chứng minh năng lực người dùng |
| O*NET [S4] | Gợi ý tên vai trò và công nghệ cần khảo sát | Cùng mã nghề hoặc cùng nhóm chưa đủ để gộp alias |
| CV/JD và đề xuất AI | Phát hiện cách viết còn thiếu | Chỉ là nguồn ứng viên; cần kiểm chứng trước khi đưa vào alias |

ESCO có các định dạng tải dữ liệu để triển khai local [S3]. **Lần nghiên cứu này chưa tải/nhập toàn bộ ESCO hoặc O*NET**, nên không tuyên bố bảng đang dùng đã có độ phủ của hai bộ đó. Khi tái phân phối dữ liệu, ghi phiên bản, nguồn và giấy phép tương ứng; O*NET có hướng dẫn attribution tại [S14].

## 2. Phải phân loại quan hệ trước khi thêm

W3C SKOS phân biệt nhãn (`prefLabel`, `altLabel`, `hiddenLabel`) với quan hệ giữa các concept. `exactMatch` có tính bắc cầu; `closeMatch` không được khai báo bắc cầu [S13]. Dự án vận dụng sự phân biệt này; không tuyên bố engine hiện tại là một bộ suy luận SKOS đầy đủ.

| Quan hệ | Cách lưu/so khớp đề xuất | Ví dụ |
|---|---|---|
| Cùng khái niệm, khác nhãn | `aliases`; hai chiều sau chuẩn hóa | Golang và Go |
| Khả năng chung và công cụ cụ thể | `capability_groups`; có hướng | JD API Testing Tool nhận Postman |
| Thành viên của bộ sản phẩm | Nhóm riêng kèm policy scoring | JD Office chung nhận Excel theo policy dự án |
| Chỉ liên quan/gần nghĩa | Không nối vào chuỗi alias | SQL và PostgreSQL |
| Khác loại: vai trò, kỹ năng, sản phẩm, chứng chỉ | Giữ concept riêng; xét bằng chứng theo loại | Manual Tester là vai trò, Manual Testing là kỹ năng |

Chỉ các alias thực sự cùng khái niệm mới được nối chuỗi `A = B = C`. Không lấy một cạnh “liên quan” hoặc “thuộc nhóm” làm cạnh tương đương. Hệ số cosine cao cũng không phải bằng chứng hai từ là cùng khái niệm.

Ví dụ Office: Microsoft xác nhận Excel là ứng dụng trong Office [S10]. Việc chấp nhận Excel cho yêu cầu Office chung là **policy của dự án**, không phải kết luận của Microsoft rằng biết Excel là thành thạo cả bộ Office. JD đòi cụ thể Word hoặc Excel nâng cao vẫn cần bằng chứng tương ứng.

## 3. Các alias có bằng chứng cụ thể

| Hai cách gọi | Bằng chứng | Tình trạng |
|---|---|---|
| Go; Golang | Go FAQ, mục tên ngôn ngữ [S6] | Đã có |
| PostgreSQL; Postgres | Chính sách tên dự án [S7] | Đã có |
| Kubernetes; K8s | Kubernetes Overview [S8] | Đã có |
| defect; bug | CTFL §1.2.3, trang 17 [S5] | Đã có |
| user acceptance testing; UAT | CTFL §2.2.1, trang 29 [S5] | Đã có |
| component testing; unit testing | CTFL §2.2.1, trang 29 [S5] | Bổ sung lần này |
| component integration testing; unit integration testing | CTFL §2.2.1, trang 29 [S5] | Bổ sung lần này |
| black-box test technique; specification-based test technique | CTFL §4.1, trang 39 [S5] | Bổ sung lần này, dạng số ít |
| white-box test technique; structure-based test technique | CTFL §4.1, trang 39 [S5] | Bổ sung lần này, dạng số ít |
| Transact-SQL; T-SQL | Microsoft Reference [S9] | Chưa sửa vì vướng mapping cũ |

Các trang nêu trên là số trang in trên PDF. Dạng số ít của tên kỹ thuật được chuẩn hóa từ tên nhóm số nhiều trong tài liệu. Không suy từ một kỹ thuật sang toàn bộ phương pháp kiểm thử nếu không có bằng chứng.

Các cặp Việt–Anh như `Thiết kế ca kiểm thử` và `Test Case Design` được ghi riêng là **bản dịch/ánh xạ của dự án**. ESCO chỉ hỗ trợ cơ sở tổ chức nhãn; [S1] không phải bằng chứng rằng ESCO cung cấp chính các bản dịch này. Bản không dấu được quản lý như biến thể có kiểm soát; không xóa dấu mọi văn bản để rồi gộp các từ vốn khác nghĩa.

## 4. Bằng chứng hiện trạng và điểm cần xử lý

Trước nghiên cứu, bảng đang làm việc có **1.039 alias, 69 nhóm và 204 thực thể phân biệt**, bao gồm bổ sung Office từ task trước. Lần này thêm đúng **4 alias** có nguồn [S5], thành **1.043 alias**. Không sửa mapping cũ, nhóm, entity guard hoặc ngưỡng semantic `0,72`.

Fixture [alias_evidence_cases.json](../../src/scoring/tests/fixtures/alias_evidence_cases.json) có **33 cặp tổng hợp**: 10 cặp có nhãn tương đương từ nguồn trực tiếp, 9 cặp phân biệt dựa trên định nghĩa nguồn, 10 cặp policy có hướng, 4 cặp dịch Việt–Anh của dự án. Mỗi cặp ghi nguồn, vị trí và loại căn cứ; 10 cặp policy còn có nhãn đáp ứng yêu cầu riêng. **Nhãn do tác giả thực nghiệm xây dựng, chưa được người đánh giá độc lập xác nhận.**

Chạy bằng [audit_alias_evidence.py](../../src/scoring/scripts/audit_alias_evidence.py), tắt semantic để cô lập rules. Phép thử alias là bằng nhau sau canonicalization; phép thử đáp ứng yêu cầu là kết quả `match_detail`. Hai loại nhãn không bị gộp làm một.

| Cấu hình | TP | FP | FN | TN | Precision alias | Recall alias | F1 alias |
|---|---:|---:|---:|---:|---:|---:|---:|
| Chỉ chuẩn hóa NFKC/chữ thường/khoảng trắng | 0 | 0 | 14 | 19 | N/A | 0% | 0% |
| Bảng trước 4 bổ sung | 9 | 4 | 5 | 15 | 69,23% | 64,29% | 66,67% |
| Sau 4 bổ sung có nguồn | 13 | 4 | 1 | 15 | 76,47% | 92,86% | 83,87% |

Số kiểm tra quan hệ alias đạt tăng **24/33 thành 28/33**; kiểm tra có hướng đạt **10/10** ở cả hai lần. Tập được chọn để khảo sát các quan hệ cụ thể, không lấy mẫu ngẫu nhiên; baseline chữ giống nhau cố ý không giải quyết synonym. Số liệu trên **không phải accuracy CV–JD, không đo MiniLM, không phải ablation của toàn pipeline và không chứng minh đạt trên 90%**. Sau khi dùng tập này để chỉnh alias, nó là development/regression set, không được đổi tên thành test độc lập.

Năm kiểm tra còn chưa đạt:

| Mã | Hiện trạng | Khuyến nghị; chưa áp dụng vì cần thay mapping cũ |
|---|---|---|
| A04, N04 | T-SQL về SQL Server, nhưng Transact-SQL chưa về cùng concept ngôn ngữ | Tách ngôn ngữ khỏi sản phẩm [S9] |
| N01, N02 | QA, QC và Software Testing cùng về `qa` | Tách nghĩa theo CTFL §1.2.2 [S5]; nếu cần nhóm tuyển dụng rộng, thể hiện bằng policy |
| N03 | Test Case về Test Case Design | Tách sản phẩm tài liệu khỏi hoạt động tạo tài liệu, CTFL §1.4 [S5] |

Đây là bằng chứng **chưa thể gọi toàn bộ bảng hiện tại là bộ alias đã được xác minh**. Giữ nguyên các mapping này để tuân thủ yêu cầu bổ sung, không thay thế; không giấu lỗi bằng cách đổi nhãn đáp án. Các policy trước đây như chấp nhận ngành liên quan vẫn giữ nguyên và không được mô tả như synonym từ nguồn bên ngoài.

## 5. Quy tắc thêm alias để tăng độ phủ có kiểm chứng

1. Thu thập ứng viên từ lỗi thực tế; lưu nguyên cụm và ngữ cảnh đã loại PII.
2. Chọn concept và loại thực thể. Khi dùng ESCO thực tế, lưu đúng URI và phiên bản tra được, không chỉ tên hiển thị.
3. Tra nguồn ưu tiên: định nghĩa chuẩn hoặc tài liệu của bên sở hữu công nghệ. URL phải đi kèm mục/trang và mệnh đề mà nguồn thực sự hỗ trợ.
4. Phân loại `equivalent_label`, `broader`, `member_of`, `related` hoặc `ambiguous`; chỉ loại đầu vào alias. Vai trò/kỹ năng và sản phẩm/chức năng cần giữ loại riêng.
5. Thêm theo kiểu bổ sung. Nếu một cách viết đã trỏ sang nghĩa khác, ghi xung đột; không ghi đè chỉ vì AI đề xuất. Không nhập mọi kỹ năng vào `distinct_entities` vì điều đó có thể chặn semantic.
6. Kiểm tra hai chiều của synonym, chiều ngược của capability, phủ định, kỹ năng đặc thù và hai sản phẩm cùng nhóm. Kiểm tra mapping cũ trước/sau.
7. Dùng corpus giữ riêng để đo cuối cùng. Chia theo concept/họ alias và CV/JD, tránh cùng một họ xuất hiện cả tập chỉnh và tập test.

Metadata đề xuất cho bản ghi bằng chứng, chưa phải schema runtime mới:

```json
{
  "concept_id": "local:unit-testing",
  "label": "component testing",
  "canonical_label": "unit testing",
  "entity_type": "skill",
  "relation": "equivalent_label",
  "language": "en",
  "source_id": "ctfl",
  "locator": "2.2.1, printed page 29",
  "source_version": "4.0.1",
  "checked_date": "2026-12-04",
  "label_basis": "explicit_source"
}
```

Không đặt confidence `0,9` hoặc trọng số synonym tùy ý. Với alias tương đương đã kiểm chứng, engine dùng rule xác định. Nếu muốn semantic hoặc partial credit, cần một policy riêng được đo trên development set. Chọn ngưỡng theo mục tiêu đã chốt, ví dụ ưu tiên Precision; báo đồng thời Recall/F1, số nhãn và false positive. Chỉ chốt ngưỡng sau đó đánh giá một lần trên test giữ riêng, theo [quy trình thực nghiệm CV–JD](scoring-evaluation.md). Chưa có căn cứ thực nghiệm để gọi `0,72` là ngưỡng tối ưu.

Metadata ở đây chỉ phục vụ truy vết tài liệu; không thêm bước review chặn extraction/scoring.

## 6. Tái lập

Từ repository root, tạo báo cáo local có hash của fixture, rubric, matcher và script:

```powershell
.\src\extract\.venv\Scripts\python.exe .\src\scoring\scripts\audit_alias_evidence.py --output .\data\private\results\evaluation\alias-evidence-20261204\report.json
.\src\extract\.venv\Scripts\python.exe -m pytest src/scoring/tests -o addopts='' -q --tb=short
```

Báo cáo runtime nằm ngoài Git. Lệnh audit không tải model, không gọi Gemini và không đọc CV/JD private. Exit code 0 nghĩa công cụ chạy thành công; xem `unresolved_ids` để biết kiểm tra còn sai, không coi exit code là chứng nhận mọi alias đúng. Kết quả trước bổ sung được lưu local ở `before-additions.json` cùng thư mục; chỉ báo cáo hiện tại được tái tạo bởi lệnh trên.

Kiểm tra hồi quy sau bổ sung: **485 test extraction/scoring và 17 test UI so sánh/JD pass**; Ruff cho script và test audit pass. Đã kiểm tra giữ nguyên 1.039 mục alias trước nghiên cứu và kết quả chuẩn hóa của 1.150 chuỗi tên cũ. Đây là kiểm tra tương thích, không xác nhận mọi mapping cũ đúng nghĩa. Structure checker còn báo thư mục runtime `data/private/inputs/` chưa tồn tại; không tự tạo dữ liệu hoặc thư mục chỉ để bỏ qua cảnh báo. Không đọc CV thật trong thực nghiệm này.

## 7. Đoạn có thể sử dụng trong báo cáo khóa luận

> Đề tài xây dựng từ điển thuật ngữ có kiểm soát để chuẩn hóa các cách viết tương đương trước khi so khớp CV và JD. Thiết kế tham khảo nhãn thay thế của ESCO và phân biệt nhãn với quan hệ khái niệm của SKOS [S1, S13]. Các tên công nghệ và thuật ngữ kiểm thử được đối chiếu tài liệu chính thức; bản dịch Việt–Anh được ghi là ánh xạ của đề tài. Quan hệ giữa khả năng chung và công cụ cụ thể được biểu diễn có hướng, tách khỏi alias. Thử nghiệm development gồm 33 cặp kiểm tra đạt 28 cặp về tương đương nhãn sau bổ sung bốn alias có nguồn; 10 kiểm tra có hướng đạt yêu cầu. Kết quả chỉ phản ánh bộ kiểm tra tổng hợp đã công bố, chưa chứng minh độ chính xác trên CV–JD độc lập.

Giữ nguồn, phạm vi và hạn chế khi trích đoạn; không đổi “development” thành “test thực tế”.

## 8. Tài liệu tham khảo

- **[S1]** European Commission, [ESCO: Non-preferred term](https://esco.ec.europa.eu/en/about-esco/escopedia/escopedia/non-preferred-term).
- **[S2]** European Commission, [ESCO languages](https://esco.ec.europa.eu/en/about-esco/escopedia/escopedia/esco-languages).
- **[S3]** European Commission, [Download ESCO Dataset](https://esco.ec.europa.eu/en/use-esco/download).
- **[S4]** National Center for O*NET Development, [O*NET Database](https://www.onetcenter.org/database.html), các mục tên nghề và software skills; trang được kiểm tra hiển thị phiên bản 31.0, chưa nhập dữ liệu này vào dự án.
- **[S5]** ISTQB, [Certified Tester Foundation Level Syllabus v4.0.1](https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf), 15/09/2024.
- **[S6]** The Go Authors, [Go FAQ: Go or Golang?](https://go.dev/doc/faq#go_or_golang).
- **[S7]** PostgreSQL Global Development Group, [Project Name](https://www.postgresql.org/about/policies/project-name/).
- **[S8]** Kubernetes Authors, [Overview](https://kubernetes.io/docs/concepts/overview/).
- **[S9]** Microsoft, [Transact-SQL Reference](https://learn.microsoft.com/en-us/sql/t-sql/language-reference?view=sql-server-ver17).
- **[S10]** Microsoft, [Office Home 2024](https://www.microsoft.com/en-us/microsoft-365/p/office-home-2024/CFQ7TTC0PQVJ).
- **[S11]** Postman, [API Testing](https://www.postman.com/api-platform/api-testing/).
- **[S12]** GitHub, [About GitHub Copilot](https://docs.github.com/en/copilot/get-started/about-github-copilot).
- **[S13]** W3C, [SKOS Simple Knowledge Organization System Reference](https://www.w3.org/TR/skos-reference/), 18/08/2009, các mục 5, 8, 10.
- **[S14]** O*NET Resource Center, [Database Content License](https://www.onetcenter.org/license_db.html).

Ngày truy cập các nguồn: 04/12/2026. Các URL là bằng chứng cho nội dung nêu cụ thể, không chứng nhận mọi alias khác trong repository.
