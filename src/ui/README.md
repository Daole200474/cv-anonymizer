# src/ui

## 1. What does this directory do? / Thư mục này làm gì?

This module provides the local candidate application and recruiter dashboard for job submissions.

Module này cung cấp giao diện candidate và dashboard recruiter local cho việc đăng tuyển và nhận CV.

The extracted profile shows deduplicated, de-identified safe labels for
non-empty `awards` (“Có giải thưởng”) and `publications` (“Có công bố khoa học”,
“Có bản thảo đang xét duyệt”, or “Có nghiên cứu khoa học”) for both recruiters
and candidates. Original titles, authors, venues, DOIs, URLs, years, counts, and
scores are never displayed. These sections are labeled “Không tính điểm” and do
not change scoring or ranking. Existing submissions created before this policy
must be re-processed starting from anonymization (`ANONYMIZING`), not merely
re-extracted; legacy artifacts are never deleted or overwritten automatically.

JD v2 displays technical environment, reference items and diagnostics separately
from scored requirements. Blocking diagnostics prevent confirmation/publication.
Re-extracting a JD creates a new version; existing submissions keep their JD
snapshot and score. The shared technology heading is “Công nghệ và công cụ”.
See [ADR-007](../../docs/architecture/adr/ADR-007-jd-v2-source-contract.md).

Bộ lọc “Xử lý hồ sơ” hiển thị số lượng trong nhãn viền tròn cho từng lựa chọn
Mọi tiến trình/Đã chấm xong/Lỗi xử lý. Số đếm theo nhóm duyệt và thời gian nộp
đang chọn, tính trước phân trang và cập nhật cùng trạng thái hồ sơ.

Thẻ tin tuyển dụng ở recruiter và danh sách ứng viên công khai dùng chung
`extract_job_chips` để hiển thị tối đa bốn nhãn cấp bậc/năng lực/kỹ năng/công cụ
từ JD. Thẻ công khai không hiển thị đoạn mô tả cắt ngắn; giữ hạn nộp/chỉ tiêu,
nhãn thời gian và liên kết xem chi tiết. Từ khóa nhãn cũng tham gia tìm kiếm.

Danh sách tuyển dụng công khai dùng `first_published_at` riêng cho từng đợt:
“Mới đăng” hiển thị từ lúc công khai đến trước khi đủ 7 ngày; đóng/mở lại hoặc
sửa tin đã công khai không đặt lại mốc này. Lịch mở trong tương lai có thể đổi
hoặc hủy trước khi tới giờ; tạo đợt mới có mốc công khai độc lập. “Sắp hết hạn”
chỉ hiển thị khi còn trên 0 đến 7 ngày trước `close_at`, không hiện nếu thiếu
hoặc sai hạn. Mỗi thẻ chỉ có tối đa một nhãn: ưu tiên “Sắp hết hạn”, sau đó
mới đến “Mới đăng”; bộ lọc và số đếm dùng cùng quy tắc. Tin hết hạn/đủ chỉ tiêu không
nằm trong danh sách nhận CV. Ngày đăng trên thẻ công khai dùng mốc công khai
đầu tiên; danh sách recruiter vẫn giữ thông tin lần mở gần nhất.

Schema tự bổ sung `jobs.first_published_at`. Dữ liệu cũ dùng `open_at` còn lưu,
hoặc `last_opened_at` nếu thiếu, làm mốc chuyển tiếp cho đợt đã mở; không thể
khôi phục lịch sử công khai đầu tiên nếu các mốc cũ đã bị ghi đè. Không có mốc
hợp lệ thì không tự gắn “Mới đăng”.

The JD v2 status banner appears only for blocking errors. Context panels are labeled
“Không tính điểm”; extraction diagnostics are expandable and blocking errors
start expanded. Recruiters can open the source editor from a validation error.
Technical JSON labels show the snapshot's actual schema version, including v1.
Incomplete-source warnings explain that JD text is missing or truncated and
request the full source; this warning alone does not block processing.

