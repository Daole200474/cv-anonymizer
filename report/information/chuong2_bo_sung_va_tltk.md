# NỘI DUNG BỔ SUNG VÀ NÂNG CẤP CHƯƠNG 2 (CƠ SỞ LÝ THUYẾT) & TÀI LIỆU THAM KHẢO

> **Ghi chú sử dụng:** Tài liệu này biên soạn theo đúng quy chuẩn Khoa CNTT – ĐH Công nghiệp TP.HCM (IUH): ngôi xưng "chúng tôi" / "nhóm", thuật ngữ tiếng Việt kèm tiếng Anh trong ngoặc đơn ở lần xuất hiện đầu tiên, đánh số trích dẫn `[n]` khớp 1–1 với danh mục Tài liệu tham khảo xếp theo thứ tự bảng chữ cái (Tiếng Việt trước, Tiếng Anh sau).  
> Đạo có thể chép trực tiếp từng tiểu mục dưới đây để thay thế/bổ sung vào mục **2.2**, **2.3**, **2.5**, **2.7** và mục **Tài liệu tham khảo** trong file `Bao_Cao_Khoa_Luan_LTD_NVN_v1.docx`.

---

## PHẦN A. NỘI DUNG CHỈNH SỬA / BỔ SUNG CHO CHƯƠNG 2

### 2.3.1. Đặc điểm cấu tạo tài liệu PDF, DOCX và cơ chế chuyển đổi

Trong thực tế tuyển dụng, hồ sơ ứng viên thường được nộp dưới hai định dạng phổ biến là PDF và DOCX. Tuy nhiên, cấu trúc lưu trữ nội tại của hai định dạng này khác nhau căn bản, ảnh hưởng trực tiếp tới cách nhận diện định dạng hợp lệ, trích xuất văn bản và khử nhận dạng an toàn.

#### 1. Cấu tạo và nhận diện tệp PDF (Portable Document Format)

Tệp PDF được chuẩn hóa theo tiêu chuẩn quốc tế ISO 32000-2 [ISO, 2020] và tổ chức thành bốn thành phần chính theo thứ tự vật lý trong tệp nhị phân:
- **Phần đầu tệp (Header):** Dòng đầu tiên luôn chứa chuỗi chữ ký nhận dạng phiên bản có dạng `%PDF-1.x` hoặc `%PDF-2.0`.
- **Phần thân tệp (Body):** Chứa chuỗi các đối tượng gián tiếp (indirect objects) biểu diễn cấu trúc trang, luồng nội dung văn bản (content stream), phông chữ (fonts), hình ảnh nhúng (XObject images), chú thích siêu liên kết (hyperlink annotations) và siêu dữ liệu tài liệu (metadata như `Author`, `Title`, `Creator`, `Producer`).
- **Bảng tham chiếu chéo (Cross-Reference Table — `xref`):** Lưu bảng địa chỉ byte (byte offset) của từng đối tượng trong phần thân giúp trình đọc truy cập ngẫu nhiên từng trang mà không cần đọc tuần tự toàn bộ tệp.
- **Phần cuối tệp (Trailer):** Chứa con trỏ tới đối tượng gốc (Root Catalog), vị trí bảng `xref` và dấu kết thúc tệp `%%EOF`.

Về mặt kiểm tra an toàn đầu vào, việc chỉ dựa vào phần mở rộng tên tệp (`.pdf`) không đủ tin cậy vì người dùng hoặc tác nhân bên ngoài có thể đổi đuôi tệp tùy ý. Do đó, hệ thống xác thực định dạng PDF bằng cách đọc **dãy byte chữ ký đầu tệp (Magic Bytes)** ở 5 byte đầu tiên: một tệp PDF hợp lệ bắt buộc bắt đầu bằng chuỗi ASCII `%PDF-` (tương ứng mã thập lục phân `25 50 44 46 2D`) [ISO, 2020].

#### 2. Cấu tạo và nhận diện tệp DOCX (Office Open XML)

