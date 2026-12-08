# src/ui/tests

## 1. What does this directory do? / Thư mục này làm gì?

This directory contains regression tests for the recruiter UI in `src/ui`.

Thư mục này chứa regression test cho recruiter UI trong `src/ui`.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [test_ui.py](test_ui.py) — authentication, job creation, and upload validation tests / test đăng nhập, tạo job và kiểm tra file upload.
- [test_jd_plain_text.py](test_jd_plain_text.py) — plain pasted JD creation, retry of stale extraction, persistence and HTML counts, using the real parser with synthetic Gemini transport responses.
- [test_comparison_evidence.py](test_comparison_evidence.py) — evidence-path colors, late responsibility proofs, role/experience independence and actual JD-chip JavaScript (Node required for that check).
- [test_shared_comparison.py](test_shared_comparison.py) — shared group percentages/evidence rendering, version snapshots, candidate token isolation/expiry and anonymized-artifact boundaries, using synthetic records.
- [test_comparison_hover.py](test_comparison_hover.py) — recorded proof links, two-way hover/focus, clearing, nested proof paths and direct many-to-many links without transitive expansion; actual JavaScript runs with Node.
- [test_jd_v2_ui.py](test_jd_v2_ui.py) — source context, diagnostic severity and status banners, escaped text, legacy version labels, publish gates and immutable JD snapshots.
- [test_submission_restart.py](test_submission_restart.py) — numbered restart buttons, stage routing, artifact/consent prerequisites, ownership and duplicate-request guards.
- [test_review_states.py](test_review_states.py) — exclusive review groups, state transitions, owner authorization, audit, invalid states and legacy schema upgrade without altering scores/contact.
- [test_job_rounds.py](test_job_rounds.py) — independent recruitment rounds, sequence allocation, snapshot preservation, intake/weight validation, stale forms and owner isolation.
- [test_job_publication.py](test_job_publication.py) — first publication per round, seven-day badge boundaries, reopening, schedule changes and legacy timestamp migration.

## 3. How do I use it? / Sử dụng như thế nào?

From the repository root run:

```powershell
python -m pytest src/ui/tests -q
```

Tests use synthetic fixtures and must not read real files from `data/private/`.

Test dùng fixture synthetic và không được đọc file thật trong `data/private/`.