The experience percentage appears beside the CV's estimated duration, rather
than the work-history heading. The score axis is labeled “Kinh nghiệm (số năm)”.
It reuses the scorer's saved result: overall duration for general requirements,
dated relevant work for scoped requirements. Work-history descriptions remain
evidence for skills/tools, without a separate history score.

The CV duration is explicitly labeled as total work time. A separate breakdown
names each JD experience domain, the observed duration recorded by scoring and
the dated work entries used as evidence. No specialty duration is inferred from
the target role or total CV years. Old results lacking this metadata request a
rescore rather than displaying a fabricated duration; scoring rules are unchanged.

Experience percentages now use the scorer's proportional duration credit by
default (7 relevant years against 8 required years earns 87.5%). This percentage
does not change the unmet-threshold status. Old stored percentages require a
rescore; the UI never substitutes a raw total-years ratio for a scoped result.

## 2. What does this directory contain? / Thư mục này chứa những gì?

“Tạo đợt mới” opens a configuration page before creating another recruitment round.
It copies the normalized JD and description without LLM calls, accepts new axis
weights and intake dates/capacity, and creates an independent job/link plus a v1
JD snapshot. Only a successful creation labels the source as Đợt 1. Group-level
sequence allocation prevents reused round numbers after deletions. Source CVs,
review states, JD snapshots, weights and scores are not copied or rewritten.

Recruiter review uses one exclusive `submissions.review_state`: `unreviewed`
(default), `contact`, `accepted`, or `not_suitable`. Four tabs replace All/Marked;
processing-stage filters apply within the selected review tab. Recruiters save a
state from the job list or candidate detail, with owner authorization and audit.
This changes neither pipeline status, scoring, contact visibility nor messaging.
Existing records receive the unreviewed default when the column is added. The
legacy shortlisted column is retained for compatibility but no longer used by
the product. Runtime database migration runs on the next application DB access.

Processing and review selectors share the period dropdown's styles via
`macros/styled_select.html` and `static/styled-select.js`. They retain native form
values and a native fallback without JavaScript. Keyboard selection, Escape,
outside-click dismissal, polling updates and locale changes are supported.
Review changes submit immediately after a different option is selected; polling
synchronization does not submit. The save button is only a no-JavaScript fallback.

- [app.py](app.py) — FastAPI routes and local persistence / route FastAPI và lưu trữ local.
- [comparison.py](comparison.py) — evidence-path and role/experience presentation decisions; it does not calculate candidate scores.
- [auth.py](auth.py) — Password policy, lockout constants, reset tokens, and SMTP email delivery / chính sách mật khẩu, token đặt lại mật khẩu và gửi email SMTP.
- [templates/](templates/) — Jinja HTML pages / các trang HTML Jinja.
- [static/](static/) — browser styles and assets / style và asset trình duyệt.
- [Dockerfile](Dockerfile) — local UI container / container UI local.
- [Dockerfile.dockerignore](Dockerfile.dockerignore) — excludes private data,
  secrets, local models and virtual environments from the UI build context.
