# Tài Liệu Mô Hình Hóa Kiến Trúc Hệ Thống (KLTN cv-anonymizer)

Tài liệu này tổng hợp toàn bộ các mô hình kiến trúc, quy trình xử lý, mô hình dữ liệu và cơ chế bảo mật đã được áp dụng trong đề tài **"Hệ thống hỗ trợ tuyển dụng công bằng bằng phương pháp ẩn danh và so khớp CV–JD"** nhằm phục vụ cho bài thuyết trình và báo cáo khóa luận tốt nghiệp.

---

## 1. Kiến trúc tổng thể giải pháp (Solution Architecture)

Hệ thống được thiết kế theo kiến trúc 4 tầng phân tách độc lập (Layered Architecture), đảm bảo tính module hóa cao và tuân thủ nguyên tắc cách ly dữ liệu:

```mermaid
flowchart TD
    subgraph Clients["Tầng giao diện người dùng (Client Tier)"]
        C1["Ứng viên (Candidate)<br/>Nộp CV, xem trạng thái nộp"]
        C2["Nhà tuyển dụng (Recruiter)<br/>Quản lý JD, xem bảng xếp hạng, giải mã liên hệ"]
    end

    subgraph WebApp["Tầng máy chủ ứng dụng (Application Tier - FastAPI)"]
        W1["Giao diện ứng viên (Candidate UI)"]
        W2["Giao diện nhà tuyển dụng (Recruiter UI)"]
        W3["Hệ thống đa ngôn ngữ (Bilingual i18n VN/EN)"]
        W4["Bộ điều phối tiến trình ngầm (Pipeline Worker)"]
    end

    subgraph ProcessingPipeline["Tầng xử lý dữ liệu lõi (Core Processing Pipeline)"]
        subgraph ModAnonymize["Phân hệ 1: Ẩn danh CV (Offline Anonymizer)"]
            A1["Kiểm tra định dạng & Khử trùng lặp (SHA-256)"]
            A2["Chuyển đổi DOCX sang PDF"]
            A3["Nhận diện PII (Quy tắc & Mô hình ngôn ngữ cục bộ)"]
            A4["Vẽ hộp đen che phủ trên PDF (PyMuPDF Engine)"]
        end

        subgraph ModExtract["Phân hệ 2: Trích xuất cấu trúc (Layout-Aware Extraction)"]
            E1["Phân tích bố cục văn bản theo tọa độ (Spatial Layout)"]
            E2["Phân loại đề mục (Multilingual MiniLM L12 v2)"]
            E3["Làm giàu ngữ nghĩa an toàn qua LLM (Gemini API)"]
            E4["Xoay vòng API Key tự động & Dự phòng Model"]
            E5["Chuẩn hóa theo Schema v1.0 / Timeline v2"]
        end

        subgraph ModScoring["Phân hệ 3: So khớp & Đánh giá năng lực (Scoring & Rubric)"]
            S1["Trích xuất tiêu chí JD theo phiên bản (JD Parser)"]
            S2["Thuật toán so khớp 6 tiêu chí có trọng số (Deterministic Scoring)"]
            S3["Đối chiếu khung tham chiếu năng lực (Candidate Level Framework)"]
            S4["Xuất bằng chứng giải trình điểm số (Evidence & Explainability)"]
        end
    end

    subgraph StorageSecurity["Tầng lưu trữ & An toàn thông tin (Storage & Security Tier)"]
        DB[("Cơ sở dữ liệu quan hệ<br/>PostgreSQL 16 / SQLite")]
        FS[("Lưu trữ tệp tin<br/>AWS S3 (Mã hóa AES256) / Filesystem")]
        SEC["Mã hóa thông tin liên hệ (Fernet / AES-256)"]
        AUD["Nhật ký kiểm toán giải mã (Audit Trail Logging)"]
        SECRETS["Quản lý bí mật triển khai (secrets .env / .env.aws)"]
    end

    C1 --> W1
    C2 --> W2
    W1 --> W4
    W2 --> W4
    W4 --> A1
    A1 --> A2 --> A3 --> A4
    A4 --> E1 --> E2 --> E3 --> E4 --> E5
    E5 --> S1 --> S2 --> S3 --> S4
    W4 --> DB
    W4 --> FS
    W4 --> SEC
    W2 --> AUD
    StorageSecurity -.-> ProcessingPipeline
```

---

