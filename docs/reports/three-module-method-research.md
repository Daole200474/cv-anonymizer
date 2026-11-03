# Nghiên cứu phương pháp cho ba module CV Anonymizer

**Ngày:** 04/11/2026  
**Phạm vi:** `anonymize` → `extract` → `scoring`  
**Dữ liệu đánh giá:** chỉ dùng CV đã anonymize và JD synthetic/local; không đưa CV thật vào nghiên cứu.

## 1. Kết luận tổng thể

Ba module không nên dùng một mô hình duy nhất:

```text
CV gốc
  → anonymize: phát hiện PII + đánh giá leakage + che theo policy
  → extract: giữ layout/evidence + chuẩn hóa schema có validation
  → scoring: typed matching + taxonomy/alias + semantic fallback + rubric deterministic
```

Đề xuất của nghiên cứu là **hybrid, evidence-first**:

- rule/regex và danh sách alias cho trường chắc chắn;
- model layout/OCR cho tài liệu PDF nhiều cột hoặc scan;
- LLM chỉ chuẩn hóa cấu trúc khi có validation và không được tự bịa;
- taxonomy/canonical ID để phân biệt khái niệm;
- embedding chỉ là fallback, không phải quyết định cuối;
- mọi kết quả đều giữ evidence và confidence để review.

---

## 2. Module anonymize

### 2.1. Phương pháp đã nghiên cứu

| Nguồn | Phương pháp | Kết quả/điểm đáng chú ý |
|---|---|---|
| Vīksna & Skadiņa, *Anonymise: A Tool for Multilingual Document Pseudonymisation* (RANLP 2025) | Kết hợp list matching, regex và NER deep learning trong kiến trúc modular | Phù hợp làm nguyên tắc nhiều lớp: detector khác nhau bổ trợ nhau, không phụ thuộc một model |
| Lison et al., *Anonymisation Models for Text Data: State of the art, Challenges and Future Directions* (ACL 2021) | Tổng quan NLP anonymization và privacy-preserving publishing | Nêu trade-off giữa disclosure risk và data utility; semantic inference là phần khó hơn PII trực tiếp |
| Papadopoulou et al., *Neural Text Sanitization with Explicit Measures of Privacy Risk* (AACL 2022) | NER phát hiện identifier rồi lượng hóa privacy risk để quyết định span cần che | Gợi ý thêm risk score thay vì chỉ có nhãn che/không che |
| Morris et al., *Unsupervised Text Deidentification* (EMNLP Findings 2022) | Tối ưu redaction bằng adversarial re-identification rank | Cho thấy PII gián tiếp/liên kết nhiều trường có thể nguy hiểm dù không phải tên/email |
| Vijaya Kumar et al., *LeakageBench* (arXiv 2026) | Benchmark leakage ở mức toàn trang ảnh tài liệu, gồm direct identifiers, linkage keys và contextual surfaces | Entity F1 cao chưa đảm bảo trang an toàn; chỉ một identifier bị sót cũng làm document leakage |

### 2.2. Khoảng trống của các phương pháp

- Regex tốt với email/phone nhưng yếu với tên, công ty, trường học và PII phụ thuộc ngữ cảnh.
- NER có thể bỏ sót chữ trong ảnh, layout lạ hoặc ngôn ngữ Việt–Anh trộn lẫn.
- Che theo span text nhưng không kiểm tra lớp ảnh/PDF render có thể vẫn để lộ dữ liệu.
- Che quá rộng làm mất utility cho extraction/scoring.
- Đánh giá entity-level chưa phản ánh rủi ro document-level và re-identification.

### 2.3. Cải tiến áp dụng cho dự án

1. Giữ detector hiện tại làm baseline và thêm detector theo lớp: regex → dictionary/alias → NER/layout → policy.
2. Mỗi redaction lưu `field`, `page`, `bbox`, `detector`, `confidence`, `replacement` vào audit; không lưu dữ liệu thật trong Git.
3. Render PDF sau che rồi chạy leakage scan lần hai trên text layer và OCR image layer.
4. Tạo test matrix synthetic cho PII trực tiếp, PII trong header/footer, ảnh, bảng, hai cột và PII gián tiếp.
5. Tách policy `redact` khỏi detector: cùng một entity có thể được giữ cho blind test nhưng vẫn đánh dấu risk.
6. Báo cáo riêng `entity_recall`, `document_leakage_rate`, `false_redaction_rate` và `utility_preservation`.

**Kết luận module:** phương án nhiều lớp + hậu kiểm render phù hợp hơn việc chỉ thêm một NER model. Leakage ở mức document phải là tiêu chí chính.