Tệp DOCX tuân theo chuẩn Office Open XML (OOXML — ECMA-376 / ISO/IEC 29500) [ECMA, 2021]. Về bản chất, một tệp `.docx` là một **tệp lưu trữ nén chuẩn ZIP** chứa hệ thống thư mục các tệp XML và tài nguyên đa phương tiện, trong đó quan trọng nhất gồm:
- `[Content_Types].xml`: khai báo kiểu nội dung (MIME types) của toàn bộ thành phần trong gói.
- `word/document.xml`: lưu toàn bộ nội dung văn bản chính, đoạn văn, bảng biểu và định dạng chữ.
- `word/header*.xml`, `word/footer*.xml`: lưu phần đầu trang và chân trang (nơi thường chứa họ tên hoặc thông tin liên hệ lặp lại).
- `word/media/`: lưu các tệp ảnh nhúng gốc (bao gồm ảnh chân dung ứng viên).
- `docProps/core.xml`: lưu siêu dữ liệu tác giả và lịch sử chỉnh sửa.

Để xác định chính xác một tệp có thực sự là DOCX hay không, hệ thống kiểm tra hai lớp: (1) kiểm tra **Magic Bytes của chuẩn ZIP** ở 4 byte đầu tệp là `50 4B 03 04` (tương ứng chuỗi `PK\x03\x04`), và (2) mở cấu trúc gói ZIP để xác nhận sự tồn tại bắt buộc của các thành phần cốt lõi `[Content_Types].xml` và `word/document.xml` [ECMA, 2021].

#### 3. Chuyển đổi DOCX sang PDF bằng LibreOffice

Do pipeline khử nhận dạng và trích xuất theo tọa độ hoạt động thống nhất trên định dạng PDF, các hồ sơ đầu vào dạng `.docx` cần được chuyển đổi sang `.pdf` trước khi xử lý. Trên môi trường máy chủ Linux và container Docker không có giao diện đồ họa, hệ thống sử dụng **LibreOffice ở chế độ không giao diện (`libreoffice --headless --convert-to pdf`)** [The Document Foundation, không ghi năm]. Việc chuẩn hóa về một định dạng đích duy nhất giúp toàn bộ cơ chế phân tích tọa độ, che ảnh chân dung và hậu kiểm hoạt động nhất quán, đồng thời tránh sự phụ thuộc vào phần mềm Microsoft Word thương mại khi triển khai trên đám mây.

---

### 2.3.2. Xử lý PDF bằng PyMuPDF, render trang thành ảnh và nhận dạng ký tự quang học (OCR)

#### 1. Thư viện PyMuPDF (`fitz`) và cơ chế xóa nội dung vật lý

**PyMuPDF** là thư viện giao tiếp Python bọc quanh nhân xử lý tài liệu hiệu năng cao MuPDF (viết bằng ngôn ngữ C) [Artifex, không ghi năm]. Trong bài toán xử lý CV, PyMuPDF cung cấp bốn năng lực kỹ thuật cốt lõi:
- **Trích xuất văn bản kèm hình học tọa độ:** Đọc từng từ, dòng và khối văn bản gắn với khung hình chữ nhật bao quanh (`bounding box` — $[x_0, y_0, x_1, y_1]$ tính theo đơn vị điểm PDF chuẩn, 1 inch = 72 pt) cùng thông tin cỡ chữ (`font size`), làm nền tảng cho thuật toán tách cột và nhận diện vùng tiêu đề đầu trang (header).
- **Quản lý chú thích siêu liên kết:** Đọc (`get_links`) và gỡ bỏ hoàn toàn (`delete_link`) các vùng bấm ẩn chứa đường dẫn cá nhân (`mailto:`, `tel:`, GitHub, LinkedIn) vốn nằm tách biệt với lớp văn bản hiển thị.
- **Tiêu hủy nội dung thực sự (True Redaction):** Khác với thao tác vẽ một hình chữ nhật màu đè lên chữ (vẫn cho phép sao chép hoặc tìm kiếm chuỗi gốc bên dưới), cơ chế `add_redact_annot()` kết hợp `apply_redactions(images=2)` của PyMuPDF sẽ **xóa trực tiếp các toán tử vẽ chữ trong content stream và xóa vĩnh viễn điểm ảnh (pixel) gốc** nằm trong vùng chỉ định, sau đó mới ghi nhãn thay thế `[PLACEHOLDER]` và làm sạch siêu dữ liệu tệp [Artifex, không ghi năm].
- **Kết xuất trang PDF thành ảnh điểm ảnh (Page Rendering / Rasterization):** Thông qua phương thức `get_pixmap()`, PyMuPDF chuyển đổi trang PDF vector thành ảnh raster (Pixmap) ở độ phân giải tùy chỉnh (ví dụ hệ số phóng đại theo độ rộng ~1.400 pixel cho bước OCR hoặc 180 DPI cho bước hậu kiểm khuôn mặt và phẳng hóa an toàn).

