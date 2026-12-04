"""Exploratory synthetic benchmark for the CV-JD matching engine.

Compares three deterministic configurations on synthetic bilingual & trap pairs:
1. Legacy 4-tier substring/symmetric-group matcher (pre-upgrade baseline).
2. Upgraded 4-tier rule matcher (word boundaries + one-way groups + entity guard, no Bi-Encoder).
3. Upgraded 5-tier Hybrid matcher (4-tier rules + guarded local multilingual Bi-Encoder).

The reused 80-pair fixture is not an independent threshold validation set.
Use calibrate_semantic_threshold.py for task-group-disjoint development and holdout diagnostics.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.scoring.rubric import match_detail  # noqa: E402
from src.scoring.semantic import NullSemanticMatcher, get_default_semantic_matcher  # noqa: E402

FIXTURE_PATH = REPO_ROOT / "src" / "scoring" / "tests" / "fixtures" / "semantic_benchmark_pairs.json"


def _legacy_matcher_factory():
    """Reconstruct the exact pre-upgrade 4-tier matcher behavior for fair baseline comparison."""
    legacy_aliases = {
        "sql server": "sql", "mssql": "sql", "mysql": "sql", "postgresql": "sql",
        "postgres": "sql", "ms sql": "sql", "oracle db": "sql", "ts": "typescript",
        "es6": "javascript", "nodejs": "node.js", "reactjs": "react", "react.js": "react",
        "vuejs": "vue", "vue.js": "vue", "golang": "go", "python3": "python", "py": "python",
        "csharp": "c#", ".net": "dotnet", "spring boot": "spring", "regression": "regression testing",
        "performance test": "performance testing", "load testing": "performance testing",
        "automated testing": "test automation", "automation testing": "test automation",
        "restful": "rest api", "rest": "rest api", "restful api": "rest api", "rest apis": "rest api",
        "api": "rest api", "apis": "rest api", "k8s": "kubernetes", "ci/cd": "cicd",
        "elasticsearch": "elk", "kibana": "elk", "logstash": "elk", "cobol": "legacy",
        "salesforce": "crm", "defect tracking": "issue tracking", "bug tracking": "issue tracking",
    }
    data = json.loads((REPO_ROOT / "data" / "rubrics" / "matching-aliases.json").read_text(encoding="utf-8"))
    groups = data.get("capability_groups", {})
    member_group: dict[str, set[str]] = {}
    for g_name, members in groups.items():
        if g_name in {"sql", "information technology", "version control", "authentication and authorization"}:
            continue
        for member in set(members) | {g_name}:
            member_group.setdefault(member.casefold(), set()).add(g_name.casefold())

    alias_re = re.compile(
        "|".join(
            rf"(?<![a-z0-9+#.]){re.escape(k)}(?![a-z0-9+#.])"
            for k in sorted(legacy_aliases, key=len, reverse=True)
        )
    )
    tok_aliases = {"testing": "test", "tested": "test", "tests": "test", "apis": "api", "restful": "rest"}

    def norm(v: str) -> str:
        return " ".join(v.casefold().strip().split())

    def canon(v: str) -> str:
        t = norm(v)
        return norm(alias_re.sub(lambda m: legacy_aliases[m.group(0)], t))

    def toks(v: str) -> set[str]:
        return {tok_aliases.get(t, t) for t in re.findall(r"[a-z0-9+#.]+", norm(v))}

    def legacy_match(req: str, cand: str) -> bool:
        expected, observed = norm(req), norm(cand)
        eg = member_group.get(expected)
        if eg:
            og = member_group.get(observed) or member_group.get(canon(observed))
            if og and eg.intersection(og):
                return True
        ce, co = canon(expected), canon(observed)
        if ce == co or ce in co or co in ce:
            return True
        if expected == observed or expected in observed or observed in expected:
            return True
        wanted, found = toks(expected), toks(observed)
        return len(wanted) >= 2 and wanted.issubset(found)

    return legacy_match


def _metrics(pairs: list[dict], predict_fn) -> dict:
    tp = fp = fn = tn = 0
    errors = []
    for item in pairs:
        pred = bool(predict_fn(item["jd"], item["cv"]))
        truth = bool(item["expected"])
        if pred and truth:
            tp += 1
        elif pred and not truth:
            fp += 1
            errors.append(("FP", item["id"], item["category"], item["jd"], item["cv"]))
        elif not pred and truth:
            fn += 1
            errors.append(("FN", item["id"], item["category"], item["jd"], item["cv"]))
        else:
            tn += 1
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "errors": errors,
    }


def main() -> int:
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    pairs = payload["pairs"]
    legacy_fn = _legacy_matcher_factory()
    null_matcher = NullSemanticMatcher()
    sem_matcher = get_default_semantic_matcher()

    all_phrases = [p["jd"] for p in pairs]
    from src.scoring.semantic import candidate_spans
    for p in pairs:
        all_phrases.extend(candidate_spans(p["cv"]))
    sem_matcher.warm(all_phrases)
    print(f"Semantic backend: {sem_matcher.backend_name} (available={sem_matcher.available})")
    print(f"Benchmark size: {len(pairs)} pairs\n")

    legacy_res = _metrics(pairs, legacy_fn)
    rule_only_res = _metrics(
        pairs,
        lambda jd_txt, cv_txt: match_detail(jd_txt, cv_txt, semantic_matcher=null_matcher)[0],
    )

    print("=== OVERALL COMPARISON ===")
    print(f"1. Legacy 4-tier baseline : P={legacy_res['precision']:.4f}  R={legacy_res['recall']:.4f}  F1={legacy_res['f1']:.4f}  (TP={legacy_res['tp']}, FP={legacy_res['fp']}, FN={legacy_res['fn']}, TN={legacy_res['tn']})")
    print(f"2. Upgraded Rules (no emb): P={rule_only_res['precision']:.4f}  R={rule_only_res['recall']:.4f}  F1={rule_only_res['f1']:.4f}  (TP={rule_only_res['tp']}, FP={rule_only_res['fp']}, FN={rule_only_res['fn']}, TN={rule_only_res['tn']})")

    if sem_matcher.available:
        print("\n=== THRESHOLD SWEEP (HYBRID 5-TIER) ===")
        best_theta = None
        best_res = None
        for theta in (0.45, 0.48, 0.50, 0.52, 0.55, 0.58, 0.60, 0.65, 0.70, 0.72, 0.75, 0.80, 0.85, 0.90):
            res = _metrics(
                pairs,
                lambda jd_txt, cv_txt, t=theta: match_detail(
                    jd_txt, cv_txt, semantic_matcher=sem_matcher, semantic_threshold=t
                )[0],
            )
            print(f"  theta={theta:.2f} -> P={res['precision']:.4f}  R={res['recall']:.4f}  F1={res['f1']:.4f}  (TP={res['tp']}, FP={res['fp']}, FN={res['fn']}, TN={res['tn']})")
            if best_res is None or (res["f1"], res["precision"]) > (best_res["f1"], best_res["precision"]):
                best_theta = theta
                best_res = res

        print(f"\nExploratory best on this reused fixture (not validation): theta={best_theta:.2f} (P={best_res['precision']:.4f}, R={best_res['recall']:.4f}, F1={best_res['f1']:.4f})")
        if best_res["errors"]:
            print("Remaining errors at best threshold:")
            for kind, pid, cat, j_txt, c_txt in best_res["errors"]:
                sim = sem_matcher.similarity(j_txt, c_txt)
                print(f"  [{kind}] {pid} ({cat}) sim={sim:.4f}: JD='{j_txt}' | CV='{c_txt}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
