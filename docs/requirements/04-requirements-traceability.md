# Ma trận truy vết yêu cầu

Đây là bảng truy vết cho khóa luận tốt nghiệp. Mỗi dòng liên kết yêu cầu chức năng với tài liệu thiết kế, mã nguồn triển khai và bằng chứng kiểm thử tự động. Một yêu cầu chỉ đạt trạng thái `Đã xác minh` khi có test case kiểm tra thực tế và chạy thành công.

| Mã | Yêu cầu | Tài liệu thiết kế | Code triển khai | Bằng chứng test | Trạng thái |
|---|---|---|---|---|---|
| FR-01 | Nhập nội dung JD văn bản và chuẩn hóa về cùng một schema thống nhất | `architecture/03-data-model.md` | `src/scoring/jd.py`, `src/ui/app.py` | `src/ui/tests/test_ui.py::test_pasted_jd_normalizes_or_blocks_publish_until_retried`, `src/ui/tests/test_ui.py::test_job_creation_requires_pasted_jd_text_and_initializes_equal_weights` | Đã xác minh |
| FR-02 | Recruiter phải xem và xác nhận JD trước khi đăng; JD chưa xác nhận bị chặn mở | `requirements/srs.md`, `requirements/business-rules.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_fr02_unconfirmed_jd_cannot_be_opened_without_confirmation` | Đã xác minh |
| FR-03 | Trạng thái Job (draft, open, closed, archived), thời gian UTC và hiển thị giờ Việt Nam | `requirements/srs.md`, `architecture/03-data-model.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_job_tabs_archive_and_open_metadata`, `src/ui/tests/test_ui.py::test_job_posted_time_tracks_latest_open_transition` | Đã xác minh |
| FR-04 | Kiểm tra thời gian và quota khi nhận CV | `requirements/business-rules.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_job_quota_cannot_exceed_requirement_cap`, `src/ui/tests/test_ui.py::test_public_listing_hides_closed_jobs_and_closed_apply_is_rejected`, `src/ui/tests/test_ui.py::test_concurrent_submissions_strictly_respect_quota` | Đã xác minh |
| FR-05 | Kiểm tra nội dung PDF/DOCX thật qua PyMuPDF page count và ZIP XML, giới hạn 10 MB | `architecture/02-api-spec.md` | `src/ui/app.py` (`valid_cv_signature`) | `src/ui/tests/test_ui.py::test_docx_signature_verification_rejects_fake_zip_and_accepts_real_docx`, `src/ui/tests/test_ui.py::test_pdf_signature_verification_rejects_fake_pdf_and_accepts_real_pdf` | Đã xác minh |
| FR-06 | Một pipeline anonymize/extract, JSON được dùng lại cho nhiều lần chấm | `architecture/01-solution-architecture.md` | `src/extract/src/cv_extraction/pipeline/document.py`, `src/anonymize/`, `src/ui/pipeline_worker.py` | `src/extract/tests/test_extractor.py::test_extract_document_matches_sample_contract`, `src/anonymize/tests/test_end_to_end.py`, `src/ui/tests/test_pipeline_worker.py::test_synthetic_pdf_submission_runs_the_complete_pipeline`, `src/ui/tests/test_pipeline_worker.py::test_scoring_retry_works_after_raw_upload_retention` | Đã xác minh |
| FR-07 | Chấm CV–JD deterministic, mỗi cặp CV và phiên bản JD tạo kết quả độc lập | `docs/modules/scoring.md` | `src/scoring/rubric.py` | `src/scoring/tests/test_scoring.py::test_score_is_deterministic_and_contains_evidence` | Đã xác minh |
| FR-08 | Recruiter xem evidence và ranking; che tên file gốc trước khi reveal contact | `docs/modules/ui.md` | `src/ui/templates/candidate.html`, `src/ui/app.py` | `src/ui/tests/test_ui.py::test_candidate_filename_hidden_before_reveal`, `src/ui/tests/test_ui.py::test_candidate_status_and_result_api` | Đã xác minh |
| FR-09 | Candidate tra cứu kết quả/evidence qua token, không xem ranking hay CV khác | `requirements/srs.md`, `architecture/02-api-spec.md` | `src/ui/app.py` (`/applications/{id}/result`) | `src/ui/tests/test_ui.py::test_candidate_status_and_result_api` | Đã xác minh |
| FR-10 | Reveal contact chỉ thực hiện khi shortlist, ghi audit event đầy đủ | `architecture/03-data-model.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_submission_quota_and_recruiter_trust_reveal_audit`, `src/ui/tests/test_ui.py::test_contact_reveal_requires_candidate_permission` | Đã xác minh |
| FR-11 | Ghi đè confidence lưu riêng với model, tính qua `effective_confidence` | `requirements/srs.md`, `docs/modules/scoring.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_submission_quota_and_recruiter_trust_reveal_audit` | Đã xác minh |
| FR-12 | Quy tắc nộp lại dùng hash CV/email; bản cũ lưu audit nhưng loại khỏi ranking | `requirements/srs.md`, `requirements/business-rules.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_contact_hash_and_duplicate_submission`, `src/ui/tests/test_ui.py::test_submit_requires_name_email_phone_and_valid_email`, `src/ui/tests/test_ui.py::test_concurrent_duplicate_submissions_rejected`, `src/ui/tests/test_ui.py::test_submit_rollback_cleans_up_written_raw_files` | Đã xác minh |
| FR-13 | Khóa lạc quan (optimistic locking) khi sửa JD, trả 409 nếu version đã cũ | `architecture/02-api-spec.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_stale_job_version_is_rejected`, `src/ui/tests/test_ui.py::test_recruiter_rest_api_contract_and_audits` | Đã xác minh |
| FR-14 | Versioning JD khi đã có application, không ghi đè version cũ | `architecture/03-data-model.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_job_edit_with_existing_applications_creates_new_jd_version` | Đã xác minh |
| FR-15 | Thử lại tại đúng bước lỗi (tối đa 3 lần), cập nhật retry count | `requirements/business-rules.md` | `src/ui/app.py` | `src/ui/tests/test_ui.py::test_failed_submission_retry_stays_at_failed_module_and_caps_at_three` | Đã xác minh |

Trạng thái hợp lệ là `Đã lập kế hoạch`, `Đang làm`, `Cần xác minh`, `Đã xác minh` hoặc `Bị chặn`. Cập nhật bảng khi code hoặc bằng chứng kiểm thử thay đổi.

## Đo lường synthetic

Chỉ số PII trực tiếp được đo lặp lại bằng fixture an toàn
`src/anonymize/tests/fixtures/synthetic_pii_eval.json` và script
`src/anonymize/scripts/evaluate_synthetic.py`. Script báo precision, recall và
F1 theo entity type, không đọc hoặc ghi `data/private/`. Test regression là
`src/anonymize/tests/test_synthetic_evaluation.py`. Kết quả trên fixture
synthetic không thay thế đánh giá local trên dữ liệu thật đã được phê duyệt.