#### 2. Nhận dạng ký tự quang học (OCR) với Tesseract

**Nhận dạng ký tự quang học (Optical Character Recognition — OCR)** là quá trình chuyển đổi hình ảnh chứa chữ viết (từ tài liệu quét hoặc đồ họa vector không có lớp văn bản) thành chuỗi ký tự mã hóa máy tính kèm tọa độ vị trí. **Tesseract OCR** là công cụ mã nguồn mở sử dụng kiến trúc mạng nơ-ron hồi quy bộ nhớ ngắn – dài hạn hai chiều (**Bi-directional LSTM**) ở phiên bản 4/5 để nhận dạng toàn bộ dòng chữ thay vì tách rời từng ký tự đơn lẻ, hỗ trợ đa ngôn ngữ bao gồm tiếng Việt và tiếng Anh (`vie+eng`) [Smith, 2007; Tesseract OCR contributors, không ghi năm].

Trong xử lý CV thực tế, OCR giữ hai vai trò bổ trợ:
1. **OCR cho trang quét (Scanned PDF):** Đọc nội dung và khung tọa độ từng dòng khi tệp PDF chỉ chứa ảnh quét không có lớp văn bản.
2. **OCR lai cho chữ đồ họa vector (Hybrid Vector OCR):** Nhiều mẫu CV thiết kế trên công cụ đồ họa chuyển tên ứng viên thành đường vẽ vector nên lớp văn bản PDF bị rỗng; khi render trang thành ảnh và chạy Tesseract cục bộ, hệ thống chỉ trích xuất bổ sung các dòng mà lớp văn bản PDF gốc bỏ trống để đưa vào danh sách cần che.

Do OCR luôn tồn tại sai số nhận dạng (nhầm dấu tiếng Việt, nhầm ký tự gần giống như `0/O`, `1/l`), hệ thống áp dụng ngưỡng tin cậy tối thiểu (`minimum_ocr_confidence`) và yêu cầu kiểm duyệt thủ công đối với trang quét thay vì tự động phê duyệt.

---

### 2.2.5. Nhận diện khuôn mặt, xử lý ảnh chân dung và kiểm tra mờ sau khử nhận dạng

*(Bổ sung vào cuối mục 2.2 — ngay sau mục 2.2.4)*

