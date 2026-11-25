# Scoring module

This module receives validated JD JSON and extracted anonymized CV JSON files, then compares them using a deterministic rubric. JD TXT/Markdown normalization belongs to `src/extract/src/jd_extraction/`; scoring never lets an LLM decide the candidate score.

## Term matching

Requirement/candidate text is compared in four deterministic tiers:

1. **Capability group**: requirement and candidate belong to one shared family from [`data/rubrics/matching-aliases.json`](../../data/rubrics/matching-aliases.json) (for example "relational database" matches "MySQL" or "PostgreSQL"; "issue tracking tool" matches "Jira").
2. **Canonical phrase**: phrase-level alias resolution (for example "SQL Server", "MSSQL" and "PostgreSQL" all resolve toward the `sql` family; "RESTful APIs" and "Rest API" resolve to the same canonical phrase), with containment after resolution.
3. **Exact / substring containment** on the normalised phrases.
4. **Token-subset fallback**: a free-form requirement matches when at least two of its tokens all appear in the candidate text.

The alias and capability-group tables are data-driven (`data/rubrics/matching-aliases.json`); editing that file changes matching without code changes. If the file is absent the rubric degrades to the exact/substring/token-subset tiers only.

## Run with canonical JD JSON

From the repository root:

```powershell
.\src\scoring\scripts\run-scoring.ps1 `
  -CvDir .\src\scoring\examples\cv `
  -Jd .\data\private\jd\normalized\<job-id>.json
```

Runtime output is written to `data/private/results/scoring/<run-id>/` unless `-OutputDir` is provided. It contains `normalized-jd.json`, `results.json`, `manifest.json`, and `ranking.html`.

Open the generated `ranking.html` directly when you need the deterministic scoring report. The former standalone JSON dashboard has been removed; this report is generated from validated CV/JD JSON by the scoring command.

## Normalize a TXT/Markdown JD with Gemini

Set `LLM_API_KEY`, `LLM_MODEL`, and optionally `LLM_GEMINI_BASE_URL` in the current PowerShell session. Then provide weights as JSON because a text JD does not contain a reliable weight declaration:

```powershell
.\src\scoring\scripts\run-scoring.ps1 `
  -CvDir .\src\scoring\examples\cv `
  -Jd .\src\scoring\examples\jd\jd-manual-tester.txt `
  -WeightsJson "{`"experience`":0.20,`"skills`":0.30,`"tools`":0.25,`"education`":0.10,`"certifications`":0.10,`"languages`":0.05}"
```

TXT parsing calls Gemini, then validates the returned JD JSON. Without an API key, the parser stops with `PARSER_BLOCKED` rather than inventing a JD. Tests can use `--mock-jd-json` with the Python CLI.

An experience criterion is scoreable only when the JD explicitly states a numeric
duration. If Gemini incorrectly labels a qualitative statement such as
"experience with SQL" as `experience` without a number of years, the text-parser
omits that item and records it in `uncertain_fields`; it does not block the whole
JD or invent a duration. Direct JSON input remains strictly validated.

Qualitative JD requirements such as teamwork or a named technology described
only as "experience with" are normalized into `review_requirements[]`. They are
visible as reference information but are deliberately excluded from the scoring
rubric. Before Gemini receives a text JD, local filtering removes benefits,
compensation, contact details, work schedule and location.

For a requirement with `alternatives[]` and `minimum_matches`, scoring counts
the distinct matching options and requires at least that number. For example,
“2 of TypeScript, Python, Rust” matches a CV evidencing TypeScript and Python;
it does not require Rust as well.

For numeric experience alternatives such as “2 years of Java or .NET”, each
option is matched only against dated work records that mention that option. The
candidate's total experience is never used as a substitute for domain evidence.

### Normalize JD only / Chỉ trích xuất JD sang JSON

For parser testing, no manual weights are required and CV scoring is skipped:

```powershell
.\src\scoring\scripts\run-scoring.ps1 `
  -CvDir .\data\private\cv\extracted `
  -Jd .\data\private\jd\raw\Manual_Tester.md `
  -NormalizeOnly
```

The validated JSON is written to `data/private/jd/normalized/Manual_Tester/normalized-jd.json`. Default weights are attached as metadata for later scoring.

## Contract

The scoring criteria are `experience`, `skills`, `tools`, `education`, `certifications`, and `languages`. Only criteria present in the JD are active. Their default weights are split equally and always sum to `1.0`; recruiters can adjust only those active criteria. Within one criterion, required requirements contribute 70% and preferred requirements contribute 30% when both are present; when a criterion has only one priority level, that level contributes its full score.

Scores are derived review signals. They are not hiring decisions. Missing evidence is reported as “Không thấy trong CV”, and uncertain fields from the CV are carried into the result.

For a JD language requirement expressed in CEFR, an explicit CV CEFR is used first. The named levels `Beginner`, `Elementary`, `Pre-intermediate`, `Intermediate`, `Upper intermediate`, `Advanced`, `Fluent`, and `Native` are mapped conservatively to A1, A2, A2, B1, B2, C1, C1, and C2 respectively. A language name without a stated level or score is not enough to satisfy a CEFR threshold.

## Score result contract

Each candidate result contains `overall_fit_percent` (and the legacy-compatible `score`), six `axis_scores`, and `requirement_results`. Every JD requirement is reported as `matched`, `not_matched`, or `not_evidenced`, together with field-level evidence (`path`, `evidence_ids`) or an explainable gap.

The result also includes `estimated_level`, an advisory level derived from `data/rubrics/candidate-level-framework.json`. It never changes the deterministic CV-JD score and must not be used as an automatic rejection decision. Team size is level evidence only when the project role demonstrates leadership; a missing field remains `not_evidenced`.

If a JD does not mention a criterion, that criterion is returned as `score: null` with `status: "not_specified"`; it is not treated as 100%. The final score is normalized over the active criteria only, and the report records `active_criteria`, `active_weight`, and `effective_weights`.
