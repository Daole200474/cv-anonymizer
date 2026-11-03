# So sánh phương pháp matching CV–JD và đề xuất cho dự án

**Ngày:** 04/11/2026  
**Phạm vi:** scoring CV đã anonymize với JD đã chuẩn hóa thành JSON  
**Baseline hiện tại:** deterministic rubric, so sánh chuỗi sau khi chuẩn hóa chữ thường/khoảng trắng và có kiểm tra chuỗi con.

## 1. Kết luận ngắn

Không nên thay baseline bằng một mô hình embedding hoặc một LLM judge duy nhất. Phương án phù hợp nhất là **hybrid typed matching**:

1. Chuẩn hóa chuỗi và alias đã biết.
2. Gắn loại thực thể và ngữ cảnh (`skill`, `tool`, `role`, `domain`, `language`, `certification`).
3. Liên kết về taxonomy/canonical ID khi có thể, ưu tiên ESCO cho occupation và skill.
4. Dùng fuzzy matching chỉ để bắt lỗi chính tả/định dạng.
5. Dùng multilingual embedding làm fallback cho synonym/paraphrase chưa có trong alias.
6. Luôn lưu evidence, phương pháp match, confidence và lý do; không cho semantic similarity tự tạo evidence.

Baseline exact vẫn được giữ để làm mốc kiểm thử và để các match chắc chắn có thể giải thích trực tiếp.

## 2. Vấn đề của so sánh chuỗi hiện tại

Một từ có thể khác nhau về:

- **Synonym:** `QA` và `Quality Assurance`, `manual tester` và `QA tester`.
- **Biến thể viết:** `REST API`, `RESTful API`, `API testing`; `JavaScript` và `JS`.
- **Ngôn ngữ:** `kiểm thử phần mềm` và `software testing`.
- **Cấp độ khái niệm:** `SQL` là skill/ngôn ngữ truy vấn, còn `SQL Server` là hệ quản trị/công cụ liên quan.
- **Đa nghĩa:** `Java` có thể là ngôn ngữ lập trình; `QA` có thể là role hoặc skill; `Cloud` có thể là domain hoặc tool/platform.
- **Ngữ cảnh:** một mục trong `role` không nên được so như một mục trong `tools`; từ xuất hiện trong câu phủ định cũng không được tính là yêu cầu.

Vì vậy, `requirement == item` hoặc `requirement in item` chỉ phù hợp làm lớp đầu tiên. Nếu dùng nó cho toàn bộ scoring, hệ thống dễ bỏ sót synonym và tạo false positive giữa các loại thông tin khác nhau.

## 3. So sánh các phương pháp

| Phương pháp | Xử lý tốt | Hạn chế | Vai trò đề xuất |
|---|---|---|---|
| Exact + normalization | Match chắc chắn, nhanh, dễ giải thích | Không biết synonym, typo, đa ngôn ngữ | Baseline và lớp ưu tiên số 1 |
| Alias/canonical map | `QA` ↔ `Quality Assurance`, acronym và tên chuẩn | Cần duy trì từ điển; alias sai có thể gây match nhầm | Lớp chính cho role/skill/tool phổ biến |
| Normalized Levenshtein/Jaro-Winkler | Lỗi chính tả, dấu câu, viết tắt gần nhau | Không hiểu nghĩa; dễ nhầm từ ngắn | Candidate generation, ngưỡng cao, không tự kết luận semantic |
| BM25/lexical retrieval | Tìm đoạn evidence chứa từ liên quan, nhanh và minh bạch | Vẫn thiên về lexical, không hiểu synonym sâu | Lấy evidence context, không dùng làm điểm semantic cuối |
| Sentence-BERT/multilingual embeddings | Paraphrase, synonym, Việt–Anh và câu mô tả dài | Có thể over-match; khó giải thích nếu dùng đơn độc; phụ thuộc threshold | Fallback cùng `entity_type`, có threshold và margin |
| Taxonomy/entity linking (ESCO) | Canonical ID, hierarchy, quan hệ occupation–skill, giải thích được | Coverage và alias địa phương chưa đầy đủ; cần version hóa | Ưu tiên cho role/skill; lưu cả label gốc và canonical ID |
| LLM judge | Chuẩn hóa JD/CV và xử lý câu phức tạp | Không ổn định, tốn chi phí, khó tái lập, có bias | Chỉ dùng parser/normalizer offline; không tự quyết định điểm |
| Knowledge graph + hybrid retrieval | Suy luận quan hệ và giải thích đa bước | Phức tạp, cần dữ liệu/đánh giá lớn | Giai đoạn mở rộng sau khi baseline hybrid ổn định |

## 4. Phương án matching được chốt

### 4.1. Typed entity trước, similarity sau

