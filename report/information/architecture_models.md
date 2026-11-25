# Mô hình kiến trúc hệ thống

Tài liệu này là nguồn sơ đồ chỉnh sửa được bằng Mermaid cho báo cáo khóa luận về hệ thống hỗ trợ tuyển dụng công bằng bằng phương pháp ẩn danh và so khớp CV-JD. Các sơ đồ phản ánh luồng đang được UI và các module xử lý sử dụng.

## 1. Kiến trúc tổng thể

```mermaid
flowchart TD
    Candidate[Ứng viên] --> CandidateUI[Candidate UI]
    Recruiter[Nhà tuyển dụng] --> RecruiterUI[Recruiter UI]
    CandidateUI --> App[FastAPI application]
    RecruiterUI --> App
    App --> Session[Phiên đăng nhập và phân quyền]
    App --> Worker[Pipeline worker]
    App --> Database[(SQLite hoặc PostgreSQL)]
    App --> Storage[Lưu trữ file local hoặc S3]
    Worker --> Anonymize[Ẩn danh CV cục bộ]
    Anonymize --> AnonymizedCV[PDF đã ẩn danh]
    AnonymizedCV --> Coordinate[Trích xuất text và evidence theo tọa độ]
    Coordinate --> Gemini[Gemini: enrich text đã ẩn danh]
    Gemini --> Validate[Validate JSON theo schema]
    Validate --> Score[Chấm điểm deterministic theo JD version]
    Score --> Database
    AnonymizedCV --> Storage
```

## 2. Sequence nộp và xử lý CV

```mermaid
sequenceDiagram
    autonumber
    actor C as Ứng viên
    participant App as FastAPI application
    participant DB as Database
    participant W as Pipeline worker
    participant A as Anonymizer cục bộ
    participant E as Extraction pipeline
    participant G as Gemini API
    participant S as Scoring

    C->>App: Nộp CV PDF/DOCX và thông tin liên hệ
    App->>App: Kiểm tra định dạng, dung lượng, consent và SHA-256
    App->>App: Mã hóa contact bằng Fernet
    App->>DB: Lưu submission trạng thái RECEIVED
    App-->>C: Xác nhận tiếp nhận
    App->>W: Khởi chạy xử lý nền
    W->>DB: Cập nhật ANONYMIZING
    W->>A: Che PII từ CV gốc
    A-->>W: PDF đã ẩn danh
    W->>DB: Cập nhật ANONYMIZED và EXTRACTING
    W->>E: Đọc text đã ẩn danh và evidence theo tọa độ
    E->>G: Gửi text đã ẩn danh cùng evidence
    G-->>E: Kết quả enrich
    E->>E: Validate JSON theo schema
    E-->>W: CV JSON chuẩn hóa
    W->>DB: Cập nhật EXTRACTED và SCORING
    W->>S: Chấm CV JSON theo JD version
    S-->>W: Score, evidence và gaps
    W->>DB: Lưu score_json và trạng thái DONE
```

## 3. Vòng đời trạng thái submission

```mermaid
stateDiagram-v2
    [*] --> RECEIVED
    RECEIVED --> ANONYMIZING
    ANONYMIZING --> ANONYMIZED
    ANONYMIZING --> ANONYMIZATION_FAILED
    ANONYMIZED --> EXTRACTING
    EXTRACTING --> EXTRACTED
    EXTRACTING --> EXTRACT_FAILED
    EXTRACTED --> SCORING
    SCORING --> DONE
    SCORING --> SCORING_FAILED
    ANONYMIZATION_FAILED --> ANONYMIZING: thử lại
    EXTRACT_FAILED --> EXTRACTING: thử lại
    SCORING_FAILED --> SCORING: thử lại
    ANONYMIZATION_FAILED --> REVIEW_REQUIRED: hết lượt thử lại
    EXTRACT_FAILED --> REVIEW_REQUIRED: hết lượt thử lại
    SCORING_FAILED --> REVIEW_REQUIRED: hết lượt thử lại
```

## 4. Mô hình dữ liệu

```mermaid
erDiagram
    RECRUITERS ||--o{ SESSIONS : has
    RECRUITERS ||--o{ JOBS : owns
    JOBS ||--o{ JD_VERSIONS : versions
    JOBS ||--o{ SUBMISSIONS : receives
    JD_VERSIONS ||--o{ SUBMISSIONS : scores_against
    SUBMISSIONS ||--o{ FIELD_REVIEWS : has
    SUBMISSIONS ||--o{ CONTACT_REVEAL_AUDITS : records

    RECRUITERS {
        string id PK
        string username
        string password_hash
    }
    SESSIONS {
        string id PK
        string recruiter_id FK
        datetime created_at
        datetime expires_at
        string ip
    }
    JOBS {
        string id PK
        string recruiter_id FK
        string status
        json jd_input
        integer jd_version
        boolean jd_confirmed
    }
    JD_VERSIONS {
        string id PK
        string job_id FK
        integer version
        json normalized_json
        json source_json
    }
    SUBMISSIONS {
        string id PK
        string job_id FK
        string jd_version_id FK
        string status
        string file_sha256
        string anonymized_path
        string extracted_path
        json extracted_json
        json score_json
        string contact_json
    }
    FIELD_REVIEWS {
        string id PK
        string submission_id FK
        string field
        float effective_confidence
        string review_status
    }
    CONTACT_REVEAL_AUDITS {
        string id PK
        string submission_id FK
        string recruiter_id FK
        string reason
        datetime revealed_at
    }
```

## 5. Ranh giới bảo mật dữ liệu

```mermaid
flowchart LR
    Raw[CV gốc và contact] --> App[FastAPI application]
    App --> Contact[contact_json mã hóa Fernet]
    App --> Local[Anonymizer cục bộ]
    Local --> Anonymized[PDF đã ẩn danh]
    Anonymized --> Evidence[Text đã ẩn danh và evidence theo tọa độ]
    Evidence --> Gemini[Gemini API khi có consent]
    Gemini --> Contract[JSON đã validate]
    Contract --> Scoring[Deterministic scoring]
    Recruiter[Recruiter đã xác thực] --> Reveal[Mở contact có lý do]
    Reveal --> Contact
    Reveal --> Audit[contact_reveal_audits và audit_events]
```

## 6. Công nghệ và kỹ thuật áp dụng

| Thành phần | Kỹ thuật hiện dùng | Vai trò |
|---|---|---|
| Ẩn danh CV | PyMuPDF, rule-based detector, OCR Tesseract khi cần, python-docx | Phát hiện và che PII trên PDF; hỗ trợ đầu vào DOCX. |
| Trích xuất | PyMuPDF, rule theo tọa độ, Gemini enrichment, schema validation | Tạo JSON chuẩn hóa từ CV đã ẩn danh. |
| Scoring | Deterministic weighted multi-criteria scoring | So khớp sáu nhóm tiêu chí và tạo evidence, gaps, estimated level. |
| Bảo mật | Fernet, SHA-256, consent, audit log | Mã hóa contact, phát hiện file trùng và kiểm toán thao tác nhạy cảm. |
| Lưu trữ | SQLite local, PostgreSQL và S3 khi cấu hình deploy | Lưu dữ liệu nghiệp vụ và artifact runtime. |
| UI | FastAPI, Jinja2, i18n Việt-Anh | Cổng ứng viên và recruiter local. |
