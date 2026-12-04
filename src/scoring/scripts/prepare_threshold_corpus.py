"""Prepare a blind local annotation corpus; never infer labels or call an LLM."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def clean(text: str) -> str:
    text = re.sub(r"https?://\S+|\b[^\s@]+@[^\s@]+\.[^\s@]+", "[redacted]", str(text))
    return re.sub(r"(?<!\w)(?:\+?\d[ .()-]*){9,}(?!\w)", "[redacted]", text).strip()


def family(text: str) -> str:
    for name, pattern in (
        ("qa", r"\b(?:tester|qa|qc|quality assurance|quality control|test engineer)\b|kiểm thử"),
        ("fullstack", r"full[ -]?stack"),
        ("backend", r"back[ -]?end"),
        ("frontend", r"front[ -]?end|react developer|angular developer"),
        ("data", r"data scientist|data engineer|machine learning|kỹ sư dữ liệu"),
        ("devops", r"devops|site reliability|cloud engineer"),
    ):
        if re.search(pattern, text, re.I):
            return name
    return "other"


def cv_snapshot(cv: dict) -> dict:
    """Keep technical evidence paths, omitting identity, employers and schools."""
    fields = []
    blocked = [u.get("path", "") for u in cv.get("uncertain_fields", [])
               if isinstance(u, dict) and u.get("scoring_allowed") is False and u.get("path")]

    def add(path, text):
        if text and not any(path == b or path.startswith(b + ".") or path.startswith(b + "[") for b in blocked):
            fields.append({"path": path, "text": clean(text)})

    for axis in ("technical_skills", "tools"):
        for i, item in enumerate((cv.get("skills") or {}).get(axis) or []):
            if isinstance(item, dict):
                add(f"skills.{axis}[{i}]", item.get("name") or item.get("canonical_name"))
    for section in ("work_experience", "projects"):
        for i, item in enumerate(cv.get(section) or []):
            if not isinstance(item, dict):
                continue
            add(f"{section}[{i}].role", item.get("role"))
            add(f"{section}[{i}].description", item.get("description"))
            for j, responsibility in enumerate(item.get("responsibilities") or []):
                if isinstance(responsibility, dict):
                    add(f"{section}[{i}].responsibilities[{j}]", responsibility.get("text"))
    role = ((cv.get("candidate_profile") or {}).get("target_role") or {}).get("value") or ""
    return {"role_family": family(role), "evidence": fields}


def collect_cvs(directory: Path) -> tuple[list[dict], dict]:
    records, seen_ids, seen_fingerprints = [], set(), set()
    counts = Counter()
    paths = sorted(directory.rglob("*.json"), key=lambda p: (-p.stat().st_mtime_ns, str(p)))
    for path in paths:
        try:
            cv = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(cv, dict) or not isinstance(cv.get("candidate_profile"), dict):
                counts["not_cv_payload"] += 1
                continue
            snapshot = cv_snapshot(cv)
            if len(snapshot["evidence"]) < 3:
                counts["insufficient_technical_evidence"] += 1
                continue
            fingerprint = digest(snapshot)
            source_id = cv.get("document_id")
            if (source_id and source_id in seen_ids) or fingerprint in seen_fingerprints:
                counts["duplicates"] += 1
                continue
            if source_id:
                seen_ids.add(source_id)
            seen_fingerprints.add(fingerprint)
            records.append({"fingerprint": fingerprint, "source_path": str(path.resolve()),
                            "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "role_family": snapshot["role_family"], "snapshot": snapshot})
        except (OSError, ValueError, TypeError, AttributeError):
            counts["invalid_payload"] += 1
    return records, dict(counts)


def shingles(text: str) -> set[str]:
    words = re.findall(r"\w+", text.casefold())
    return {" ".join(words[i:i + 3]) for i in range(max(1, len(words) - 2))}


def collect_jds(directory: Path) -> tuple[list[dict], dict]:
    # Skip automatic .env discovery. Only local deterministic section splitting
    # is used; no Gemini parser or provider is instantiated.
    os.environ["LLM_ENV_ONLY"] = "1"
    sys.path.insert(0, str(ROOT / "src/extract/src"))
    from jd_extraction.parser import _duty_section_lines, _requirement_section_lines

    records, counts = [], Counter()
    for path in sorted(directory.rglob("*")):
        if path.suffix.lower() not in {".txt", ".md"} or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8-sig")
        qualifications = _requirement_section_lines(text)
        if not qualifications:
            counts["no_qualification_units"] += 1
            continue
        units = [{"id": f"q-{i:03}", "section": "qualification", "priority_hint": priority,
                  "source_text": clean(line)} for i, (priority, line) in enumerate(qualifications, 1)]
        units.extend({"id": f"d-{i:03}", "section": "duty", "priority_hint": None,
                      "source_text": clean(line)} for i, line in enumerate(_duty_section_lines(text), 1))
        normalized = " ".join(" ".join(u["source_text"].casefold().split()) for u in units)
        token_set = shingles(normalized)
        if any(digest(normalized) == r["fingerprint"] or (
            len(token_set & r["shingles"]) / max(1, len(token_set | r["shingles"])) >= 0.85
        ) for r in records):
            counts["exact_or_near_template_duplicate"] += 1
            continue
        records.append({"fingerprint": digest(normalized), "shingles": token_set,
                        "source_path": str(path.resolve()),
                        "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "role_family": family(path.stem + " " + text[:600]),
                        "snapshot": {"units": units}})
    return records, dict(counts)


def balanced_pick(records: list[dict], limit: int, rng: random.Random) -> list[dict]:
    buckets = defaultdict(list)
    for record in sorted(records, key=lambda r: r["fingerprint"]):
        buckets[record["role_family"]].append(record)
    for bucket in buckets.values():
        rng.shuffle(bucket)
    selected = []
    while len(selected) < limit and any(buckets.values()):
        for name in sorted(buckets):
            if buckets[name] and len(selected) < limit:
                selected.append(buckets[name].pop())
    return selected


def partition(records: list[dict], prefix: str, rng: random.Random) -> list[dict]:
    buckets = defaultdict(list)
    for record in records:
        buckets[record["role_family"]].append(record)
    output = []
    for name in sorted(buckets):
        group = sorted(buckets[name], key=lambda r: r["fingerprint"])
        rng.shuffle(group)
        n = len(group)
        dev = max(1, int(n * 0.6)) if n >= 3 else n
        calibration = max(1, int(n * 0.2)) if n >= 3 else 0
        for i, record in enumerate(group):
            split = "development" if i < dev else "calibration" if i < dev + calibration else "final_test"
            output.append({**record, "split": split, "id": f"{prefix}-{len(output)+1:03}"})
    return output


def assignments(cvs: list[dict], jds: list[dict], per_cv: int, rng: random.Random) -> list[dict]:
    pairs = []
    for cv in cvs:
        pool = [j for j in jds if j["split"] == cv["split"]]
        same = [j for j in pool if j["role_family"] == cv["role_family"]]
        rng.shuffle(same)
        selected = same[:min(2, per_cv)]
        rest = [j for j in pool if j not in selected]
        rng.shuffle(rest)
        selected.extend(rest[:max(0, per_cv - len(selected))])
        for jd in selected:
            pairs.append({"id": f"P-{len(pairs)+1:04}", "cv_id": cv["id"], "jd_id": jd["id"],
                          "split": cv["split"], "role_relation": "same_family" if cv["role_family"] == jd["role_family"] else "different_family"})
    return pairs


def prepare(cv_dir: Path, jd_dir: Path, output: Path, cv_limit=90, jd_limit=60, per_cv=3, seed=42) -> dict:
    if output.exists():
        raise FileExistsError("Use a new output directory to preserve existing research artifacts")
    cv_pool, cv_exclusions = collect_cvs(cv_dir)
    jd_pool, jd_exclusions = collect_jds(jd_dir)
    rng = random.Random(seed)
    cvs = partition(balanced_pick(cv_pool, cv_limit, rng), "CV", rng)
    jds = partition(balanced_pick(jd_pool, jd_limit, rng), "JD", rng)
    pairs = assignments(cvs, jds, per_cv, rng)
    if not cvs or not jds or {p["split"] for p in pairs} != {"development", "calibration", "final_test"}:
        raise ValueError("Not enough distinct data for all three partitions")
    output.mkdir(parents=True)

    def save(name, payload):
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for record in cvs:
        save(f"cv/{record['id']}.json", {"cv_id": record["id"], **record["snapshot"]})
    normalization = []
    for record in jds:
        normalization.append({"jd_id": record["id"], "split": record["split"], "confirmed": False,
                              "source_units": record["snapshot"]["units"], "atomic_requirements": [],
                              "excluded_units": []})
    save("jd-normalization.json", {"schema_version": 1, "jobs": normalization})
    save("assignments.json", pairs)
    summary = {"candidate_cv_count": len(cv_pool), "candidate_jd_count": len(jd_pool),
               "selected_cvs": len(cvs), "selected_jds": len(jds), "cv_jd_assignments": len(pairs),
               "cv_exclusions": cv_exclusions, "jd_exclusions": jd_exclusions,
               "cv_by_family": dict(Counter(c["role_family"] for c in cvs)),
               "jd_by_family": dict(Counter(j["role_family"] for j in jds)),
               "assignments_by_split": dict(Counter(p["split"] for p in pairs)),
               "cv_by_split": dict(Counter(c["split"] for c in cvs)),
               "jd_by_split": dict(Counter(j["split"] for j in jds)),
               "selected_source_units": sum(len(j["snapshot"]["units"]) for j in jds),
               "source_unit_comparisons_to_annotate": sum(
                   len(next(j for j in jds if j["id"] == p["jd_id"])["snapshot"]["units"]) for p in pairs),
               "role_relations": dict(Counter(p["role_relation"] for p in pairs)),
               "human_confirmed_labels": 0, "model_predictions_generated": False,
               "scope": "Blind annotation preparation only; source clauses are not yet confirmed atomic scoring criteria"}
    manifest = {"schema_version": 1, "created_at_utc": datetime.now(timezone.utc).isoformat(),
                "preparer_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "seed": seed, "selection": "role-stratified; no model score or label used",
                "split": "CV and JD both disjoint; 60/20/20 approximately within role family",
                "near_jd_duplicate_cutoff": 0.85, "summary": summary,
                "cvs": [{k: v for k, v in r.items() if k != "snapshot"} for r in cvs],
                "jds": [{k: v for k, v in r.items() if k not in {"snapshot", "shingles"}} for r in jds]}
    save("manifest.json", manifest)
    save("summary.json", summary)
    return summary


def materialize(output: Path) -> dict:
    """Export blind independent label sheets only after source normalization."""
    targets = [output / name for name in ("annotation-cases.jsonl", "reviewer-a.jsonl", "reviewer-b.jsonl")]
    if any(path.exists() for path in targets):
        raise FileExistsError("Annotation sheets already exist; keep existing labels")
    jobs = json.loads((output / "jd-normalization.json").read_text(encoding="utf-8"))["jobs"]
    pairs = json.loads((output / "assignments.json").read_text(encoding="utf-8"))
    by_id = {}
    for job in jobs:
        if job.get("confirmed") is not True:
            raise ValueError("JD normalization is unconfirmed; no annotation sheets exported")
        source_ids = {u["id"] for u in job["source_units"]}
        covered, seen_requirements = set(), set()
        requirements = job.get("atomic_requirements") or []
        if not requirements:
            raise ValueError("JD needs explicit atomic requirements")
        for req in requirements:
            if (not isinstance(req.get("id"), str) or not req["id"].strip()
                    or req["id"] in seen_requirements or not isinstance(req.get("name"), str)
                    or not req["name"].strip()):
                raise ValueError("Requirement id/name missing or duplicated")
            seen_requirements.add(req["id"])
            if req.get("criterion") not in {"skills", "tools", "education", "languages", "certifications", "experience"}:
                raise ValueError("Unknown criterion")
            if req.get("priority") not in {"required", "preferred"}:
                raise ValueError("Unknown priority")
            refs = req.get("source_unit_ids") or []
            if not refs or not set(refs) <= source_ids:
                raise ValueError("Requirement needs valid source-unit references")
            covered.update(refs)
        excluded = job.get("excluded_units") or []
        if any(not e.get("reason") or e.get("id") not in source_ids for e in excluded):
            raise ValueError("Excluded source units need an id and reason")
        if covered | {e["id"] for e in excluded} != source_ids:
            raise ValueError("Some source units have no requirement or exclusion reason")
        if job["jd_id"] in by_id:
            raise ValueError("Duplicate JD identifier")
        by_id[job["jd_id"]] = job
    cases, blanks = [], []
    for pair in pairs:
        if not (output / "cv" / f"{pair['cv_id']}.json").is_file():
            raise ValueError("Missing CV snapshot")
        job = by_id[pair["jd_id"]]
        if job["split"] != pair["split"]:
            raise ValueError("JD split differs from assignment")
        for req in job["atomic_requirements"]:
            case_id = f"{pair['id']}:{req['id']}"
            cases.append({"id": case_id, "cv_id": pair["cv_id"], "jd_id": pair["jd_id"],
                          "split": pair["split"], "cv_snapshot": f"cv/{pair['cv_id']}.json", "requirement": req})
            blanks.append({"id": case_id, "human_status": None, "human_evidence": "", "confirmed": False})
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate annotation case")
    for path, rows in zip(targets, (cases, blanks, blanks)):
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"annotation_cases": len(cases), "human_confirmed_labels": 0, "predictions_exposed": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cv-dir", type=Path)
    parser.add_argument("--jd-dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--materialize", action="store_true", help="Export blind label sheets from confirmed JD normalization")
    parser.add_argument("--cv-limit", type=int, default=90)
    parser.add_argument("--jd-limit", type=int, default=60)
    parser.add_argument("--pairs-per-cv", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if min(args.cv_limit, args.jd_limit, args.pairs_per_cv) <= 0:
        parser.error("Counts must be positive")
    if not args.output.resolve().is_relative_to((ROOT / "data/private/results/evaluation").resolve()):
        parser.error("Private corpus output must stay under data/private/results/evaluation")
    if args.materialize:
        summary = materialize(args.output)
    else:
        if not args.cv_dir or not args.jd_dir:
            parser.error("Preparation needs --cv-dir and --jd-dir")
        summary = prepare(args.cv_dir, args.jd_dir, args.output, args.cv_limit, args.jd_limit, args.pairs_per_cv, args.seed)
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