Nguồn: [Anonymise](https://aclanthology.org/2025.ranlp-1.154/), [Anonymisation Models survey](https://aclanthology.org/2021.acl-long.323/), [Neural Text Sanitization](https://aclanthology.org/2022.aacl-main.18/), [Unsupervised Text Deidentification](https://aclanthology.org/2022.findings-emnlp.352/), [LeakageBench](https://arxiv.org/abs/2609.02207).

---

## 3. Module extract

### 3.1. Phương pháp đã nghiên cứu

| Nguồn | Phương pháp | Kết quả/điểm đáng chú ý |
|---|---|---|
| Shi et al., *MinerU: An Open-Source Solution for Precise Document Content Extraction* (2024) | Layout detection, OCR, formula/content recognition và preprocessing/postprocessing | Mạnh ở PDF đa dạng nhưng vẫn cần kiểm tra từng loại layout và hậu xử lý |
| Colakoglu et al., *Problem Solved? Information Extraction Design Space for Layout-Rich Documents using LLMs* (EMNLP Findings 2025) | Nghiên cứu input representation, chunking, prompting, model selection và output refinement | Cấu hình pipeline tốt hơn baseline có thể tăng 13.3–37.5 F1; LLM không tự tốt nếu input/layout sai |
| *Competence-Level Prediction and Resume & Job Description Matching Using Context-Aware Transformer Models* (EMNLP 2020) | Segment CV thành các section trước rồi mới trích xuất chi tiết | Section segmentation giúp extraction ổn định hơn line-based parsing |
| *Resume Information Extraction with Cascaded Hybrid Model* (ACL 2005) | Hai lượt: segment block tổng quát rồi extractor chuyên biệt theo block | Ủng hộ cascade thay vì một prompt nhận toàn CV |
| *RINX: A system for information and knowledge extraction from resumes* (Data & Knowledge Engineering 2023) | End-to-end extraction và lưu thông tin resume thành mô hình có cấu trúc | Nhấn mạnh resume không đồng nhất và cần standardized repository |

### 3.2. Khoảng trống của các phương pháp

- PDF parser có thể đọc đúng text nhưng sai reading order ở hai cột.
- OCR/layout model có thể nhận section nhưng mất số, GPA, ngày tháng hoặc quan hệ giữa role–company–responsibility.
- LLM có thể trả JSON hợp lệ nhưng bịa field, nhầm project với responsibility hoặc không giữ evidence.
- Schema phẳng làm mất provenance: không biết giá trị lấy từ trang/đoạn nào.
- Một model duy nhất không bao phủ tốt PDF text-based, scan, DOCX và CV nhiều layout.

### 3.3. Cải tiến áp dụng cho dự án

1. Giữ `PyMuPDF` làm reader nhanh; dùng `Docling`/`MinerU` cho layout-aware fallback.
2. Pipeline hai tầng: `layout blocks → section classification → field extraction → schema validation`.
3. Mỗi field quan trọng lưu `evidence_text`, `page`, `bbox` (nếu có), `extraction_method`, `confidence`, `uncertain`.
4. Chuẩn hóa kiểu dữ liệu sau LLM: list/object/date/GPA/years; không chấp nhận string tùy ý cho field có schema.
5. Khi model không tìm thấy dữ liệu, trả `null`/`[]` và `uncertain_fields`, không suy diễn.
6. Chạy validator theo nested schema và kiểm tra cross-field: `end_date >= start_date`, GPA nằm trong range, role/company không bị tráo, project có evidence.
7. Benchmark theo field và theo layout, không chỉ đo exact JSON: section F1, field precision/recall, evidence correctness, hallucination rate và date/GPA accuracy.

**Kết luận module:** layout-first + cascade + evidence provenance đáng tin cậy hơn việc đưa cả CV thô vào một prompt. LLM có thể dùng để chuẩn hóa, nhưng validation và evidence phải nằm ngoài LLM.

Nguồn: [MinerU](https://arxiv.org/abs/2409.18839), [LayIE-LLM](https://aclanthology.org/2025.findings-emnlp.973/), [Context-aware resume matching](https://aclanthology.org/2020.emnlp-main.679/), [Cascaded Hybrid Resume IE](https://aclanthology.org/P05-1062.pdf), [RINX](https://doi.org/10.1016/j.datak.2023.102202).

---

## 4. Module scoring

### 4.1. Phương pháp đã nghiên cứu

| Nguồn | Phương pháp | Kết quả/điểm đáng chú ý |
|---|---|---|
| Kavas et al., *Multilingual Skill Extraction for Job Vacancy–Job Seeker Matching in Knowledge Graphs* (2025) | Skill extraction đa ngôn ngữ, map sang ESCO, dùng hierarchy/cross-lingual variation/embeddings | Taxonomy và quan hệ phân cấp giúp match vượt exact string |
| Reimers & Gurevych, *Sentence-BERT* (EMNLP 2019) | Siamese sentence embeddings và cosine similarity | Tìm semantic similarity nhanh, phù hợp làm fallback/candidate retrieval |
| *Fine-Grained Extraction and Classification of Skill Requirements in German-Speaking Job Ads* (2022) | Context của JD + ESCO ontology cho multilabel skill classification | Context/ontology cải thiện phân loại skill so với similarity đơn giản |
| *Human and LLM-Based Resume Matching: An Observational Study* (NAACL Findings 2025) | So sánh GPT-4 với rating con người trên 736 resumes | LLM score chỉ tương quan hạn chế với người; không được coi là ground truth |
| *Building Interpretable Feature Representations for Resume–Vacancy Matching by Distilling Production LLM Signals* (EMNLP Industry 2026) | LLM labeler offline, feature interpretable, distilled bi-encoder và recruiter feedback | Hướng hybrid giúp giải thích tốt hơn LLM judge trực tiếp |
| Robertson & Zaragoza, *BM25 and Beyond* (2009) | Lexical relevance retrieval | Tốt để tìm evidence, không đủ để hiểu synonym/quan hệ khái niệm |

### 4.2. Khoảng trống của các phương pháp

- Exact string bỏ sót synonym và đa ngôn ngữ.
- Fuzzy edit distance chỉ biết ký tự gần nhau, không biết nghĩa.
- Embedding có thể coi hai khái niệm liên quan là tương đương, gây false positive (`SQL`/`SQL Server`, `Java`/`JavaScript`).
- LLM judge không deterministic, khó audit và có thể khác rating con người.
- JD thiếu tiêu chí nhưng scorer vẫn có nguy cơ tính điểm giả nếu không phân biệt `not_specified`.
- Pure ranking không trả evidence khiến recruiter không biết vì sao ứng viên được xếp hạng.

### 4.3. Cải tiến áp dụng cho dự án

Áp dụng **typed hybrid matching** theo thứ tự:

1. NFKC/casefold/normalize punctuation.
2. Alias/canonical map có version.
3. ESCO/canonical ID cho role và skill nếu có.
4. Fuzzy chỉ sửa typo với threshold bảo thủ.
5. BM25 tìm evidence câu/đoạn.
6. Multilingual SBERT chỉ fallback giữa các item cùng `entity_type`, có threshold và margin.
7. Không đủ evidence thì `unmatched`, không chấm đạt.

Mỗi match phải lưu `match_method`, `similarity`, `matched_evidence`, `missing_evidence`, `uncertain_evidence` và `explanation`. Experience/language proficiency/education không được giải quyết chỉ bằng embedding; chúng cần luật số học hoặc hierarchy riêng.

**Kết luận module:** giữ deterministic rubric làm baseline; thêm taxonomy + alias + evidence + semantic fallback có kiểm soát. Không dùng LLM để tự quyết định điểm cuối.

Nguồn: [Multilingual Skill Extraction](https://aclanthology.org/2025.genaik-1.15/), [Sentence-BERT](https://aclanthology.org/D19-1410/), [Fine-grained skill requirements](https://aclanthology.org/2022.nlpcss-1.2/), [Human vs LLM resume matching](https://aclanthology.org/2025.findings-naacl.270/), [ESCO](https://esco.ec.europa.eu/en/use-esco), [BM25](https://doi.org/10.1561/1500000019).

---

## 5. Cải tiến liên module và kế hoạch nghiệm thu

### 5.1. Hợp đồng dữ liệu chung

Mọi field có thể dùng cho scoring nên giữ:

```json
{
  "text": "QA",
  "canonical_text": "quality assurance",
  "canonical_id": null,
  "entity_type": "role",
  "section": "work_experience.role",
  "evidence_text": "Manual Tester / QA",
  "page": 1,
  "confidence": 0.91,
  "uncertain": false
}
```

Anonymize không được làm mất evidence cần cho extraction; extract không được bỏ provenance; scoring không được coi similarity là evidence.

### 5.2. Gold set synthetic

Tạo cặp CV/JD synthetic và nhãn:

- `exact-equivalent`;
- `related-but-not-equivalent`;
- `not-match`;
- `ambiguous`.

Đo riêng từng module:

- anonymize: entity recall, document leakage rate, false redaction rate, utility preservation;
- extract: section/field precision-recall, evidence correctness, hallucination rate, GPA/date accuracy;
- scoring: precision/recall/F1 theo entity type, must-have recall, false-positive rate, ranking stability.

### 5.3. Thứ tự triển khai

1. Không đổi baseline đang chạy; thêm regression tests.
2. Hoàn thiện audit/evidence/provenance.
3. Xây alias map và typed entities.
4. Thêm taxonomy linker.
5. Thêm fuzzy và multilingual embedding fallback.
6. Chạy benchmark; ghi threshold vào ADR accepted.
7. Chỉ sau đó bật semantic layer trong ranking/dashboard.

### 5.4. Những điều không nên làm

- Không chấm bằng một vector toàn CV và một vector toàn JD.
- Không gọi mọi synonym là equivalent.
- Không dùng tên, giới tính, tuổi, ảnh, địa chỉ để scoring.
- Không để LLM tự viết điểm hoặc evidence không có trong CV.
- Không đánh dấu production-ready khi chưa đo false positive và leakage.

## 6. Tài liệu tham khảo đầy đủ

Các link ở từng phần là nguồn gốc để đưa vào `report/papers/references.xlsx`; chỉ tải PDF về local nếu cần đọc, không commit dữ liệu riêng tư hoặc file có license không phù hợp.

**Trạng thái:** Báo cáo này là cơ sở thiết kế cho ba module. Các phương pháp mới chưa được coi là nghiệm thu cho production cho tới khi có gold-set benchmark và ADR accepted.
