# Documentation reorganization mapping
- Status: accepted
- Date: 2026-10-29
- Audience: Dao, reviewers
- Scope: Mapping of every Markdown file that existed under `docs/` on this branch before reorganization. Local folders outside the repository were not accessible.
- Related files: [Documentation map](../README.md), [Archive](../archive/README.md)

| Source file | Destination | Action | Reason |
|---|---|---|---|
| `docs/anonymization-rules.md` | `docs/modules/anonymize.md` | di-chuyen | Module policy belongs with the anonymize module. |
| `docs/architecture.md` | `docs/architecture.md` | giu-nguyen | Active architecture document; header and links refreshed. |
| `docs/dataset.md` | `docs/dataset.md` | giu-nguyen | Active data policy; header added. |
| `docs/extraction-plan.md` | `docs/archive/extraction-plan.md` | di-chuyen | Historical plan is preserved; active module overview is separate. |
| `docs/pipeline.md` | `docs/pipeline.md` | giu-nguyen | Active pipeline document; header and links refreshed. |
| `docs/tong-hop-quy-trinh-du-an.md` | `docs/archive/tong-hop-quy-trinh-du-an.md` | di-chuyen | Long historical summary preserved; `docs/overview.md` is the short map. |
| `docs/prompt-giao-viec-end-to-end-cho-ai-implement.md` | `docs/prompts/prompt-giao-viec-end-to-end-cho-ai-implement.md` | di-chuyen | Prompt documents are grouped together. |
| `docs/extract/phuong-phap-trich-xuat-chuan-cho-ai-implement.md` | same path | giu-nguyen | Explicitly required to remain unchanged in the prompt; only metadata header added. |
| `docs/boss-test/README.md` | same path | giu-nguyen | Boss-test entry point remains in its existing folder. |
| `docs/boss-test/DE_XUAT_API_VA_LUU_TRU.md` | `docs/boss-test/api-va-luu-tru.md` | di-chuyen | Rename to kebab-case; content preserved. |
| `docs/boss-test/GIAO_DIEN_CHE_CV_SPEC.md` | `docs/boss-test/ui-spec.md` | di-chuyen | Rename to kebab-case; content preserved. |
| `docs/boss-test/NHIEM_VU_API_UI.md` | `docs/boss-test/tracking-plan.md` | di-chuyen | Rename to kebab-case; content preserved. |

## Scope limitation

The prompt also names `~/workspace/cv-parsing-research/` and
`~/workspace/your_files/thesis-decisions/`. Those paths are not present in this
repository workspace, so no files were invented, deleted, or claimed to be
reorganized there.

No accepted ADR files existed in `docs/decisions/`; `DECISIONS.md` records that
fact and does not create an ADR.