- **Phát hiện khuôn mặt bằng OpenCV Haar Cascade:** Để phát hiện ảnh chân dung ứng viên (một dạng dữ liệu sinh trắc học/định danh trực tiếp cần che trong tuyển dụng ẩn danh), hệ thống sử dụng bộ phân lớp tầng đặc trưng Haar (**Haar-like Feature-based Cascade Classifier**) [Viola & Jones, 2001] tích hợp sẵn trong thư viện OpenCV. Thuật toán tính nhanh các đặc trưng tương phản sáng – tối của vùng mắt, sống mũi và khuôn mặt nhờ ảnh tích phân (Integral Image) và sàng lọc qua chuỗi bộ phân lớp tăng cường (AdaBoost Cascade), giúp chạy nhanh trên CPU cục bộ mà không cần GPU.
- **Phân loại hình dáng khung ảnh chân dung:** Khi che ảnh thẻ, việc chỉ vẽ hình chữ nhật che phủ có thể làm hỏng nền trang trí xung quanh khung ảnh tròn hoặc bo góc. Bằng cách phân tích kênh trong suốt (alpha channel) và đường viền (contour) trên vùng ảnh cắt cục bộ, hệ thống phân loại hình dáng khung (tròn, chữ nhật bo góc, chữ nhật) để tạo mặt nạ che khít viền ảnh.
- **Khoảng cách chỉnh sửa Levenshtein (Levenshtein Distance):** Trong bước hậu kiểm chống rò rỉ, một chuỗi PII bị che thiếu mép có thể chỉ mất 1 ký tự đầu hoặc cuối khiến phép so khớp chính xác bỏ lọt. Khoảng cách Levenshtein $d(s_1, s_2)$ đo số phép biến đổi đơn ký tự ít nhất (chèn, xóa, thay thế) để biến chuỗi $s_1$ thành chuỗi $s_2$ [Levenshtein, 1966]. Kiểm tra điều kiện $d(s_1, s_2) \le 1$ trên dãy chữ số (điện thoại, CCCD) và họ tên không dấu giúp phát hiện sớm các trường hợp che chưa trọn vẹn.

---

### 2.7.4. An toàn xác thực và bảo vệ dữ liệu vận hành (`bcrypt` và mã hóa đối xứng `Fernet`)

*(Bổ sung vào cuối mục 2.7 — Kiến trúc hệ thống và phân quyền người dùng)*

#### 1. Thuật toán băm mật khẩu `bcrypt`

Để bảo vệ tài khoản nhà tuyển dụng và ứng viên trong hệ thống web, mật khẩu tuyệt đối không được lưu dưới dạng văn bản thuần (plaintext) hay hàm băm nhanh thông thường (như MD5, SHA-256). Hệ thống áp dụng thuật toán **`bcrypt`** do Provos và Mazières đề xuất dựa trên thuật toán mã hóa khối Blowfish (Eksblowfish) [Provos & Mazières, 1999]. Hai cơ chế bảo mật cốt lõi của `bcrypt` gồm:
- **Muối ngẫu nhiên (Cryptographic Salt — 128 bit):** Mỗi mật khẩu khi băm đều được ghép một chuỗi muối ngẫu nhiên riêng biệt, đảm bảo hai người dùng đặt cùng một mật khẩu vẫn sinh ra hai chuỗi băm hoàn toàn khác nhau, vô hiệu hóa hoàn toàn tấn công tra bảng cầu vồng (Rainbow Table).
- **Hệ số chi phí thích ứng (Work Factor / Cost Factor):** Số vòng lặp thiết lập khóa tăng theo hàm mũ $2^{\text{cost}}$ (mặc định `cost = 12`, tương đương 4.096 vòng), làm chậm có chủ đích tốc độ tính toán trên mỗi lần thử mật khẩu để chống tấn công vét cạn (Brute-force) bằng phần cứng chuyên dụng.

#### 2. Mã hóa đối xứng có xác thực `Fernet` và định danh ngẫu nhiên `UUID`

Trong quy trình tuyển dụng ẩn danh, thông tin liên hệ gốc của ứng viên vẫn cần được lưu giữ an toàn để nhà tuyển dụng chỉ mở khóa sau khi hồ sơ đã vượt qua vòng sàng lọc khách quan. Hệ thống sử dụng chuẩn mã hóa đối xứng **`Fernet`** (thư viện `cryptography`) kết hợp chế độ mã hóa khối **AES-128-CBC** (đảm bảo tính bí mật) với mã xác thực thông điệp **HMAC-SHA256** (đảm bảo tính toàn vẹn, phát hiện mọi hành vi chỉnh sửa bản mã trái phép) [Python Cryptographic Authority, không ghi năm]. Song song đó, mỗi hồ sơ được gán một mã định danh ngẫu nhiên **UUID phiên bản 4** (128 bit) làm khóa truy xuất tệp ẩn danh nhằm tách biệt tên tệp với danh tính ứng viên trong toàn bộ đường ống xử lý.

