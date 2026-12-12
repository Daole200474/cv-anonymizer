"""Optional Gemini enrichment for the deterministic extraction result."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from cv_extraction.contract.schema import TOP_LEVEL, normalize_payload, preserve_placeholders, validate_payload
from src.common.achievement_labels import (
    group_for_safe_achievement_label,
    normalize_safe_achievement_label,
)
from src.common.key_rotator import get_global_rotator
from .ai_tools import recover_ai_tools


SCHEMA_RULES = """
Return exactly these top-level keys and no others:
document_id, extraction_metadata, candidate_profile, education, work_experience,
projects, skills, certifications, awards, publications, evidence, uncertain_fields.

Required JSON shape:
{
  "document_id": "string",
  "candidate_profile": {"target_role": {"value": null, "confidence": 0.0, "inferred": false, "evidence_ids": []}, "total_years_experience": {"value": null, "derived": false, "basis": null, "evidence_ids": []}},
  "education": [{"id": "", "degree": null, "major": null, "start_year": null, "end_year": null, "gpa": null, "evidence_ids": []}],
  "work_experience": [{"id": "", "role": null, "start_date": null, "end_date": null, "is_current": false, "date_precision": "unknown", "employment_type": null, "responsibilities": [], "evidence_ids": []}],
  "projects": [{"id": "", "source_type": "work", "work_experience_id": "", "label": null, "role": null, "overview": null, "domains": [], "start_date": null, "end_date": null, "is_current": false, "date_precision": "unknown", "team_size": null, "technologies": [], "responsibilities": [], "evidence_ids": []}],
  "skills": {"technical_skills": [], "tools": [], "languages": [{"language": "", "proficiency": null, "cefr": null, "score": null, "evidence_ids": []}]},
  "certifications": [], "awards": [], "publications": [], "evidence": [],
  "extraction_metadata": {"anonymized_input": true, "extracted_at": "", "reader": "", "llm_enriched": true},
  "uncertain_fields": [{"path": "", "confidence": 0.0, "reason_code": "", "note": "", "scoring_allowed": false, "evidence_ids": []}]
}

Extraction rules:
- The input is already anonymized. Never recover, guess, copy, or replace PII or
  anonymization tags. Do not return contact, company, institution, client, profile
  link, or a placeholder such as [SCHOOL] or [ORGANIZATION] in any field.
- Extract only evidence present in the CV text. Missing values are null, [] or
  "Not specified"; never invent a company, school, date, language, score, project,
  GPA, certification, or job title.
- Keep every distinct supported item. Put every project in root projects[]. Use
  source_type=work and a valid work_experience_id for company-work projects; use
  source_type=personal and work_experience_id=null for capstones and personal work.
- candidate_profile.target_role is an object. Set inferred=true and add an uncertain
  field when the role is inferred from skills or responsibilities rather than stated.
  total_years_experience must be calculated only from dated work entries; set derived=true.
- technical_skills are capabilities and methods; tools are named software, frameworks,
  databases, platforms, or standards. Each item must use name, canonical_name and
  evidence_ids. Never put equipment, salary, location, benefits, personality, or
  generic duties in tools.
- Each languages item must use language, proficiency, cefr, score and evidence_ids.
  Preserve an explicitly stated proficiency such as "Intermediate" or "Advanced"
  in proficiency. Set cefr only when the source explicitly gives a CEFR level; do
  not invent a CEFR conversion or a test score.
  Also preserve explicitly stated functional abilities (communication/conversational,
  listening, speaking, reading technical documentation, writing) in proficiency.
  Reading-only English must not be rewritten as conversational English or vice versa.
- Preserve explicit AI tool usage across skills, work experience, projects and training.
  Put named products such as ChatGPT, Gemini, Claude, GitHub Copilot, Cursor,
  Windsurf or other explicitly stated AI products in skills.tools with their actual
  product names and source evidence, even if they occur only inside responsibilities.
  For explicit generic AI-tool usage with no product name, retain AI Tools. For
  explicit AI-assisted programming/code generation/debugging, also retain the
  technical skill AI-assisted Coding and preserve the actual task in responsibilities.
  Do not infer proficiency, model training, ML engineering or coding assistance
  merely from theoretical AI/ML knowledge, an AI project title, VS Code, an API
  integration or a general chatbot name. Negated use and future learning goals
  are not demonstrated skills. Keep the original context and evidence IDs.
