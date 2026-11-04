"""Safe offline HTML report generation for scoring results."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def build_ranking_html(results: list[dict[str, Any]], jd: dict[str, Any]) -> str:
    rows = []
    for index, item in enumerate(results, 1):
        criteria = item.get("criteria", {})
        breakdown_parts = []
        for key, value in criteria.items():
            score = value.get("score")
            label = "N/A" if score is None else f"{float(score):.1f}"
            breakdown_parts.append(f"<span class='metric'>{html.escape(key)}: {label}</span>")
        breakdown = " ".join(breakdown_parts)
        missing = ", ".join(html.escape(str(value)) for value in item.get("missing", [])[:5]) or "None"
        total = item.get("score")
        total_label = "N/A" if total is None else f"{float(total):.2f}"
        rows.append(
            f"<tr><td>{index}</td><td><code>{html.escape(str(item.get('document_id') or 'unknown'))}</code></td>"
            f"<td><strong>{total_label}</strong></td><td>{breakdown}</td>"
            f"<td>{missing}</td></tr>"
        )
    title = html.escape(str(jd.get("title", "JD")))
    payload = html.escape(json.dumps(jd, ensure_ascii=False, indent=2))
    return f"""<!doctype html>
<html lang='en'><meta charset='utf-8'><title>Candidate ranking · {title}</title>
<style>body{{font:15px system-ui;margin:32px;background:#f4f7fb;color:#102a43}}main{{max-width:1300px;margin:auto;background:white;padding:28px;border-radius:18px;box-shadow:0 12px 35px #102a4317}}table{{width:100%;border-collapse:collapse}}th,td{{padding:12px;border-bottom:1px solid #dbe4ee;text-align:left;vertical-align:top}}th{{background:#eef6ff}}.metric{{display:inline-block;margin:2px 4px;padding:4px 7px;border-radius:8px;background:#e7f3ff;font-size:12px}}details{{margin-top:24px}}</style>
<main><h1>Candidate ranking</h1><p>JD: <strong>{title}</strong> · derived score only</p>
<table><thead><tr><th>Rank</th><th>Document</th><th>Total</th><th>Criteria</th><th>Missing evidence</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<details><summary>Normalized JD JSON</summary><pre>{payload}</pre></details></main></html>"""


def write_report(output_dir: Path, jd: dict[str, Any], results: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "normalized-jd.json").write_text(json.dumps(jd, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "ranking.html").write_text(build_ranking_html(results, jd), encoding="utf-8")
    manifest = {
        "candidate_count": len(results),
        "jd_id": jd["jd_id"],
        "weights_source": jd.get("source", {}).get("weights_source", "jd"),
        "scores": {
            "min": min((r["score"] for r in results if r["score"] is not None), default=None),
            "max": max((r["score"] for r in results if r["score"] is not None), default=None),
        },
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def write_normalized_jd(output_dir: Path, jd: dict[str, Any]) -> None:
    """Write only the validated JD artifact for parser/extraction checks."""
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "normalized-jd.json").write_text(
        json.dumps(jd, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    manifest = {
        "status": "NORMALIZED",
        "jd_id": jd["jd_id"],
        "weights_source": jd.get("source", {}).get("weights_source", "default"),
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