---

## PHẦN B. DANH MỤC TÀI LIỆU THAM KHẢO ĐÃ RÀ SOÁT VÀ BỔ SUNG (CHUẨN KHOA CNTT IUH)

> **Quy tắc áp dụng:** Phân nhóm **Tiếng Việt** trước, **Tiếng Anh** sau; xếp đúng thứ tự bảng chữ cái (**Alphabet**) trong từng nhóm; định dạng chuẩn Khoa CNTT IUH. Các mục **in đậm nhãn `[MỚI]`** là các tài liệu chuẩn học thuật vừa bổ sung tương ứng với phần lý thuyết PDF, DOCX, LibreOffice, OpenCV Haar Cascade, Levenshtein, `bcrypt`, `Fernet` và `FastEmbed` (khi đưa vào file Word, Đạo bỏ chữ `[MỚI]` đi và cập nhật lại số `[n]` trích dẫn trong thân bài).

### Tiếng Việt

[1]. Chính phủ (2025), *Nghị định số 356/2025/NĐ-CP ngày 31 tháng 12 năm 2025 quy định chi tiết một số điều và biện pháp thi hành Luật Bảo vệ dữ liệu cá nhân*, Hà Nội.

[2]. Quốc hội (2025), *Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15 ngày 26 tháng 6 năm 2025*, Hà Nội. https://vanban.chinhphu.vn/?pageid=27160

### Tiếng Anh

[3]. Artifex (không ghi năm), *PyMuPDF documentation: Text extraction and redactions*. https://pymupdf.readthedocs.io/en/latest/page.html (truy cập ngày 28/11/2026).

[4]. Bertrand, M., Mullainathan, S. (2003), "Are Emily and Greg More Employable than Lakisha and Jamal? A Field Experiment on Labor Market Discrimination", *National Bureau of Economic Research Working Paper*, No. 9873.

[5]. Brown, T. B., Mann, B., Ryder, N. và cộng sự (2020), "Language Models are Few-Shot Learners", *Advances in Neural Information Processing Systems (NeurIPS)*, 33, tr. 1877–1901.

[6]. **`[MỚI]`** Ecma International (2021), *ECMA-376: Office Open XML File Formats — Part 1: Fundamentals and Markup Language Reference (5th Edition)*, Geneva. https://ecma-international.org/publications-and-standards/standards/ecma-376/

[7]. Ferraiolo, D. F., Kuhn, D. R. (1992), "Role-Based Access Controls", *Proceedings of the 15th National Computer Security Conference*, tr. 554–563.

[8]. Garfinkel, S. L. (2015), *De-Identification of Personal Information*, NISTIR 8053, National Institute of Standards and Technology, DOI: 10.6028/NIST.IR.8053.

[9]. Google (không ghi năm), *Structured outputs – Gemini API*. https://ai.google.dev/gemini-api/docs/structured-output (truy cập ngày 28/11/2026).

[10]. Iso, H., Pezeshkpour, P., Bhutani, N., Hruschka, E. (2025), "Evaluating Bias in LLMs for Job-Resume Matching: Gender, Race, and Education", *arXiv preprint*.

[11]. **`[MỚI]`** ISO (2020), *ISO 32000-2:2020 Document management — Portable document format — Part 2: PDF 2.0*, International Organization for Standardization, Geneva. https://www.iso.org/standard/75839.html

[12]. Järvelin, K., Kekäläinen, J. (2002), "Cumulated Gain-Based Evaluation of IR Techniques", *ACM Transactions on Information Systems*, 20(4), tr. 422–446.

[13]. Ji, Z., Lee, N., Frieske, R. và cộng sự (2023), "Survey of Hallucination in Natural Language Generation", *ACM Computing Surveys*, 55(12), tr. 1–38.

[14]. **`[MỚI]`** Levenshtein, V. I. (1966), "Binary Codes Capable of Correcting Deletions, Insertions, and Reversals", *Soviet Physics Doklady*, 10(8), tr. 707–710.