Mỗi giá trị CV/JD nên có metadata tối thiểu:

```json
{
  "text": "QA",
  "canonical_text": "quality assurance",
  "canonical_id": null,
  "entity_type": "role",
  "section": "work_experience.role",
  "evidence_text": "Manual Tester / QA",
  "source": "cv",
  "uncertain": false
}
```

Chỉ so sánh các item cùng loại hoặc có quan hệ ontology đã được cho phép. Ví dụ `Jira` có thể match `Jira Software` trong `tools`, nhưng không match trực tiếp với `project management` trong `skills` nếu không có quan hệ được cấu hình.

### 4.2. Thứ tự các lớp match

1. **Canonical exact:** NFKC, casefold, chuẩn hóa dấu câu/khoảng trắng và alias đã kiểm duyệt.
2. **Taxonomy exact/hierarchical:** so `canonical_id`; chỉ cho phép quan hệ cha–con đã ghi rõ, không coi mọi khái niệm gần nhau là tương đương.
3. **Fuzzy string:** normalized edit distance cho typo/format; chỉ chấp nhận khi ngưỡng cao và độ dài đủ lớn.
4. **Lexical evidence:** BM25 tìm câu/đoạn chứng minh trong CV; không dùng lexical score để biến một từ liên quan thành match chắc chắn.
5. **Semantic fallback:** multilingual SBERT cosine similarity giữa các item cùng type; yêu cầu vượt threshold và có margin so với ứng viên thứ hai. Nếu chỉ đạt bằng semantic fallback thì gắn `match_method: embedding` và có thể đánh dấu `uncertain`.
6. **Unmatched:** không đủ bằng chứng thì để thiếu, không bịa và không cho điểm đạt.

Điểm semantic chỉ là tín hiệu hỗ trợ. Điểm tiêu chí cuối vẫn do rubric deterministic tính từ các match đã được ghi evidence.

### 4.3. Xử lý riêng từng tiêu chí

- **Skills/tools:** canonical ID hoặc alias trước; embedding fallback cùng type; giữ evidence sentence và proficiency nếu có.
- **Role/position:** so theo occupation taxonomy/alias; `Manual Tester` và `QA Engineer` chỉ được coi là liên quan khi mapping role được cấu hình, không tự coi là bằng nhau.
- **Experience:** dùng số năm và khoảng thời gian đã chuẩn hóa, không dùng embedding. `min_years_experience` là điều kiện số học.
- **Projects:** match tên dự án và domain/evidence mô tả; không tính mọi work experience thành project nếu JD không yêu cầu project.
- **Education/certifications:** exact/canonical trước; bằng cấp/chứng chỉ khác nhau không được coi là tương đương chỉ vì vector gần.
- **Languages:** canonical language + proficiency hierarchy; `English intermediate` không tự động bằng `English fluent`.

## 5. Công thức scoring và explainability

Với mỗi criterion đã được JD đề cập:

```text
criterion_score = must_have_coverage × must_weight
                 + nice_to_have_coverage × nice_weight
total_score = Σ(criterion_score × active_weight) / Σ(active_weight)
```

`active_weight` chỉ gồm tiêu chí JD thực sự có yêu cầu. Mỗi match phải xuất ra:

- `match_method`: `exact`, `alias`, `taxonomy`, `fuzzy`, `bm25_evidence`, `embedding`, hoặc `unmatched`;
- `similarity` và `confidence` nếu có;
- `matched_evidence` lấy từ CV;
- `missing_evidence`;
- `uncertain_evidence`;
- `must_have_status`;
- `explanation` ngắn, chỉ dựa trên dữ liệu đã lưu.

Không hiển thị radar như “điểm năng lực tuyệt đối”. Radar là **JD-derived match profile** nếu có JD; nếu không có JD chỉ hiển thị **Evidence Profile** (thống kê số lượng evidence), không gán phần trăm năng lực.

## 6. Ví dụ các cặp cần xử lý

| JD | CV | Kết luận |
|---|---|---|
| `Quality Assurance` | `QA` | Alias/canonical match, cùng `role` hoặc `skill` |
| `REST API testing` | `API testing` | Có thể match semantic/ontology nếu evidence nói rõ testing; đánh dấu phương pháp |
| `Postman` | `Jira` | Không match; đều là tool nhưng khác concept |
| `JavaScript` | `Java` | Không match mặc định; chỉ match nếu JD/CV cùng canonical concept |
| `SQL Server` | `SQL` | Related nhưng không equivalent; không cho full exact score |
| `Manual Tester` | `QA Engineer` | Role-related, cần mapping hoặc threshold riêng; không tự coi bằng nhau |
| `English - Intermediate` | `English - Fluent` | Match language, nhưng proficiency phải tính riêng |
| `3+ years` | `2 years` | Không match must-have; xử lý số học |

