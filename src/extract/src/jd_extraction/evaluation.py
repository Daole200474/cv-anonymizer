"""Source-reference JD evaluation, independent of the generation model.

References and review overrides are local-only. Matching is deliberately
transparent: bounded aliases, exact thresholds, priority and scoreability.
One output row can satisfy at most one reference unit in strict F1, so
bundling or duplicating skills cannot artificially inflate strict recall.
"""

from __future__ import annotations

from collections import Counter
import re
import unicodedata
from typing import Any


def fold(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").casefold().replace("đ", "d"))
    text = "".join(character for character in text if not unicodedata.combining(character))
    return " ".join(re.sub(r"[^\w.+#/]+", " ", text).split())


def contains(text: str, alias: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(fold(alias)) + r"(?!\w)", text))


def rows_from_jd(jd: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for bucket in ("requirements", "review_requirements"):
        for item in jd.get(bucket, []):
            criterion = item.get("criterion")
            kind = "review" if bucket == "review_requirements" else (
                "technical" if criterion in {"skills", "tools"} else criterion)
            text = " ".join(str(item.get(field) or "") for field in (
                "name", "canonical_name", "domain", "language", "degree", "major", "text"))
            text += " " + " ".join(item.get("alternatives") or [])
            rows.append({**item, "bucket": bucket, "kind": kind, "text_for_matching": fold(text)})
    return rows


def content_matches(atom: dict, row: dict) -> bool:
    return all(any(contains(row["text_for_matching"], alias) for alias in group)
               for group in atom["groups"])


def structure_matches(atom: dict, row: dict) -> bool:
    if atom["kind"] != row["kind"] or atom["priority"] != row.get("priority"):
        return False
    for field, expected in atom.get("attributes", {}).items():
        actual = row.get(field)
        if field == "alternative_groups":
            options = row.get("alternatives") or []
            edges = [[index for index, option in enumerate(options)
                      if fold(option) in {fold(alias) for alias in aliases}]
                     for aliases in expected]
            if len(options) != len(expected) or len(maximum_matching(edges)) != len(expected):
                return False
        elif field == "alternatives":
            if {fold(value).replace("golang", "go") for value in actual or []} != {
                fold(value).replace("golang", "go") for value in expected
            }:
                return False
        elif isinstance(expected, str):
            if fold(actual) != fold(expected):
                return False
        elif actual != expected:
            return False
    return True


def maximum_matching(edges: list[list[int]]) -> dict[int, int]:
    assigned: dict[int, int] = {}

    def visit(atom_index: int, seen: set[int]) -> bool:
        for row_index in edges[atom_index]:
            if row_index in seen:
                continue
            seen.add(row_index)
            if row_index not in assigned or visit(assigned[row_index], seen):
                assigned[row_index] = atom_index
                return True
        return False

    for atom_index in range(len(edges)):
        visit(atom_index, set())
    return assigned


def evaluate_case(reference: dict, jd: dict, overrides: dict | None = None) -> dict:
    atoms = reference["atoms"]
    rows = rows_from_jd(jd)
    overrides = overrides or {}
    content = []
    strict = []
    for atom in atoms:
        matches = []
        for index, row in enumerate(rows):
            review = overrides.get(row["id"])
            supported = (atom["id"] in review["gold_ids"]) if review is not None else content_matches(atom, row)
            if supported:
                matches.append(index)
        content.append(matches)
        strict.append([index for index in matches if structure_matches(atom, rows[index])])
    assigned = maximum_matching(strict)
    true_positive = len(assigned)
    precision = true_positive / len(rows) if rows else 0.0
    recall = true_positive / len(atoms) if atoms else 0.0
    coverage = sum(bool(matches) for matches in content) / len(atoms) if atoms else 0.0
    used_atoms = set(assigned.values())
    return {
        "gold_count": len(atoms), "output_count": len(rows), "true_positive": true_positive,
        "strict_precision": precision, "strict_recall": recall,
        "strict_f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "content_coverage": coverage,
        "missing_or_wrong": [atom["id"] for index, atom in enumerate(atoms) if index not in used_atoms],
        "unmatched_outputs": [row["id"] for index, row in enumerate(rows) if index not in assigned],
        "matched_pairs": [{"output_id": rows[index]["id"], "gold_id": atoms[atom_index]["id"]}
                          for index, atom_index in sorted(assigned.items())],
        "by_kind": dict(Counter(atoms[index]["kind"] for index in used_atoms)),
        "scoring_risks_to_review": reference.get("scoring_risks", []),
    }


def summarize(results: list[dict]) -> dict:
    fields = ("strict_precision", "strict_recall", "strict_f1", "content_coverage")
    count = len(results)
    return {"documents": count,
            "macro": {field: sum(row[field] for row in results) / count if count else 0.0 for field in fields},
            "documents_at_f1_80": sum(row["strict_f1"] >= 0.8 for row in results),
            "documents_at_f1_90": sum(row["strict_f1"] >= 0.9 for row in results),
            "gold_units": sum(row["gold_count"] for row in results),
            "output_units": sum(row["output_count"] for row in results),
            "matched_units": sum(row["true_positive"] for row in results)}