- awards and publications are already de-identified before reaching you. Extract ONLY
  exact safe labels explicitly present in the anonymized CV text. Awards may say
  "Có giải thưởng", "Có giải thưởng học thuật", "Có giải thưởng chuyên môn",
  "Có giải thưởng trong cuộc thi lập trình", "Có giải thưởng nghiên cứu khoa học",
  or "Có học bổng". Publications may say "Có công bố khoa học",
  "Có bản thảo đang xét duyệt", or "Có nghiên cứu khoa học", optionally followed
  by a fixed professional description already present in the source, such as
  "về xử lý CV và tuyển dụng", "về xử lý tài liệu và OCR", "về mô hình học máy",
  or "về kiểm thử phần mềm". Copy an exact allowed label only; never invent one.
  Keep each distinct label at most once; set year=null and score=null. Never copy counts,
  years, scores, exact titles, authors, venues, DOIs, URLs, or infer a narrower topic.
  If a heading is empty
  or absent, return []. Never treat software/app/website/package publishing or work duties
  as scientific publications. Do not return summary, domain_knowledge, soft_skills,
  activities, contact or links.
- Each work experience and project must preserve dates as YYYY or YYYY-MM. For
  Present/current/ongoing set is_current=true and end_date=null. Never use a year as GPA.
- Education has degree, major, start_year, end_year, GPA and evidence_ids; never
  institution. GPA values must come from an explicit GPA/score statement.
- uncertain_fields is required for inferred role, estimated experience, ambiguous dates,
  low-confidence OCR, or any value that cannot be directly supported. Use path,
  confidence, reason_code, note, scoring_allowed and evidence_ids.
- Before returning JSON, check every non-empty value against the source text or an exact
  deterministic derivation from it. Return JSON only, with no Markdown fences or commentary.