## 7. Đánh giá và tiêu chí chấp nhận

Trước khi thay đổi scoring production, tạo gold set synthetic từ CV anonymized và JD synthetic. Mỗi cặp nhãn:

- `exact-equivalent`;
- `related-but-not-equivalent`;
- `not-match`;
- `ambiguous`.

Đo riêng theo `entity_type`:

- precision/recall/F1 cho skill, tool, role, language, certification;
- top-1 role accuracy;
- evidence accuracy (evidence có thực sự chứa thông tin không);
- false-positive rate cho các cặp đa nghĩa;
- must-have recall và tỷ lệ ứng viên bị loại sai;
- độ ổn định khi chạy lại cùng input.

Ngưỡng embedding không được chốt chỉ bằng cảm tính. Cần chọn trên validation set và ghi lại trong config/ADR. Mọi match `embedding` hoặc `fuzzy` có confidence thấp phải xuất `uncertain` để reviewer kiểm tra.

## 8. Rủi ro và kiểm soát

- Embedding ranker có thể over-match hoặc bị thao túng bởi nội dung làm tăng similarity; luôn hiển thị evidence và không dùng toàn CV/JD embedding làm điểm duy nhất.
- Taxonomy có thể thiếu kỹ năng địa phương; giữ lại label gốc, version taxonomy và alias nội bộ.
- LLM có thể bịa field; chỉ dùng để normalize, validation bắt buộc và fallback mock khi thiếu key.
- Không dùng tuổi, giới tính, ảnh, địa chỉ hoặc thuộc tính được bảo vệ để scoring.
- Ranking chỉ là hỗ trợ review, không phải quyết định tuyển dụng tự động.

## 9. Lộ trình áp dụng

1. Giữ nguyên rubric/exact hiện tại làm baseline và viết test regression.
2. Thêm typed entity metadata và alias map version hóa.
3. Thêm taxonomy linker cho role/skill (ESCO + alias tiếng Việt/tiếng Anh).
4. Thêm fuzzy candidate generation với threshold bảo thủ.
5. Thêm multilingual SBERT fallback và evidence/margin/uncertain.
6. Chạy gold-set benchmark; chỉ bật semantic layer khi precision đạt ngưỡng đã thống nhất.
7. Sau khi ổn định mới cân nhắc BM25/knowledge graph nâng cao.

## 10. Tài liệu tham khảo chính

1. Kavas, Serra-Vidal & Wanner (2025), *Multilingual Skill Extraction for Job Vacancy–Job Seeker Matching in Knowledge Graphs*: https://aclanthology.org/2025.genaik-1.15/
2. *Building Interpretable Feature Representations for Resume–Vacancy Matching by Distilling Production LLM Signals* (EMNLP Industry 2026): https://aclanthology.org/2026.emnlp-industry.71/
3. *Competence-Level Prediction and Resume & Job Description Matching Using Context-Aware Transformer Models* (EMNLP 2020): https://aclanthology.org/2020.emnlp-main.679/
4. *JobMatchAI - An Intelligent Job Matching Platform Using Knowledge Graphs, Semantic Search and Explainable AI* (ACL Demo 2026): https://aclanthology.org/2026.acl-demo.52/
5. *Human and LLM-Based Resume Matching: An Observational Study* (NAACL Findings 2025): https://aclanthology.org/2025.findings-naacl.270/
6. *Skill Extraction from Resumes and Job Offers across Six Languages* (SwissText 2026): https://aclanthology.org/2026.swisstext-1.10.pdf
7. *Fine-Grained Extraction and Classification of Skill Requirements in German-Speaking Job Ads* (NLP+CSS 2022): https://aclanthology.org/2022.nlpcss-1.2/
8. Reimers & Gurevych (2019), *Sentence-BERT*: https://aclanthology.org/D19-1410/
9. Robertson & Zaragoza (2009), *The Probabilistic Relevance Framework: BM25 and Beyond*: https://doi.org/10.1561/1500000019
10. Boytsov et al. (2007), normalized edit distance: https://doi.org/10.1109/TPAMI.2007.1078
11. European Commission, ESCO official documentation and downloads: https://esco.ec.europa.eu/en/use-esco
12. *Attacks against Ranking Algorithms with Text Embeddings: A Case Study on Recruitment Algorithms* (BlackboxNLP 2021): https://aclanthology.org/2021.blackboxnlp-1.36/

## Trạng thái

Đây là kết luận thiết kế và kế hoạch đánh giá. Chưa coi semantic matching là đã được nghiệm thu cho production cho tới khi có gold-set benchmark và ADR accepted về threshold/taxonomy.
