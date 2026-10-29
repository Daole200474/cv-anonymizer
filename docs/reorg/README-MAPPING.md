# README mapping

## Scope

This inventory covers repository-facing directories, active modules, documentation groups, tests, reports, and local sensitive runtime roots. Internal implementation folders with fewer than three files and no subdirectory are documented by their parent README instead of receiving a new README.

The external `cv-parsing-research` folder is intentionally out of scope. Local
README files under `data/private/` were created for safety but remain ignored by
Git and are not included in the PR.

| Directory | README before | Action | Excess content moved to |
|---|---|---|---|
| repository root | yes, many sections | viet-lai-theo-3-cau-hoi | Safety → `AGENTS.md`; contribution workflow → `CONTRIBUTING.md`; pipeline → `docs/pipeline.md` and `docs/architecture.md`. |
| `.github/` | no | tao-moi | CI/template description stays in `.github/README.md`. |
| `docs/` | no | tao-moi | Existing docs are mapped by the docs README. |
| `docs/boss-test/` | yes, many sections | viet-lai-theo-3-cau-hoi | Detailed requirements remain in its linked files. |
| `docs/e2e-local/` | yes, many sections | viet-lai-theo-3-cau-hoi | Detailed inventory remains in `00-kiem-ke.md`. |
| `docs/extract/` | no | tao-moi | Extraction method remains in its linked file. |
| `docs/papers/` | no, below threshold | khong-tao-vi-duoi-nguong | Papers group is empty except `.gitkeep`. |
| `data/` | yes, many sections | viet-lai-theo-3-cau-hoi | Runtime details remain local-only. |
| `data/private/` | no, ignored | tao-readme-an-toan-cho-thu-muc-nhay-cam | Local-only safety README; not force-added. |
| `data/private/raw/` | no, ignored | tao-readme-an-toan-cho-thu-muc-nhay-cam | Local-only input rules. |
| `data/private/anonymized/` | no, ignored | tao-readme-an-toan-cho-thu-muc-nhay-cam | Local-only output rules. |
| `data/private/extracted/` | no, ignored | tao-readme-an-toan-cho-thu-muc-nhay-cam | Local-only extraction rules. |
| `data/private/reviews/` | no, ignored | tao-readme-an-toan-cho-thu-muc-nhay-cam | Local-only review rules. |
| `data/private/audit/` | no, ignored | tao-readme-an-toan-cho-thu-muc-nhay-cam | Local-only mapping rules. |
| `data/private/api/` | no, ignored | tao-readme-an-toan-cho-thu-muc-nhay-cam | Local-only API runtime rules. |
| `report/` | no | tao-moi | Report ownership and safety. |
| `report/slides/` | no, below threshold | khong-tao-vi-duoi-nguong | Empty placeholder documented by `report/README.md`. |
| `report/figures/` | no, below threshold | khong-tao-vi-duoi-nguong | Empty placeholder documented by `report/README.md`. |
| `src/` | no | tao-moi | Module map in `src/README.md`. |
| `src/anonymize/` | yes, many sections | viet-lai-theo-3-cau-hoi | Detailed legacy README preserved in `docs/archive/anonymize-readme-legacy.md`; server notes remain in `README_SERVER.md`. |
| `src/anonymize/ui/` | yes, many sections | viet-lai-theo-3-cau-hoi | Legacy detail preserved in `docs/archive/anonymize-ui-readme-legacy.md`. |
| `src/anonymize/tests/` | no | tao-moi | Test details summarized; test files remain the source of truth. |
| `src/anonymize/src/cv_privacy_processor/` | no | tao-moi | Internal package details summarized at the package boundary. |
| `src/extract/` | yes, many sections | viet-lai-theo-3-cau-hoi | Detailed legacy README preserved in `docs/archive/extract-readme-legacy.md`. |
| `src/scoring/` | no | tao-moi | Module purpose and CLI boundary. |
| `src/ui/` | yes, short | viet-lai-theo-3-cau-hoi | Existing run details condensed to the module boundary. |
| `src/e2e_local/` | no | tao-moi | Synthetic runner boundary only. |
| `tests/` | no | tao-moi | Test command and direct test files. |

No code, schema, ADR, or runtime data was changed by this README task.