## 2. Quy trình xử lý dữ liệu đầu cuối (End-to-End Sequence Diagram)

Sơ đồ trình bày toàn bộ vòng đời tương tác từ khi ứng viên gửi hồ sơ, hệ thống thực hiện ẩn danh, trích xuất, so khớp, cho tới khi nhà tuyển dụng đánh giá công bằng và giải mã liên hệ có kiểm toán:

```mermaid
sequenceDiagram
    autonumber
    actor U as Ứng viên (Candidate)
    actor R as Nhà tuyển dụng (Recruiter)
    participant APP as Cổng dịch vụ (FastAPI App)
    participant SEC as Phân hệ Bảo mật (Encryption & Hash)
    participant WORKER as Bộ xử lý ngầm (Pipeline Worker)
    participant ANON as Phân hệ Ẩn danh (Offline Anonymizer)
    participant EXT as Phân hệ Trích xuất (Layout & LLM)
    participant SCORE as Phân hệ Tính điểm (Deterministic Scoring)
    participant DB as Cơ sở dữ liệu (PostgreSQL)

    %% Giai đoạn nộp hồ sơ
    U->>APP: Gửi CV (PDF/DOCX) và thông tin liên hệ
    APP->>SEC: Tính mã băm SHA-256 của file & kiểm tra trùng lặp
    APP->>SEC: Mã hóa thông tin liên hệ bằng Fernet (AES-256)
    APP->>DB: Lưu hồ sơ trạng thái RECEIVED (chỉ lưu liên hệ đã mã hóa)
    APP-->>U: Trả về trang xác nhận tiếp nhận hồ sơ

    %% Giai đoạn xử lý ngầm
    APP->>WORKER: Kích hoạt tiến trình xử lý ngầm (submission_id)
    WORKER->>ANON: Gửi CV gốc để thực hiện ẩn danh offline
    ANON->>ANON: Bóc tách PII, vẽ hộp đen che chữ, xuất PDF ẩn danh
    ANON-->>WORKER: Trả về CV đã che hoàn toàn PII

    WORKER->>EXT: Gửi CV đã che để phân tích bố cục và trích xuất
    EXT->>EXT: Phân tích tọa độ khối chữ, phân loại section
    EXT->>EXT: Gọi Gemini API với Key Rotator để cấu trúc hóa JSON
    EXT-->>WORKER: Trả về CV JSON chuẩn hóa

    WORKER->>SCORE: So khớp CV JSON với tiêu chuẩn JD công việc
    SCORE->>SCORE: Tính điểm theo 6 tiêu chí & ước lượng cấp bậc năng lực
    SCORE-->>WORKER: Trả về điểm số, chi tiết bằng chứng và estimated_level
    WORKER->>DB: Cập nhật kết quả chấm điểm và trạng thái SCORED

    %% Giai đoạn nhà tuyển dụng đánh giá
    R->>APP: Đăng nhập và xem bảng xếp hạng ứng viên ẩn danh theo Job
    APP->>DB: Truy vấn danh sách ứng viên đã xếp hạng (không có thông tin định danh)
    DB-->>APP: Dữ liệu hồ sơ ẩn danh và điểm số
    APP-->>R: Hiển thị bảng xếp hạng công bằng (Blind Review)

    %% Giai đoạn giải mã thông tin liên hệ có kiểm toán
    R->>APP: Yêu cầu mở thông tin liên hệ (kèm lý do chính đáng)
    APP->>DB: Ghi nhật ký kiểm toán (User, IP, Thời gian, Lý do)
    APP->>SEC: Giải mã thông tin liên hệ (Fernet Decrypt)
    APP-->>R: Hiển thị email và số điện thoại để mời phỏng vấn
```

---

## 3. Vòng đời trạng thái của hồ sơ ứng viên (Submission State Machine)

Trạng thái xử lý của mỗi hồ sơ được theo dõi thông qua máy trạng thái hữu hạn, bảo đảm tính toàn vẹn và khả năng xử lý sự cố (fail-closed):