[15]. Manning, C. D., Raghavan, P., Schütze, H. (2008), *Introduction to Information Retrieval*, Cambridge University Press, Cambridge.

[16]. Parnas, D. L. (1972), "On the Criteria To Be Used in Decomposing Systems into Modules", *Communications of the ACM*, 15(12), tr. 1053–1058.

[17]. Phillips, P. J., Hahn, C. A., Fontana, P. C., Yates, A. N., Greene, K. K., Broniatowski, D. A., Przybocki, M. A. (2021), *Four Principles of Explainable Artificial Intelligence*, NISTIR 8312, National Institute of Standards and Technology.

[18]. **`[MỚI]`** Provos, N., Mazières, D. (1999), "A Future-Adaptable Password Scheme", *Proceedings of the USENIX Annual Technical Conference (FREENIX Track)*, Monterey, CA, tr. 81–91.

[19]. **`[MỚI]`** Python Cryptographic Authority (không ghi năm), *Cryptography documentation: Fernet (symmetric encryption)*. https://cryptography.io/en/latest/fernet/ (truy cập ngày 01/12/2026).

[20]. **`[MỚI]`** Qdrant (không ghi năm), *FastEmbed: Fast, Accurate, Lightweight Python library to make State of the Art Embedding*. https://qdrant.github.io/fastembed/ (truy cập ngày 01/12/2026).

[21]. Raghavan, M., Barocas, S., Kleinberg, J., Levy, K. (2020), "Mitigating Bias in Algorithmic Hiring: Evaluating Claims and Practices", *Proceedings of the 2020 Conference on Fairness, Accountability, and Transparency (FAT\*)*, tr. 469–481.

[22]. Reimers, N., Gurevych, I. (2019), "Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks", *Proceedings of EMNLP-IJCNLP*, tr. 3982–3992.

[23]. Reimers, N., Gurevych, I. (2020), "Making Monolingual Sentence Embeddings Multilingual using Knowledge Distillation", *Proceedings of EMNLP*, tr. 4512–4525.

[24]. Sentence Transformers (không ghi năm), *paraphrase-multilingual-MiniLM-L12-v2: Model card*. https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 (truy cập ngày 28/11/2026).

[25]. Smith, R. (2007), "An Overview of the Tesseract OCR Engine", *Proceedings of the Ninth International Conference on Document Analysis and Recognition (ICDAR)*, 2, tr. 629–633.

[26]. Tesseract OCR contributors (không ghi năm), *Tesseract documentation: FAQ*. https://tesseract-ocr.github.io/tessdoc/FAQ.html (truy cập ngày 28/11/2026).

[27]. **`[MỚI]`** The Document Foundation (không ghi năm), *LibreOffice Documentation: Starting LibreOffice Software With Parameters (Headless Mode)*. https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html (truy cập ngày 01/12/2026).

[28]. **`[MỚI]`** Viola, P., Jones, M. (2001), "Rapid Object Detection using a Boosted Cascade of Simple Features", *Proceedings of the 2001 IEEE Computer Society Conference on Computer Vision and Pattern Recognition (CVPR)*, 1, tr. I-511–I-518.

[29]. Wright, A., Andrews, H., Hutton, B. (2022), *JSON Schema Validation: A Vocabulary for Structural Validation of JSON*, Internet-Draft draft-bhutton-json-schema-validation-01, IETF.

[30]. Xu, Y., Li, M., Cui, L., Huang, S., Wei, F., Zhou, M. (2020), "LayoutLM: Pre-training of Text and Layout for Document Image Understanding", *Proceedings of the 26th ACM SIGKDD International Conference on Knowledge Discovery & Data Mining*, tr. 1192–1200.

[31]. Yu, X., Xu, R., Xue, C., Zhang, J., Ma, X., Yu, Z. (2025), "ConFit v2: Improving Resume-Job Matching using Hypothetical Resume Embedding and Runner-Up Hard Negative Mining", *arXiv preprint*.
