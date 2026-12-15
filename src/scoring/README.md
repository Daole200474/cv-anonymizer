# Scoring module

This module receives validated JD JSON and extracted anonymized CV JSON files, then compares them using a deterministic rubric. JD TXT/Markdown normalization belongs to `src/extract/src/jd_extraction/`; scoring never lets an LLM decide the candidate score.

Technical criteria search both CV technical-skills and tools collections, so a
tool listed under skills remains usable evidence; JD axis weights remain separate.
Explicitly negated evidence is removed before exact, alias, capability or semantic
matching. A negated noun list stays negated until a contrast or explicit positive
statement; `NoSQL`, `not only` and statements such as `no errors` are preserved.
`SQL Querying` requires SQL/query-writing evidence: naming SQL Server or PostgreSQL
alone satisfies database familiarity, not query-writing skill. Open capabilities
accept supported equivalents (for example Insomnia for API Testing Tool); explicit
closed product choices retain their original restrictions.

JD v2 scores only source-grounded candidate qualifications in `requirements[]`.
Responsibilities, technical environment and `review_requirements[]` supply no
score. A warning attached to a requirement excludes that item; a blocking
diagnostic or no scoreable requirements prevents scoring and publication.
CV skills, tools, work and project evidence remain available for comparison.
Legacy JD contracts remain readable with their original behavior; re-extraction
creates a new JD version without rewriting existing submission snapshots.
See [ADR-007](../../docs/architecture/adr/ADR-007-jd-v2-source-contract.md).

Experience results include `experience_comparison`: scope, threshold, observed
duration and source work paths. Choice requirements record durations per option,
without adding them together. Missing scoped evidence has a null duration. This
metadata explains the existing score and does not alter the scoring rules.

Experience points use proportional duration credit by default:
`min(observed_relevant_years / minimum_years, 1)`, or zero without usable evidence.
For example 7/8 earns 87.5%, while its requirement status remains `not_matched`
until 8 years are evidenced. Scoped requirements use only relevant dated work;
their duration never defaults to the CV total. Each choice option is evaluated
separately; the best N option credits are averaged for a minimum-N choice.
Required/preferred aggregation remains 70/30 when both exist. An explicit
`scoring_policy.experience_mode=binary` retains all-or-nothing points. Stored
results are unchanged until rescored.

Scoped experience requires affirmative specialty evidence in the dated job role
or responsibilities. Shared generic words such as “phát triển” or “development”
do not establish a specialty, and semantic similarity cannot substitute for it.
Frontend/backend experience requires an explicit corresponding job role or a
direct development task; consuming or integrating another team's APIs is not
proof of developing that side. Negated and extraction-blocked evidence is excluded.
The same checks apply to alternative experience scopes. Re-score stored results
after updating; historical scores are not rewritten automatically.

Independent language abilities are scored as separate rows with stable child
IDs: reading-only evidence earns the reading portion of an English
communication-and-reading requirement. Numeric thresholds and priority still
apply to each portion. Missing communication evidence means `not_evidenced`,
not proof of inability. Generic software-testing experience accepts a dated
Manual Tester role; a specific manual-testing requirement remains narrower.
STLC and Agile/Scrum are distinct competencies, never interchangeable aliases.

Project-specific education policy: when an IT-family major requirement
explicitly permits related fields, Project Management / Quản lý dự án is an
accepted related major. This is the configured project rule, not an assertion
that Project Management and Information Technology are synonyms. The whitelist
lives in `capability_groups["it-related education (project policy)"]` in the
matching rubric. A strict IT-major requirement does not use this allowance,
including through semantic similarity. The required degree tier still applies;
a lower or unrecognized degree cannot borrow a higher unrelated degree.
Evidence is marked `related_education_policy` and retains its original education
path and major, so comparison highlighting does not relabel the CV degree.