- The UI image includes the local MiniLM semantic backend; AWS requires a
  successful model inference check before startup. See [deployment configuration](../../deploy/README.md#so-khớp-ngữ-nghĩa-trên-aws).
- [tests/](tests/) — recruiter UI regression tests / regression test cho recruiter UI.

## 3. How do I use it? / Sử dụng như thế nào?

### First-time setup / Chạy lần đầu

This UI has its own local dependencies. From the repository root:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
py -3.12 -m venv .venv-ui
.\.venv-ui\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install "fastapi>=0.115,<1" "uvicorn[standard]>=0.30,<1" "jinja2>=3.1,<4" "python-multipart>=0.0.9,<1" "bcrypt>=4,<5" "psycopg[binary]>=3.2,<4" "boto3>=1.34,<2"
```

### Every later run / Chạy những lần sau

If `src/anonymize/.venv` is already installed with the `server` extra, use its Python directly. This also works while the extract `.venv` is active:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\src\anonymize\.venv\Scripts\python.exe -m uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

If you chose the separate `.venv-ui` setup above instead, run:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\.venv-ui\Scripts\Activate.ps1
python -m uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001/` in a browser. Stop the server with `Ctrl+C`.

The home page links to two flows:

- `/jobs/open` — public job listing; only `open` jobs within deadline and quota are shown.
- `/recruiter/register` — create a recruiter account, then sign in at `/recruiter/login`. For local-only testing, the default credentials are `demo` / `demo-local-only`.

The Create job form accepts a complete recruitment post. The server sends its filtered text to the Gemini JD parser and requires `LLM_API_KEY` (optionally `LLM_MODEL` and `LLM_GEMINI_BASE_URL`) in the UI server environment. If parsing fails or the key is missing, the job remains in `draft`, shows the error on its detail page, and cannot be published. The raw text is retained so it can be retried later. The API retains support for structured and validated JSON JD inputs.

Before a text JD is sent to Gemini, the server makes a transient filtered copy
that excludes benefits, compensation, contact details, work schedule, location
and application instructions. Explicit qualitative requirements, for example
teamwork or non-numeric experience, are stored as reference-only
`review_requirements`. Recruiter and candidate pages show them separately from
the scoreable criteria; they never affect the deterministic suitability score.

Both modes store the normalized JD in `jd_input.normalized`. After a valid CV upload, the background worker runs anonymization, coordinate-backed Gemini extraction and deterministic scoring in sequence. It requires `LLM_API_KEY` in the UI server environment.

Text and JSON jobs offer **Trích lại từ JD gốc** on the detail page even when
the previous extraction is marked valid. This explicitly reruns normalization
from the saved source. Saving settings with unchanged valid source text does
not rerun Gemini. Plain pasted text without Markdown bullets is supported;
degree/major and database example lists preserve their parent context.

Language criteria display functional abilities such as `English · Giao tiếp`
or `English · Đọc hiểu`. Unquantified language requirements participate in
scoring; numeric thresholds are shown and checked only when explicitly stated.

Candidate comparison colors use scored evidence paths to identify the exact CV
field. Adding an issuer/year to a certificate label does not lose its match color.
The first three responsibility lines and every later matched line are displayed.
Related role families alone keep a neutral role card; scored experience is shown
independently. JD chips use requirement IDs, with exact-label fallback only for
older score records without IDs; unscored or ambiguous chips stay neutral.
These display changes read saved scores without automatically rescoring applicants.

Recruiter and candidate results use the same `partials/cv_jd_comparison.html`,
`comparison.css` and `comparison.js` for CV/JD columns, tabs and evidence colors.
Each CV category heading shows its saved criterion percentage on the right
(falling back to legacy axis scores). Full, partial and zero scores use distinct
text colors; groups without criteria show not applicable. Scored categories stay
visible even when the CV has no corresponding information. These are
rubric scores, not semantic cosine percentages; no scoring threshold is changed.
Candidate tracking embeds `/applications/{id}/comparison` and automatically
sizes it to its content. That document and `/applications/{id}/anonymized`
require an unexpired token for that exact application and completed processing.
They reuse the recruiter's JD version snapshot and anonymized-artifact path
boundary. Candidate HTML omits contact, ranking, interview notes and technical
JSON download controls. Results are served with `Cache-Control: no-store`.

Hovering or keyboard-focusing a matched item highlights its linked CV proof and
JD requirement together in both views. Links use saved matched requirement IDs
and evidence paths, not text similarity or a new scoring call. A responsibility
proof highlights that line instead of its whole work record; shared proofs may
highlight several directly linked requirements without expanding transitively
through other requirements. Pointer exit/blur clears the effect; Escape clears
it immediately. Unmatched rows and ambiguous legacy records without proof
paths do not acquire invented links. Matched role cards use their existing
deterministic role relationship, separately from requirement scores.
Linked items use a shared teal fill, thin border and restrained shadow instead
of thick outer rings or underlines. Color transitions respect reduced-motion
preferences; keyboard focus retains a separate visible outline.
When a linked item is outside the viewport or under sticky navigation, a compact
floating preview shows the currently linked CV/JD text. It never scrolls on hover;
each offscreen item has an explicit Show location action. The candidate iframe
uses the parent viewport and mounts the preview in the parent document, with
frame offsets included for navigation. The preview remains reachable by pointer
and keyboard, respects reduced motion, and is removed when the frame unloads.

Date/time fields are entered in Vietnam local time (UTC+07:00). The creation form lets the recruiter choose `draft` or `open` directly (when normalized JD validation succeeds); jobs created in `draft` require explicit JD confirmation on the detail page before opening.

The detail page provides a segmented 100% weight bar for the active scoring criteria. By default, the system divides the score equally among criteria present in the normalized JD. A recruiter may change these weights before new applications are received; submissions already linked to an earlier JD version retain their original score snapshot.

The recruiter and public job lists show the latest posting time. When a job opens without a start date, the opening time is saved in `open_at`. Closing and reopening replaces `open_at` with the new opening time. Recruiters edit JD fields/text, scoring weights and intake limits in the **Chỉnh sửa cấu hình** tab on `/jobs/{job_id}`. The old `/jobs/{job_id}/edit` page URL redirects to that tab; its POST endpoint remains the form submission target. Existing open jobs created before this field was introduced may show “Chưa ghi nhận” because their earlier opening time cannot be recovered reliably; editing the start date records a chosen value.

Candidates apply at `/apply/{job_id}` and submit exactly one PDF or DOCX CV at a time. The server enforces a 10MB limit per CV, a maximum configured quota of 100 CV per job, and checks the PDF/DOCX file signature, not only the filename extension. One required consent covers recruitment processing, anonymized Gemini extraction and recruiter contact for that position. PII redaction runs locally first; only the resulting anonymized CV text and deterministic coordinate evidence are sent to Gemini for extraction. The original PDF, contact data and redaction mapping are never sent. A post-redaction check that still finds direct PII fails closed as `ANONYMIZATION_FAILED`, so no artifact is sent to Gemini. Missing consent, a missing key, a Gemini timeout/quota failure, or invalid model output fails closed as `EXTRACT_FAILED` and creates no scoring JSON. The database keeps an `email_hash` for duplicate detection and never uses contact for scoring. The worker persists `RECEIVED`, `ANONYMIZING`, `ANONYMIZED`, `EXTRACTING`, `EXTRACTED`, `SCORING`, `DONE`, `ANONYMIZATION_FAILED`, `EXTRACT_FAILED`, `SCORING_FAILED`, and `REVIEW_REQUIRED`. Recruiters review one candidate at `/candidates/{submission_id}`; contact stays hidden until the recruiter explicitly opens it, which is recorded in the audit log. Raw uploads older than 14 days are removed when the runtime database is opened.

After submission, the `submitted.html` screen confirms receipt and tracks every CV in that upload batch, including live processing status and the candidate-visible score breakdown when ready. Candidate access tokens authorize the status and result API calls from this screen; the UI does not offer a separate status-page link. Contact details and recruiter ranking are never shown.

The recruiter job page lists candidates by score and provides status/error/marked filters plus submission-period filtering. Recruiters can mark or unmark a candidate from the list or candidate detail page; the marker is saved on the submission and the change is recorded in the audit log. The recruiter candidate page polls the authenticated `/candidates/{submission_id}/progress` endpoint every two seconds while processing is active. It updates the stepper in place, colors only connectors whose previous step is complete, and reloads once a terminal state is reached so the extraction and comparison results appear without manual refresh. The endpoint returns only status and update time, verifies recruiter ownership, and disables response caching.

Recruiters can permanently delete a candidate record from its review page. The operation removes the local raw upload, anonymized PDF, extracted JSON, score, contact data, access tokens and field reviews. It retains only a minimal audit event with the opaque submission ID, actor and deletion time; no PII is retained by that event.

Mỗi job có `version` để chống ghi đè khi hai phiên cùng sửa. Khi job đã có hồ sơ mà JD được sửa, hệ thống tăng `jd_version`, lưu bản chuẩn hóa trong `jd_versions`, và gắn submission mới vào đúng `jd_version_id` để điểm hồ sơ cũ không bị đổi theo JD mới.

Worker lưu đường dẫn artifact anonymized/extracted và tái sử dụng theo `file_sha256` khi cùng CV được nộp cho JD khác, nhưng chỉ tái sử dụng artifact đã được xử lý bằng `layout-gemini` với outbound consent. Chỉ bước scoring chạy lại cho cặp CV–JD mới.

Contact được mã hóa bằng Fernet trước khi lưu vào `contact_json`. Docker Compose chạy với `APP_ENV=production` mặc định và sẽ dừng khi thiếu `CONTACT_ENCRYPTION_KEY` (khóa Fernet 32-byte dạng URL-safe). Không đưa khóa vào Git hoặc file `.env` đã commit. `email_hash` vẫn là hash một chiều dùng cho chống trùng.

Tạo khóa một lần bằng lệnh: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`, sau đó lưu vào secret/environment của máy chạy web.

Mỗi JD dùng đúng sáu nhóm tiêu chí chấm điểm: `experience` (Kinh nghiệm), `skills` (Kỹ năng), `tools` (Công cụ), `education` (Học vấn), `certifications` (Chứng chỉ) và `languages` (Ngoại ngữ). Mặc định hệ thống chia đều tổng 100% cho các nhóm thực sự có trong JD. Khi recruiter sửa tỷ trọng JD sau khi đã có hồ sơ, hệ thống tạo `jd_version` mới. Chỉ CV nộp sau thời điểm đó nhận phiên bản mới; CV cũ giữ snapshot JD và điểm đã chấm. Trong trang ứng viên, recruiter có thể đặt tỷ trọng riêng cho duy nhất một CV, thao tác này lưu audit và có thể khôi phục về tỷ trọng của phiên bản JD đã dùng để chấm CV đó.

JD v2 chỉ chấm yêu cầu ứng viên có nguồn, không tự lấy công nghệ/kỹ năng từ nhiệm
vụ. Các mục tham khảo và diagnostics hiển thị riêng. Blocking chặn scoring và
publish; warning gắn requirement loại item đó. Cờ `review_required` của hợp đồng
cũ vẫn không chặn. Dùng “Trích lại từ JD gốc” để tạo phiên bản mới; snapshot và
điểm của hồ sơ cũ vẫn giữ nguyên.

Giao diện ẩn thông báo `UNRESOLVED_QUALIFICATION_UNITS` vì không chỉ rõ nội dung
JD bị thiếu. Thông báo vẫn được giữ trong dữ liệu trích xuất; bộ đếm và khung
lưu ý chỉ hiển thị khi còn thông báo khác.

Trang so sánh đặt vị trí và kinh nghiệm thành hai cột trong khối đầu của cả
CV và JD; màn hình nhỏ tự xếp dọc. JD chỉ hiển thị yêu cầu kinh nghiệm tại khối
đầu, giữ các tiêu chí gốc và mã bằng chứng để tô màu. Ngoại ngữ giao tiếp/đọc/nghe/nói/viết được tách theo
kết quả scoring. Xanh biểu thị khớp tiêu chí, đỏ là bằng chứng chưa đạt.
Tiêu chí không có thông tin đối chiếu giữ màu trung tính, không có nhãn hay tooltip bổ sung.
Điểm đã lưu cần chấm lại để có các kết quả ngoại ngữ riêng.

Tổng kinh nghiệm CV hiển thị theo năm và tháng, làm tròn đến tháng gần nhất
(ví dụ `1.75` năm thành `1 năm 9 tháng`). Mốc bắt đầu/kết thúc của từng công việc
vẫn hiển thị để đối chiếu; dữ liệu và phép tính chấm điểm không đổi.
Khối đầu CV chỉ hiển thị vị trí và tổng kinh nghiệm; không hiển thị đoạn giải
thích tổng thời gian hoặc khối “Kinh nghiệm dùng để đối chiếu JD”.

Màu vị trí dùng chung alias/nhóm năng lực với scoring trước khi đối chiếu nhóm
nghề của UI. “Kiểm soát chất lượng sản phẩm số” là nhóm kiểm thử phần mềm rộng,
có thể được đáp ứng bởi Manual Tester; không áp nghĩa này cho QC sản xuất.

Nếu cùng email nộp một CV khác cho cùng job, hồ sơ cũ được đánh dấu `is_superseded=1` và không tham gia xếp hạng hiện tại; hồ sơ cũ vẫn được giữ để audit. Cùng email, cùng hash CV và cùng job trong 24 giờ sẽ bị từ chối là nộp trùng. Nếu cùng hash file xuất hiện với email khác, submission mới được đánh dấu `possible_duplicate=1` để recruiter kiểm tra thủ công, không bị tự động từ chối.

Khi một submission ở `EXTRACT_FAILED` hoặc `SCORING_FAILED`, recruiter có thể dùng nút “Thử lại đúng bước lỗi”. Hệ thống tăng `retry_count`, chỉ chuyển lại về đúng bước lỗi và sau ba lần chuyển sang `REVIEW_REQUIRED`; không tự biến lỗi thành điểm 0.

Trên trang chi tiết ứng viên, recruiter bấm trực tiếp số 2, 3 hoặc 4 trong tiến trình để chạy lại từ bước đã chọn đến hoàn tất. Bước 2 khử nhận dạng lại từ CV gốc rồi trích xuất và chấm điểm; bước 3 dùng CV đã khử nhận dạng để trích xuất và chấm điểm; bước 4 chỉ chấm lại từ JSON đã trích xuất. Bước 2/3 bỏ qua cache cũ và cần `gemini_consent`; bước 4 không gọi Gemini. Nếu CV gốc đã hết hạn lưu thì bước 2 bị khóa; bước 3/4 vẫn dùng được khi còn dữ liệu đầu vào tương ứng. Các nút bị khóa khi đang xử lý, lý do hiển thị khi di chuột. Kết quả điểm mới thay thế điểm cũ, giữ nguyên phiên bản JD của hồ sơ và ghi audit theo bước bắt đầu. Nút chạy lại riêng ở đầu trang được bỏ; endpoint `/reprocess` không truyền `start_at` vẫn mặc định từ `EXTRACTING`.

Bấm số bước mở hộp xác nhận trước khi gửi yêu cầu. Bước 2/3 nhắc việc gọi Gemini
và khả năng phát sinh chi phí API; bước 4 ghi rõ không gọi Gemini. Hủy hoặc Escape
không chạy lại. Sau khi xác nhận, cả ba nút và nút xác nhận bị khóa ngay, một trang
chỉ gửi một yêu cầu; server tiếp tục chặn yêu cầu lặp khi hồ sơ đang xử lý.

Khung trái của phần đối chiếu mặc định có hai tab: **Hồ sơ trích xuất** và **CV đã khử nhận dạng**. Recruiter đổi tab để xem lần lượt dữ liệu CV đã trích xuất hoặc PDF đã khử nhận dạng; PDF gốc và dữ liệu liên hệ không được hiển thị tại đây.

Khung phải mặc định có hai tab: **Thông tin trích xuất** hiển thị các yêu cầu JD đã chuẩn hóa để chấm điểm; **JD gốc** hiển thị nguyên nội dung JD được nhập từ text/Markdown hoặc JSON. Với JD nhập từng trường, hệ thống hiển thị dữ liệu đã nhập dưới dạng JSON có định dạng. JD gốc được lưu theo từng phiên bản JD và trang ứng viên ưu tiên hiển thị đúng snapshot đã dùng để chấm hồ sơ; dữ liệu cũ chưa có snapshot được gắn nhãn bản hiện tại.

Cả bốn tab ở hai khung đối chiếu (dùng chung cho màn hình recruiter và candidate) đều có thể kéo thả sang khung còn lại, sắp xếp lại thứ tự trong cùng khung (bằng chuột hoặc `Shift + ArrowLeft/ArrowRight`), hoặc chuyển khung bằng bàn phím (`Alt + ArrowLeft/ArrowRight` khi đang focus vào tab) mà không tải lại trình xem PDF hay gọi lại xử lý phía máy chủ. Người dùng có thể kéo đường phân cách ở giữa (hoặc dùng phím mũi tên khi focus vào đường phân cách) để chỉnh độ rộng hai khung và bấm **Khôi phục bố cục mặc định** để đưa bố cục, thứ tự và tab đang mở về trạng thái ban đầu. Trên màn hình nhỏ (`<= 850px`), hai khung tự xếp dọc thay vì ép cạnh nhau. Bố cục tùy chỉnh chỉ áp dụng trong phiên xem trang hiện tại.

Trang chi tiết JD và trang nộp CV hiển thị riêng tiêu chí bắt buộc/ưu tiên, bao gồm từng điều kiện kinh nghiệm, kỹ năng, công cụ, học vấn, chứng chỉ và ngoại ngữ. Ngoại ngữ có ngưỡng CEFR thì hiển thị kèm mức tối thiểu; nhiều tiêu chí kinh nghiệm không bị gộp thành một số năm.

Nếu JD JSON chuẩn hóa bị lưu trong trường mô tả hiển thị, các trang recruiter và candidate sẽ ẩn phần JSON kỹ thuật khỏi khu vực mô tả. JSON nguồn vẫn được giữ trong dữ liệu JD để phục vụ xem và chuẩn hóa.

The direct Python command defaults to SQLite and local files for zero-setup development. The local Compose stack uses PostgreSQL plus local filesystem uploads so it exercises the planned database engine without needing AWS credentials. On AWS, the recruiter UI uses PostgreSQL on EC2 and a private S3 bucket for raw uploads and derived artifacts; the EC2 instance role supplies S3 access, so no AWS access keys belong in `.env`. Set `OBJECT_STORAGE_BACKEND=s3`, `S3_BUCKET`, and `AWS_REGION` in the server-only environment. The bucket must have Block Public Access enabled and the EC2 role should be limited to the bucket's object operations. Temporary processing files are removed after the worker finishes, and raw uploads are removed after 14 days. Use synthetic/anonymized files only and never commit the database, uploads, or credentials.

Moving an existing deployment from SQLite/local files to PostgreSQL/S3 requires a one-time data and artifact migration. Do not deploy the PostgreSQL Compose configuration over an existing UI deployment until its existing SQLite database and referenced files have been migrated and verified; otherwise the UI will start with an empty PostgreSQL database and existing local file paths will not resolve from S3.

### Preserve and migrate an existing installation

The migration utility is `src/ui/scripts/migrate_sqlite_to_postgres.py`. It copies recruiter/job/submission records, JD snapshots, review/audit data, candidate access tokens, and the files referenced by submissions. Local artifacts are uploaded to the configured private S3 bucket and database paths are changed to `s3://...` references in the PostgreSQL copy. The utility never deletes or edits the SQLite source or source files. The PostgreSQL destination must be empty; it aborts if any destination table already contains rows. Make an independent backup before migration and retain it until the migrated site has been checked.

Run migration only after the PostgreSQL/S3 deployment is prepared, while candidate submissions and recruiter edits are paused. Copy a consistent SQLite backup and the matching `data/private` files to a private staging directory on the EC2 host. Do not put that staging directory in Git, a public S3 bucket, or a shared log. The EC2 web container can read AWS permissions from its instance role. Copy staging into its runtime volume (replace the container name with the active web container):

```bash
docker cp /secure/staging/ui.sqlite3 <web-container>:/runtime/migration-staging/ui.sqlite3
docker cp /secure/staging/data-private <web-container>:/runtime/migration-staging/data-private
```

First run the default dry run. This initializes/updates the PostgreSQL schema but copies no rows or objects. It prints counts only, not candidate names or file paths:

```bash
docker compose exec web python src/ui/scripts/migrate_sqlite_to_postgres.py \
  --sqlite /runtime/migration-staging/ui.sqlite3 \
  --source-data-root /runtime/migration-staging/data-private
```

Review that the target is empty, the counts match expectations, and no referenced anonymized/extracted files are missing. Raw uploads already removed by the 14-day retention rule are reported and stop preflight by default. If retaining those records without their expired raw files is acceptable, explicitly add `--allow-missing-raw`; the record remains but its raw file cannot be recovered or reprocessed.

After the dry run, run the same command with `--execute`, review the printed counts, and type `MIGRATE` at the prompt. Do not run this against a non-empty production database. Verify recruiter login, representative jobs and JD versions, candidate counts, PDF previews, extraction views, and score details before reopening submissions. Keep the original SQLite backup and staging copy until that review is complete; do not run the migration twice against a populated PostgreSQL target.

The script has synthetic tests for preflight, missing raw files, row copies, artifact uploads, and source preservation. It does not inspect the real `data/private` tree unless an operator explicitly runs it with a private source path.

### Docker / Chạy bằng Docker

Build and start the UI container from the repository root:

```powershell
docker build -f src/ui/Dockerfile -t cv-anonymizer-ui .
docker run --rm -p 8001:8001 cv-anonymizer-ui
```

Then open `http://127.0.0.1:8001/`.

### Tests / Kiểm thử

From the repository root, run:

```powershell
python -m pytest src/ui/tests -q
```

The tests use synthetic data only and do not read `data/private/`.

`src/ui/tests/test_pipeline_worker.py` verifies the complete synthetic PDF flow
from upload through anonymization, extraction and scoring. It also verifies
that a scoring retry still works after raw-upload retention removes the source
file.

## Manual AWS deployment / Deploy thủ công lên AWS

The repository workflow [`deploy-ui-aws.yml`](../../.github/workflows/deploy-ui-aws.yml)
deploys this UI to the prepared EC2 host. It is manual-only and deploys only
the `web` service; the anonymizer API and `viewer.daole.me` remain separate.

Run it from GitHub:

1. Open **Actions → Deploy Recruiter UI to AWS**.
2. Click **Run workflow**.
3. Enter `main` as the ref unless a reviewed branch is intentionally being tested.
4. Confirm the UI tests pass, then open `https://cvanonymizer.daole.me`.

The workflow expects the `DEPLOY_PATH` GitHub Actions environment secret. The
EC2 checkout must already contain this repository and Docker Compose. The
self-hosted runner executes the deployment locally on EC2, so no SSH key is
stored in GitHub Actions. The server-only `.env.aws` defines the PostgreSQL
password, recruiter credentials, `S3_BUCKET`, `AWS_REGION`,
`CONTACT_ENCRYPTION_KEY`, and the LLM key. The EC2 instance role grants S3
access, so no AWS access key is stored in GitHub Actions. The workflow runs:

```bash
git fetch origin <ref>
git checkout <ref>
git pull --ff-only origin <ref>
docker compose --env-file .env.aws -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.aws.yml up -d --build postgres web
```

For Nginx, use the example config at
[`deploy/nginx/cvanonymizer.daole.me.conf.example`](../../deploy/nginx/cvanonymizer.daole.me.conf.example),
point `cvanonymizer.daole.me` to the EC2 Elastic IP, and proxy the domain to
`http://127.0.0.1:8001`. Do not expose port 8001 publicly. Enable HTTPS with
Certbot after the HTTP proxy works. If a deployment is bad, check the previous
commit with `git log --oneline -5`, check it out on EC2, and rebuild the `web`
service.