""".strip()


def _repair_json_string(raw: str) -> str:
    """Repair common minor LLM JSON syntax slips (trailing commas, smart quotes, raw control newlines inside strings)."""
    cleaned = raw.strip()
    # Remove trailing commas before closing } or ]
    import re
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    # Escape unescaped literal newlines/tabs inside JSON strings
    out: list[str] = []
    in_str = False
    esc = False
    for ch in cleaned:
        if esc:
            out.append(ch)
            esc = False
            continue
        if ch == "\\":
            out.append(ch)
            esc = True
            continue
        if ch == '"':
            in_str = not in_str
            out.append(ch)
            continue
        if in_str and ch == "\n":
            out.append("\\n")
        elif in_str and ch == "\r":
            continue
        elif in_str and ch == "\t":
            out.append("\\t")
        else:
            out.append(ch)
    return "".join(out)


def _json_from_text(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    for candidate in (text, _repair_json_string(text)):
        try:
            value = json.loads(candidate)
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            start, end = candidate.find("{"), candidate.rfind("}")
            if start >= 0 and end > start:
                try:
                    value = json.loads(_repair_json_string(candidate[start : end + 1]))
                    if isinstance(value, dict):
                        return value
                except json.JSONDecodeError:
                    pass
    # Raise original error for clear diagnostics
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("LLM response must be a JSON object")
    return value


def _attach_coordinate_evidence(normalized: dict[str, Any], deterministic_evidence: dict[str, Any] | None) -> dict[str, Any]:
    """Populate coordinate-backed ``evidence[]`` and ``evidence_ids`` from Stage 01 lines when omitted by the LLM."""
    import re
    if not deterministic_evidence:
        return normalized
    ev_lines = deterministic_evidence.get("evidence_lines") or []
    if not ev_lines:
        return normalized

    existing_ev = normalized.get("evidence") or []
    ev_by_id: dict[str, dict[str, Any]] = {str(e["id"]): e for e in existing_ev if isinstance(e, dict) and e.get("id")}
    for ev in ev_lines:
        eid = str(ev.get("id") or "")
        txt = str(ev.get("text") or "").strip()
        # Strip placeholders from stored evidence text to satisfy zero-placeholder contract
        txt_clean = re.sub(r"\[[A-Z0-9_+ -]+\]", "", txt).strip()
        sec = str(ev.get("section") or "")
        if sec in {"awards", "publications"} and normalize_safe_achievement_label(sec, txt_clean) is None:
            continue
        if eid and txt_clean and eid not in ev_by_id:
            ev_by_id[eid] = {
                "id": eid,
                "page": ev.get("page") if isinstance(ev.get("page"), int) else 1,
                "text": txt_clean,
                "bbox": ev.get("bbox") if isinstance(ev.get("bbox"), list) and len(ev["bbox"]) == 4 else None,
            }

    used_ids: set[str] = set()

    def match_ids(query_terms: list[str], preferred_section: str | None = None, limit: int = 3) -> list[str]:
        terms = [t.casefold().strip() for t in query_terms if t and len(str(t).strip()) >= 2]
        if not terms:
            return []
        hits: list[str] = []
        for ev in ev_lines:
            if preferred_section and ev.get("section") != preferred_section:
                continue
            eid = str(ev.get("id") or "")
            if eid not in ev_by_id:
                continue
            hay = ev_by_id[eid]["text"].casefold()
            if any(t in hay for t in terms):
                hits.append(eid)
                if len(hits) >= limit:
                    break
        if not hits and preferred_section:
            return match_ids(query_terms, preferred_section=None, limit=limit)
        return hits

    # Link skills & tools
    skills = normalized.get("skills") or {}
    for group_key in ("technical_skills", "tools"):
        for item in skills.get(group_key) or []:
            if not item.get("evidence_ids"):
                m_ids = match_ids([item.get("name") or "", item.get("canonical_name") or ""], "skills", 2)
                if m_ids:
                    item["evidence_ids"] = m_ids
            used_ids.update(item.get("evidence_ids") or [])
    for item in skills.get("languages") or []:
        if not item.get("evidence_ids"):
            m_ids = match_ids([item.get("language") or ""], "languages", 2)
            if m_ids:
                item["evidence_ids"] = m_ids
        used_ids.update(item.get("evidence_ids") or [])

    # Link education
    for item in normalized.get("education") or []:
        if not item.get("evidence_ids"):
            q = [str(item.get("degree") or ""), str(item.get("major") or ""), str(item.get("start_year") or ""), str(item.get("end_year") or "")]
            m_ids = match_ids(q, "education", 3)
            if m_ids:
                item["evidence_ids"] = m_ids
        used_ids.update(item.get("evidence_ids") or [])

    # Link work_experience
    for item in normalized.get("work_experience") or []:
        for resp in item.get("responsibilities") or []:
            if not resp.get("evidence_ids"):
                snippet = str(resp.get("text") or "")[:36]
                m_ids = match_ids([snippet], "experience", 1)
                if m_ids:
                    resp["evidence_ids"] = m_ids
            used_ids.update(resp.get("evidence_ids") or [])
        if not item.get("evidence_ids"):
            q = [str(item.get("role") or ""), str(item.get("start_date") or "")[:4]]
            r_ev = [eid for resp in (item.get("responsibilities") or []) for eid in (resp.get("evidence_ids") or [])]
            m_ids = match_ids(q, "experience", 2) + r_ev[:2]
            if m_ids:
                item["evidence_ids"] = list(dict.fromkeys(m_ids))
        used_ids.update(item.get("evidence_ids") or [])

    # Link projects (also repair invalid work_experience_id references deterministically)
    ordered_work_ids = [
        str(w["id"])
        for w in (normalized.get("work_experience") or [])
        if isinstance(w, dict) and w.get("id")
    ]
    valid_work_ids = set(ordered_work_ids)
    first_work_id = ordered_work_ids[0] if ordered_work_ids else None
    for item in normalized.get("projects") or []:
        if item.get("source_type") == "work" and item.get("work_experience_id") not in valid_work_ids:
            if first_work_id:
                item["work_experience_id"] = first_work_id
            else:
                item["source_type"] = "personal"
                item["work_experience_id"] = None
        for tech in item.get("technologies") or []:
            if not tech.get("evidence_ids"):
                m_ids = match_ids([tech.get("name") or ""], "projects", 1)
                if m_ids:
                    tech["evidence_ids"] = m_ids
            used_ids.update(tech.get("evidence_ids") or [])
        if not item.get("evidence_ids"):
            q = [str(item.get("label") or ""), str(item.get("role") or ""), str(item.get("overview") or "")[:36]]
            m_ids = match_ids(q, "projects", 3)
            if m_ids:
                item["evidence_ids"] = m_ids
        used_ids.update(item.get("evidence_ids") or [])

    # Link certifications, awards, publications
    for col_key, sec_key in (("certifications", "certifications"), ("awards", "awards"), ("publications", "publications")):
        for item in normalized.get(col_key) or []:
            if not item.get("evidence_ids"):
                if col_key in {"awards", "publications"}:
                    target_label = normalize_safe_achievement_label(col_key, item.get("name"))
                    m_ids = []
                    if target_label:
                        for ev in ev_lines:
                            eid = str(ev.get("id") or "")
                            if eid in ev_by_id and normalize_safe_achievement_label(col_key, ev_by_id[eid]["text"]) == target_label:
                                m_ids.append(eid)
                                if len(m_ids) >= 2:
                                    break
                else:
                    m_ids = match_ids([str(item.get("name") or "")[:36]], sec_key, 2)
                if m_ids:
                    item["evidence_ids"] = m_ids
            used_ids.update(item.get("evidence_ids") or [])

    # Link target_role & total_years_experience
    prof = normalized.get("candidate_profile") or {}
    tr = prof.get("target_role") or {}
    if tr.get("value") and not tr.get("evidence_ids"):
        m_ids = match_ids([str(tr["value"])], None, 1)
        if m_ids:
            tr["evidence_ids"] = m_ids
            used_ids.update(m_ids)
    ty = prof.get("total_years_experience") or {}
    if ty.get("value") is not None and not ty.get("evidence_ids"):
        w_evs = [eid for w in (normalized.get("work_experience") or []) for eid in (w.get("evidence_ids") or [])][:4]
        if w_evs:
            ty["evidence_ids"] = list(dict.fromkeys(w_evs))
            used_ids.update(w_evs)

    # Keep all referenced evidence items (or top 25 evidence lines if none matched directly)
    kept_evidence = [ev_by_id[eid] for eid in ev_by_id if eid in used_ids or eid in {str(e.get("id")) for e in existing_ev if isinstance(e, dict)}]
    if not kept_evidence:
        kept_evidence = list(ev_by_id.values())[:25]
    normalized["evidence"] = kept_evidence
    return normalized


def _recover_safe_achievements(
    normalized: dict[str, Any],
    source_text: str,
    deterministic_evidence: dict[str, Any] | None,
) -> dict[str, Any]:
    """Deterministically preserve exact safe award/publication labels present in anonymized text."""
    discovered: dict[str, list[str]] = {"awards": [], "publications": []}
    for raw_line in (source_text or "").splitlines():
        matched = group_for_safe_achievement_label(raw_line)
        if matched is not None:
            grp, lbl = matched
            if lbl not in discovered[grp]:
                discovered[grp].append(lbl)
    if deterministic_evidence:
        for ev in deterministic_evidence.get("evidence_lines") or []:
            matched = group_for_safe_achievement_label(ev.get("text"))
            if matched is not None:
                grp, lbl = matched
                if lbl not in discovered[grp]:
                    discovered[grp].append(lbl)
    for group in ("awards", "publications"):
        existing = normalized.get(group) or []
        present = {str(item.get("name") or "") for item in existing if isinstance(item, dict)}
        for lbl in discovered[group]:
            if lbl not in present:
                existing.append({
                    "id": f"{group}-{len(existing) + 1}",
                    "name": lbl,
                    "year": None,
                    "score": None,
                    "evidence_ids": [],
                })
                present.add(lbl)
        normalized[group] = existing
    return normalized


def _merge_evidence(baseline: dict[str, Any], model: dict[str, Any]) -> dict[str, Any]:
    """Merge model output without allowing an empty/partial response to erase evidence."""
    merged = dict(baseline)
    for key, value in model.items():
        previous = baseline.get(key)
        if isinstance(previous, dict) and isinstance(value, dict):
            nested = dict(previous)
            for child, child_value in value.items():
                if child_value not in (None, "", [], {}):
                    nested[child] = child_value
            merged[key] = nested
        elif value not in (None, "", [], {}):
            merged[key] = value
    return merged


def enrich_payload(payload: dict[str, Any], source_text: str, *, deterministic_evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ask Gemini to improve fields while preserving the existing JSON contract."""
    rotator = get_global_rotator()
    if not rotator.has_keys():
        raise RuntimeError("No LLM API keys set; configure LLM_API_KEYS in .env")
    model = os.getenv("LLM_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    fallback_models = [
        item.strip()
        for item in (
            os.getenv("LLM_FALLBACK_MODELS") or "gemini-3.1-flash-lite"
        ).split(",")
        if item.strip() and item.strip() != model
    ]
    # Send compact deterministic section summary to Gemini (exclude bulky internal arrays to keep prompt focused)
    compact_ev = None
    if deterministic_evidence:
        compact_ev = {
            k: v for k, v in deterministic_evidence.items()
            if k in {"cv_id", "status", "sections", "unassigned_blocks", "warnings"}
        }
    prompt = (
        "You are a deterministic CV extraction engine. Return ONLY one valid JSON object.\n\n"
        f"{SCHEMA_RULES}\n\n"
        "Use the deterministic coordinate evidence as the primary section assignment. The baseline"
        " JSON is only a schema draft. Correct it from the CV text, extract ALL distinct work_experience,"
        " education, projects, technical_skills, tools, languages, and certifications entries, and do not"
        " delete supported evidence just because a section is difficult to read.\n\n"
        f"BASELINE JSON:\n{json.dumps(payload, ensure_ascii=False)}\n\n"
        f"DETERMINISTIC COORDINATE EVIDENCE:\n{json.dumps(compact_ev or {}, ensure_ascii=False)}\n\n"
        f"CV TEXT:\n{source_text}"
    )
    body = json.dumps({
        "systemInstruction": {
            "parts": [{"text": "You are a careful CV information extraction engine."}]
        },
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
        },
    }).encode("utf-8")
    base_url = os.getenv(
        "LLM_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
    ).rstrip("/")
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "300"))
    last_error: Exception | None = None
    response_data: dict[str, Any] | None = None
    selected_model = model
    retry_attempts = max(int(os.getenv("LLM_RETRY_ATTEMPTS", "6")), rotator.total_keys + 2)
    for candidate_model in [model, *fallback_models]:
        candidate_model_name = candidate_model.strip().lower()
        quota_hits_in_row = 0
        for attempt in range(retry_attempts):
            active_key = rotator.get_current_key()
            request = urllib.request.Request(
                f"{base_url}/models/{candidate_model_name}:generateContent?key={active_key}",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw_resp = json.loads(response.read().decode("utf-8"))
                parts = raw_resp["candidates"][0]["content"]["parts"]
                content = "\n".join(str(part.get("text", "")) for part in parts)
                enriched = _json_from_text(content)
                response_data = raw_resp
                break
            except urllib.error.HTTPError as exc:
                details = exc.read().decode("utf-8", errors="replace")[:1000]
                last_error = RuntimeError(f"Gemini HTTP {exc.code}: {details}")
                if exc.code == 429 or (exc.code == 403 and "quota" in details.lower()):
                    rotator.rotate_on_quota_exceeded(active_key)
                    quota_hits_in_row += 1
                    if attempt < retry_attempts - 1:
                        wait_s = 15.0 if quota_hits_in_row >= max(1, rotator.total_keys) else 1.5
                        time.sleep(wait_s)
                    continue
                if exc.code == 404:
                    # Deprecated/unavailable model name: skip immediately to next fallback model
                    break
                if exc.code not in {500, 503}:
                    raise last_error from exc
                if attempt < retry_attempts - 1:
                    time.sleep(min(8, 2 ** attempt))
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = RuntimeError(
                    f"Gemini request timed out/failed after {timeout:g}s: {exc}"
                )
                if attempt < retry_attempts - 1:
                    time.sleep(min(6, 2 ** attempt))
            except (KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
                # Transient malformed/truncated JSON from model: retry once before failing
                last_error = RuntimeError(f"Gemini invalid JSON response: {exc}")
                if attempt < min(retry_attempts - 1, 2):
                    time.sleep(1.0)
                    continue
                break
        if response_data is not None:
            selected_model = candidate_model
            break
    if response_data is None:
        raise last_error or RuntimeError("Gemini request failed")
    enriched = {key: value for key, value in enriched.items() if key in TOP_LEVEL or key == "extracted_at"}
    # Fill omitted keys from the deterministic baseline, while allowing an explicit
    # empty list/null from the model to mean that the source has no such evidence.
    merged = _merge_evidence(payload, enriched)
    merged["document_id"] = payload.get("document_id")
    merged["extracted_at"] = payload.get("extracted_at")
    normalized = normalize_payload(merged, document_id=str(payload.get("document_id")), anonymized_input=True)
    normalized = recover_ai_tools(normalized, source_text, deterministic_evidence)
    normalized = _recover_safe_achievements(normalized, source_text, deterministic_evidence)
    normalized = _attach_coordinate_evidence(normalized, deterministic_evidence)
    normalized = preserve_placeholders(normalized, source_text)
    errors = validate_payload(normalized, source_text)
    if errors:
        raise RuntimeError(f"LLM extraction validation failed: {'; '.join(errors)}")
    normalized["extraction_metadata"]["llm_enriched"] = True
    normalized["extraction_metadata"]["llm_model"] = selected_model
    return normalized