Full IELTS results with a valid positive overall band are accepted as evidence
for unquantified English reading, writing, listening and speaking requirements
(and communication through listening/speaking). This is an explicit scoring
policy based on the [four assessed IELTS skills](https://ielts.org/take-a-test/your-results/ielts-scoring-in-detail),
not a guarantee that every component attained the overall score. A value such as
`IELTS band 6.5` in the certificate name can supply the missing numeric score
without rewriting stored CV JSON. Explicit overall thresholds still apply.
No CEFR conversion, component score or certificate expiry is invented.
Life Skills, preparation/mock courses, missing/invalid bands and single-skill
results do not establish a full four-skill result. Evidence keeps its original
`certifications[index]` path so the certificate can be highlighted alongside
English. A certificate blocked by extraction uncertainty remains excluded.

## Term matching (5-tier Hybrid)

Requirement/candidate text is compared in five deterministic tiers:

1. **Exact or canonical alias (`exact_or_alias`)**: Unicode word-boundary alias resolution from [`data/rubrics/matching-aliases.json`](../../data/rubrics/matching-aliases.json) covering English and Vietnamese IT synonyms (for example `"MSSQL"` to `"sql server"`, `"Kiểm thử hồi quy"` to `"regression testing"`, `"Cử nhân"` to `"bachelor"`). True synonym chains are flattened to their terminal canonical term at load time; cycles terminate deterministically and canonical phrases are protected from shorter substring aliases. NFKC normalization also supports decomposed Vietnamese diacritics. Prefer mapping each spelling directly to the canonical term when maintaining the table.
2. **One-way capability group (`capability_group`)**: when a JD specifies a parent capability family (for example `"Relational Database"`, `"Frontend Framework"`, `"SQL"`, `"Issue Tracking / Defect Management Tool"`), concrete member technologies in the CV (`"PostgreSQL"`, `"React"`, `"Jira"`) satisfy it. Sibling products never cross-match (`"React"` does not match `"Vue"`).
3. **Token-boundary phrase containment (`phrase_boundary`)**: candidate text contains the full requirement token sequence on word boundaries (preventing substring traps such as `"Java"` matching `"JavaScript"` or reverse containment).
4. **Significant token-subset fallback (`token_subset`)**: a multi-word requirement matches when at least two significant tokens all appear in the candidate text without violating technology guards.
5. **Guarded local multilingual Bi-Encoder (`semantic`)**: when `fastembed` is installed locally (`pip install -e "./src/scoring[semantic]"`), paraphrased and bilingual skill/responsibility descriptions are compared with frozen ONNX `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` embeddings. A **Hard-Entity Guard** (`distinct_entities`) and **Exclusive-Qualifier Guard** prevent specific named technologies or conflicting specialties (for example `"Manual testing"` vs `"Automated performance testing"`) from fuzzy-matching.

Semantic fallback also requires evidence of the requested task and scope, both
in the complete evidence item and in the specific text span being compared.
For example data structures alone cannot establish database design, manual
testing cannot establish unit testing, and using AI in a product cannot establish
AI-assisted programming. Named methods/protocols such as Gitflow and OpenID
Connect need explicit canonical evidence. Compound requirements retain the
scope of their components, such as query optimization or test coverage.
Concrete paraphrases remain eligible (for example isolated tests of individual
functions for unit testing). These checks are necessary conditions, not new
aliases or sufficient proof; eligible pairs must still pass the configured
similarity threshold. The default threshold is 0.70. Tiers 1–4 and existing
saved results are unchanged; rescore to apply the new fallback behavior.
Any before/after rerun on cases already inspected is a development comparison,
not independent validation of matching accuracy.

`Kiểm thử` and digital/software quality-control labels use the broad QA
capability. Manual testing satisfies that broad requirement; generic testing
does not prove manual testing, and automation does not become its synonym.
Role colors reuse this deterministic matcher before the UI role-family fallback,
so new canonical aliases can apply to both scoring and role presentation.
Related role families remain neutral rather than a proven exact match.

For a generic `MS Office` / `Microsoft Office` requirement, an explicitly named
Office application such as Microsoft Excel, Word or PowerPoint is accepted
through a one-way capability group. This project policy does not establish
mastery of the entire suite: a specific Word requirement still needs Word
evidence, and generic Office evidence does not establish Excel or its advanced
features. Product names normalize individually; Excel and Word are not aliases.

The 2026-12-04 collected QA batch was imported additively: 406 aliases were
added while all 627 pre-existing mappings were preserved. English, Vietnamese
and unaccented variants resolve to the existing canonical names. Existing
capability members and entity guards were retained. Conflicting taxonomy
changes (such as separating API from REST API or load from performance testing)
were deferred rather than silently changing existing scoring. Generic skills
from the incoming `distinct_entities` list were not imported as hard entities.
Product/activity phrases such as `Postman API testing` are kept as evidence of
both terms rather than replaced with a bare product name. The batch changes
vocabulary coverage; it does not calibrate the semantic threshold or establish
an accuracy percentage on real CV/JD data.

The [source-backed alias study](../../docs/modules/alias-evidence.md) documents
the source selection, four further additive ISTQB synonyms and known legacy
conflations. Its 33 development cases include explicit synonym definitions,
source-based distinctions, project policies and local translations separately.
Run `python src/scoring/scripts/audit_alias_evidence.py` from the repository
root to inspect alias equivalence separately from directional satisfaction.
The audit does not change mappings or invoke a model; a successful process
exit does not mean all evidence cases pass. It is not independent validation
of overall candidate scores or of the semantic threshold.

General `Software Quality Assessment` / `Đánh giá chất lượng phần mềm`
requirements accept concrete testing evidence such as System Testing through
a directional capability group. The general label alone does not establish
System Testing specifically, even when the semantic model assigns a high
similarity score. The same reverse-membership guard applies to other declared
parent/member capabilities.

If the optional `fastembed` package is absent (such as in minimal CI containers) or `SCORING_DISABLE_SEMANTIC=1` is set, the engine degrades cleanly to tiers 1 through 4. Benchmark evaluation across 80 synthetic bilingual and trap pairs can be reproduced offline via:

```powershell
.\src\anonymize\.venv\Scripts\python.exe .\src\scoring\scripts\evaluate_matching.py
```

`AI Tools` / `AI Tool Usage` accepts concrete AI assistants such as ChatGPT,
Gemini, Claude and dedicated coding assistants. `AI Coding Tools` /
`AI Programming Assistant` accepts dedicated coding assistants or explicit
`AI-assisted Coding` evidence. A bare ChatGPT entry does not prove coding usage;
ML theory or VS Code alone does not prove AI-tool usage. Specific product
requirements remain specific: Gemini does not satisfy ChatGPT. These are
directional capability groups, not aliases that equate every AI product.

## Semantic matching in the deployment image

The UI image installs the same pinned FastEmbed version as this module's
`semantic` extra (`0.7.4`) and downloads the public MiniLM ONNX model at build
time. Runtime inference is CPU-only and uses cached weights without downloading
models or sending CV/JD text to an embedding API. The default cosine threshold is
`0.70`, selected provisionally from a nine-threshold development comparison on
330 CV–JD pairs using the stricter scope guards and an automated reference
rubric. The tested thresholds span 0.50–0.90 in steps of 0.05, including 0.75, 0.80,
0.85 and 0.90 in the extension; 0.70 had
the highest overall micro-F1. The selected five-tier configuration achieved
90.77% precision, 76.22% recall and 82.86% micro-F1 over 5,880 requirement
decisions (TP 984, FP 100, FN 307, TN 4,489). See the
[330-pair experiment](../../docs/modules/scoring-evaluation.md#11-khảo-sát-mở-rộng-ngưỡng-050090)
for inputs, reference construction, formulas and limitations. This is not an
independently validated production optimum. Existing
entity/qualifier/scope guards and explicit JD policy overrides remain in force.
Restart the backend and rerun
scoring to apply it to existing candidates; saved scores are not recalculated
automatically.

The [threshold study](../../docs/modules/semantic-threshold-study.md) records a
local synthetic pilot, a development-only selector and task-disjoint holdout
diagnostics. Its selected threshold is not automatically applied to production.
Reproduce it with `python src/scoring/scripts/calibrate_semantic_threshold.py
--output data/private/results/evaluation/threshold-study-20261204/report.json`
from the root, using a locally cached real semantic backend. Add `--plot` with
optional Matplotlib for PNG/SVG figures. Runtime JSON includes full-precision
scores and model/input/code hashes. See the study for the measured environment,
which may differ from the deployment dependency pin. The older 80-pair benchmark
is exploratory and does not establish an independently validated threshold.

The [larger local corpus plan](../../docs/modules/threshold-validation-plan.md)
describes `prepare_threshold_corpus.py`: explicit authorized CV/JD directories,
document-disjoint partitions, source clauses for JD normalization and blank
independent annotation sheets. It never invents ground-truth labels or exposes
model predictions to annotators. Runtime snapshots and source paths remain
under `data/private/results/evaluation/`; preparation is not a completed
threshold evaluation. Its confirmation flags belong only to offline research
and do not gate the product scoring pipeline.

The [bounded Gemini pilot](../../docs/modules/gemini-threshold-pilot.md) uses
at most 15 redacted technical CV snapshots and a persisted 20-request ceiling.
It produces unconfirmed annotation drafts, never candidate scores for the live
product. The completed run used verbatim JD clauses after normalization attempts
failed; its threshold is therefore diagnostic, not production calibration.
`run_gemini_threshold_pilot.py --score-only --output <existing-private-run>`
replays local evaluation without credentials or further Gemini requests.

AWS sets `SCORING_REQUIRE_SEMANTIC=1`: the web process must successfully encode
a synthetic phrase before accepting requests. A missing dependency, disabled
backend, missing cache or failed inference prevents startup instead of silently
using only four tiers. Local optional mode retains its fallback behavior.

Container defaults limit ONNX to one thread, batches to 8 phrases and the vector
cache to 1,024 entries. Concurrent calls share one session and serialize model
inference within a process. A second Uvicorn worker would load a second model.

| Setting | Container value | Purpose |
| --- | --- | --- |
| `SCORING_MODEL_CACHE_DIR` | `/opt/cv-anonymizer/fastembed` | Public weights baked into the image |
| `SCORING_MODEL_LOCAL_ONLY` | `1` | Disallow runtime model downloads |
| `SCORING_SEMANTIC_THREADS` | `1` | ONNX CPU threads |
| `SCORING_SEMANTIC_BATCH_SIZE` | `8` | Maximum phrases per inference batch |
| `SCORING_VECTOR_CACHE_SIZE` | `1024` | Maximum cached phrase vectors |

Keep the model name aligned with the model baked into the image. Changing the
model requires rebuilding the image; an uncached runtime override fails the
AWS startup check. Changing embedding versions/pooling may change similarities,
so compare versions on the same evaluation set before interpreting old scores.

## Human-reviewed CV–JD evaluation

See [the evaluation protocol](../../docs/modules/scoring-evaluation.md) for the
30-pair QA/Tester pilot and manual-label table. `python -m src.scoring.evaluation`
provides `prepare` (blank labels from a reviewed JD JSON) and `summarize`
(Precision, Recall, F1, total/criterion MAE against confirmed labels). It consumes
the existing `results.json` format without calling Gemini or the matching engine.
Reference scores are independently derived from the human requirement labels
using the same 70/30 priority rubric and active weights. Real labels and reports
remain local under `data/private/results/evaluation/`.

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
Scoped work experience, including numeric alternatives, credits each calendar
month once across the selected dated records. Concurrent jobs and repeated
records cannot multiply the credited years. The existing inclusive-month date
convention and overall-profile experience policy remain unchanged.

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

Without a numeric threshold, a generic language requirement checks the named
language. Optional `language_skills` restricts it to communication, listening,
speaking, reading or writing, using explicit CV language/proficiency evidence.
Communication supplies listening and speaking; it does not supply reading or
writing. Reading-only evidence cannot satisfy communication. All stated abilities
must be evidenced for the same language. When both a numeric threshold and
functional abilities are present, both must pass. Certificates/CEFR alone do not
invent functional skills. Old CV JSON without stated abilities needs further
evidence or re-extraction for skill-specific language criteria.

## Score result contract

Each candidate result contains `overall_fit_percent` (and the legacy-compatible `score`), six `axis_scores`, and `requirement_results`. Every JD requirement is reported as `matched`, `not_matched`, or `not_evidenced`, together with field-level evidence (`path`, `evidence_ids`) or an explainable gap.

The result also includes `estimated_level`, an advisory level derived from `data/rubrics/candidate-level-framework.json`. It never changes the deterministic CV-JD score and must not be used as an automatic rejection decision. Team size is level evidence only when the project role demonstrates leadership; a missing field remains `not_evidenced`.

If a JD does not mention a criterion, that criterion is returned as `score: null` with `status: "not_specified"`; it is not treated as 100%. The final score is normalized over the active criteria only, and the report records `active_criteria`, `active_weight`, and `effective_weights`.