```mermaid
stateDiagram-v2
    [*] --> RECEIVED: Ứng viên nộp CV thành công
    RECEIVED --> REJECTED_DUPLICATE: Phát hiện file trùng lặp (SHA-256)
    RECEIVED --> ANONYMIZING: Bắt đầu tiến trình che thông tin PII
    
    ANONYMIZING --> ANONYMIZATION_FAILED: Lỗi định dạng hoặc lỗi OCR
    ANONYMIZING --> ANONYMIZED: Che PII thành công, tạo PDF ẩn danh
    
    ANONYMIZED --> EXTRACTING: Bắt đầu trích xuất cấu trúc văn bản
    EXTRACTING --> BLOCKED: Không thể đọc văn bản hoặc lỗi hợp đồng dữ liệu
    EXTRACTING --> EXTRACTED: Trích xuất thành công JSON chuẩn
    
    EXTRACTED --> SCORING: Đối chiếu với JD và tính điểm số
    SCORING --> SCORED: Hoàn tất tính điểm và xếp hạng
    
    SCORED --> CONTACT_REVEALED: Nhà tuyển dụng mở liên hệ (có ghi Audit Log)
    SCORED --> ARCHIVED: Lưu trữ hoặc hoàn tất kỳ tuyển dụng
    CONTACT_REVEALED --> ARCHIVED
```

---

## 4. Mô hình dữ liệu thực thể quan hệ (Entity-Relationship Diagram)

Mô hình dữ liệu được thiết kế theo nguyên tắc tối thiểu hóa rủi ro rò rỉ PII: thông tin liên hệ thực tế được tách riêng vào bảng `candidate_contacts` và mã hóa độc lập với dữ liệu chấm điểm:

```mermaid
erDiagram
    JOBS ||--o{ JOB_VERSIONS : "chứa các phiên bản"
    JOBS ||--o{ SUBMISSIONS : "tiếp nhận hồ sơ"
    JOB_VERSIONS ||--o{ SCORING_RESULTS : "áp dụng tiêu chí chấm"
    SUBMISSIONS ||--o| CANDIDATE_CONTACTS : "liên kết thông tin mã hóa"
    SUBMISSIONS ||--o{ SCORING_RESULTS : "được đánh giá điểm"
    SUBMISSIONS ||--o{ AUDIT_LOGS : "ghi nhận truy cập nhạy cảm"

    JOBS {
        string id PK
        string title
        string department
        string status
        datetime created_at
        datetime closed_at
    }

    JOB_VERSIONS {
        string id PK
        string job_id FK
        integer version_number
        json requirements_normalized
        json weights_config
        datetime created_at
    }

    SUBMISSIONS {
        string id PK
        string job_id FK
        string file_sha256
        string raw_cv_path
        string anonymized_cv_path
        string extracted_json_path
        string status
        datetime submitted_at
        datetime processed_at
    }

    CANDIDATE_CONTACTS {
        string submission_id PK, FK
        string encrypted_name
        string encrypted_email
        string encrypted_phone
        string email_hash
    }

    SCORING_RESULTS {
        string id PK
        string submission_id FK
        string job_version_id FK
        float total_score
        string estimated_level
        json breakdown_scores
        json evidence_details
        datetime scored_at
    }

    AUDIT_LOGS {
        string id PK
        string submission_id FK
        string actor_username
        string action_type
        string reason
        string client_ip
        datetime timestamp
    }
```

---

## 5. Kiến trúc bảo mật & Kiểm soát quyền riêng tư (Privacy & Security Architecture)

Cơ chế bảo vệ dữ liệu định danh (PII) được thiết lập với ranh giới ngoại tuyến nghiêm ngặt: thông tin nhạy cảm không bao giờ rời khỏi môi trường cục bộ:

```mermaid
flowchart TD
    subgraph PublicUntrusted["Vùng mạng công khai (Public Zone)"]
        CV_RAW["Tệp CV gốc chứa PII<br/>(Họ tên, SĐT, Email, Địa chỉ, Trường học)"]
    end

    subgraph OfflineBoundary["Ranh giới bảo mật cục bộ (Offline Security Boundary)"]
        direction TB
        subgraph PrivacyEngine["Động cơ ẩn danh (Local Anonymizer Engine)"]
            NER["Nhận diện thực thể PII<br/>(Quy tắc biểu thức chính quy & Từ điển)"]
            REDACT["Vẽ hộp đen che chữ trực tiếp<br/>(PyMuPDF Native Bounding Box Redaction)"]
            HASH["Băm dữ liệu khử trùng<br/>(SHA-256 Hashing)"]
        end

        subgraph AnonymizedZone["Dữ liệu ẩn danh an toàn (Safe Zone)"]
            CV_ANON["Tệp PDF ẩn danh<br/>(Mọi PII đã được thay bằng placeholder)"]
            CV_JSON["Dữ liệu JSON trích xuất<br/>(Chỉ chứa kỹ năng, học vấn, kinh nghiệm)"]
        end
    end

    subgraph ExternalServices["Dịch vụ bên ngoài (External Cloud / LLM)"]
        GEMINI["Google Gemini API<br/>(Chỉ nhận dữ liệu JSON/Text đã được ẩn danh)"]
    end

    subgraph EncryptedStore["Kho lưu trữ mã hóa & Kiểm toán (Encryption & Audit Tier)"]
        ENC_CONTACT["Thông tin liên hệ nhạy cảm<br/>(Mã hóa riêng biệt qua Fernet AES-256)"]
        AUDIT["Nhật ký kiểm toán vĩnh viễn<br/>(Ghi rõ User, Lý do, IP khi giải mã)"]
    end

    CV_RAW --> PrivacyEngine
    NER --> REDACT
    REDACT --> CV_ANON
    CV_ANON --> CV_JSON
    CV_JSON --> GEMINI
    PrivacyEngine -.->|"Tách riêng và mã hóa"| ENC_CONTACT
    ENC_CONTACT -.->|"Chỉ giải mã khi có lý do"| AUDIT
```

---

## 6. Tổng hợp công nghệ và kỹ thuật đã áp dụng

Bảng tổng hợp đối chiếu giữa yêu cầu đề tài và giải pháp kỹ thuật đã triển khai thực tế:

| Phân hệ / Lĩnh vực | Kỹ thuật / Công nghệ áp dụng | Vai trò và giá trị trong đề tài |
| --- | --- | --- |
| **Ẩn danh dữ liệu (Anonymization)** | PyMuPDF, Regular Expressions, Tesseract OCR Fallback, python-docx | Che phủ 100% PII trực tiếp trên tọa độ hình học PDF; hỗ trợ cả định dạng DOCX và PDF quét ảnh; chạy hoàn toàn offline. |
| **Trích xuất bố cục (Extraction)** | Multilingual MiniLM L12 v2, Spatial Layout Analysis, Gemini 3.5 Flash Lite | Phân loại đề mục CV dựa trên embedding ngữ nghĩa; trích xuất dữ liệu có cấu trúc chính xác theo chuẩn Timeline v2. |
| **Độ tin cậy LLM (Reliability)** | Key Rotator, Fallback Models (Gemini 3.6 Flash, 3.8 Flash, 3.1 Flash Lite) | Tự động xoay vòng API Key khi chạm hạn ngạch (Rate Limit/Quota); chuyển đổi model dự phòng bảo đảm pipeline không bị nghẽn. |
| **So khớp & Đánh giá (Scoring)** | Weighted Multi-criteria Scoring, Candidate Level Framework Rubric | Thuật toán so khớp tất định theo 6 tiêu chí; giải thích rõ ràng từng điểm số; gán cấp bậc ước lượng tham khảo (Fresher đến Head). |
| **Bảo mật & Mã hóa (Security)** | Fernet (AES-256), SHA-256 Checksum, secrets file `.env` (local, bị Git ignore) | Tách biệt thông tin liên hệ và mã hóa riêng; khử trùng lặp CV; quản lý secret an toàn trong môi trường production. |
| **Kiểm toán (Audit Trail)** | Immutable Audit Logging | Bắt buộc nhập lý do và lưu vết vĩnh viễn mỗi khi mở thông tin liên hệ ứng viên, bảo đảm minh bạch và phòng chống gian lận. |
| **Lưu trữ dữ liệu (Storage)** | PostgreSQL 16 Alpine, AWS S3 (SSE-S3 AES256), SQLite | Kiến trúc đa backend: phát triển linh hoạt với SQLite/Filesystem, triển khai production quy mô với PostgreSQL/S3. |
| **Giao diện & Trải nghiệm (UI)** | FastAPI, Jinja2, Bilingual i18n (vi/en), Clean Academic UI | Giao diện chuẩn mực nghiên cứu khoa học (0 emoji, 0 icon rườm rà, 0 mũi tên); hỗ trợ song ngữ toàn diện cho ứng viên và recruiter. |
| **Đóng gói & Vận hành (DevOps)** | Docker Compose (Multi-stack), AWS EC2 Override, GitHub Actions CI/CD | Tách biệt stack che CV và stack nhà tuyển dụng; bảo mật loopback 127.0.0.1 trên EC2; tự động hóa kiểm thử và triển khai. |
