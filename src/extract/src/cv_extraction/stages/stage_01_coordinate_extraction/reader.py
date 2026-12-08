"""Local, conservative extraction of CV sections from anonymized text PDFs."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from datetime import datetime
from uuid import uuid4

import pymupdf

from .ocr_fallback import get_page_words
from src.common.achievement_labels import group_for_safe_achievement_label

ALIASES = {
    "summary": (
        "summary", "professional summary", "executive summary", "career summary", "overview",
        "professional overview", "objective", "objectives", "career objective", "career objectives",
        "career goal", "career goals", "about", "about me", "gioi thieu", "gioi thieu ban than",
        "muc tieu", "muc tieu nghe nghiep", "tom tat", "tom tat ban than",
    ),
    "education": (
        "education", "academic", "academic background", "education qualifications",
        "education and qualifications", "educational background", "qualifications",
        "hoc van", "trinh do hoc van", "qua trinh hoc tap", "dao tao", "hoc van va dao tao",
    ),
    "skills": (
        "skill", "skills", "technical skill", "technical skills", "tech skills", "core skills",
        "key skills", "professional skills", "additional skills", "expertise", "expertise includes",
        "expertise include", "technical expertise", "core competencies", "competencies",
        "skills competencies", "tools technologies", "languages technologies", "languagues technologies",
        "technologies", "tools", "cac ky nang", "ky nang", "ky nang chuyen mon", "ky nang ky thuat",
        "ky nang tin hoc", "cong cu",
    ),
    "experience": (
        "experience", "work experience", "working experience", "professional experience",
        "relevant experience", "employment history", "work history", "career history",
        "kinh nghiem", "kinh nghiem lam viec", "qua trinh lam viec", "lich su lam viec",
    ),
    "projects": (
        "project", "projects", "personal project", "personal projects", "academic project",
        "academic projects", "education project", "education projects", "side projects",
        "key projects", "notable projects", "selected project", "selected projects",
        "research projects", "featured testing project", "featured projects", "project experience",
        "work experience projects", "experience projects",
        "du an", "du an ca nhan", "du an tieu bieu", "du an noi bat", "du an kiem thu tieu bieu", "do an",
    ),
    "certifications": (
        "certification", "certifications", "certificate", "certificates", "licenses",
        "licenses certifications", "courses", "training", "chung chi", "chung nhan", "khoa hoc",
    ),
    "languages": ("language", "languages", "language skills", "foreign languages", "ngoai ngu", "ngon ngu"),
    "awards": (
        "award", "awards", "achievement", "achievements", "accomplishments",
        "honors", "honours", "honors awards", "honours awards", "awards honors", "awards honours",
        "awards achievements", "honors achievements", "prizes", "scholarships", "academic scholarships",
        "research achievements", "additional research achievements", "academic achievements",
        "honors scholarships", "recognition", "recognitions", "distinctions",
        "giai thuong", "cac giai thuong", "giai thuong thanh tich", "giai thuong danh hieu",
        "giai thuong hoc bong", "hoc bong giai thuong", "hoc bong", "khen thuong",
        "thanh tich", "thanh tich noi bat", "thanh tuu", "thanh tuu noi bat", "danh hieu",
    ),
    "publications": (
        "publication", "publications", "scientific publication", "scientific publications",
        "research publication", "research publications", "academic publication", "academic publications",
        "selected publication", "selected publications", "research paper", "research papers",
        "academic papers", "published papers", "papers", "journal articles", "conference papers",
        "patents", "publications patents", "research publications patents",
        "publications awards", "publications research awards", "research awards",
        "scientific research", "research output", "research outputs", "preprints", "manuscripts",
        "cong bo", "cong bo khoa hoc", "cac cong bo khoa hoc",
        "bai bao", "bai bao khoa hoc", "cac bai bao khoa hoc",
        "nghien cuu khoa hoc", "hoat dong nghien cuu khoa hoc", "cong trinh nghien cuu",
        "cong trinh khoa hoc", "cong trinh cong bo", "an pham khoa hoc", "bang sang che",
        "cong bo bang sang che",
    ),
    "activities": (
        "activity", "activities", "extracurricular activities", "research activities",
        "volunteer", "volunteering", "hoat dong", "hoat dong ngoai khoa", "hoat dong nghien cuu",
    ),
    "other": (
        "profile", "personal details", "personal information", "contact", "contact info",
        "contact information", "lien he", "thong tin lien he", "thong tin ca nhan",
        "interests", "research interests", "hobbies", "strengths", "soft skills", "references", "reference",
        "additional information", "additonal information", "thong tin bo sung",
        "so thich", "nguoi tham chieu", "ky nang mem", "diem manh",
    ),
}
FIELDS = tuple(k for k in ALIASES if k != "other")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONTACT_IN_LINE = re.compile(r"\[(?:FULL_NAME|EMAIL|ADDRESS|DOB|GEN|PHONE|\+?\d+_PHONE|PROFILE_URL)\]", re.I)


def infer_unheaded_summary(blocks: list[dict]) -> tuple[str | None, set[int]]:
    """Keep a long page-one introduction before the first recognized section."""
    best: list[tuple[int, str]] = []
    current: list[tuple[int, str]] = []
    for index, block in enumerate(blocks):
        if (block.get("page") != 1 or
                block.get("reason") != "no_supported_heading" or
                not block.get("before_first_supported_heading")):
            continue
        value = str(block.get("text") or "").strip()
        word_count = len(re.findall(r"[^\W_]+", value, re.UNICODE))
        if word_count >= 7 and not CONTACT_IN_LINE.search(value):
            current.append((index, value))
        else:
            if sum(len(v.split()) for _, v in current) > sum(len(v.split()) for _, v in best):
                best = current
            current = []
    if sum(len(v.split()) for _, v in current) > sum(len(v.split()) for _, v in best):
        best = current
    if len(best) < 2 or sum(len(v.split()) for _, v in best) < 25:
        return None, set()
    return "\n".join(value for _, value in best), {index for index, _ in best}


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.replace("đ", "d").replace("Đ", "D"))
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", " ", value.lower()).strip()


def heading(text: str) -> str | None:
    raw_stripped = text.strip().rstrip(":：")
    # Collapse decorative single-letter-spaced headings such as "T E C H  S K I L L S" or "C AREER GOALS"
    tokens = raw_stripped.split()
    if len(tokens) >= 4 and all(len(tok) <= 2 and tok.isalpha() for tok in tokens):
        groups = re.split(r"\s{2,}", raw_stripped)
        if len(groups) >= 2:
            raw_stripped = " ".join("".join(g.split()) for g in groups if g.strip())
        else:
            raw_stripped = "".join(tokens)
    candidate = " ".join(normalize(raw_stripped).split())
    # Drop conjunctions like "and" / "&" / "va" so "Education & Certifications" normalizes cleanly
    candidate_no_conj = re.sub(r"\b(?:and|va)\b", " ", candidate)
    candidate_no_conj = " ".join(candidate_no_conj.split())
    # Some PDF encodings split the first glyph, e.g. "S KILL" or "C AREER".
    candidate = re.sub(r"^([a-z]) ([a-z]{2,})", r"\1\2", candidate)
    candidate_no_conj = re.sub(r"^([a-z]) ([a-z]{2,})", r"\1\2", candidate_no_conj)
    # Some PDF fonts replace the "fi" ligature with a missing glyph.
    if candidate.replace(" ", "") in ("certications", "certication"):
        return "certifications"
    if candidate_no_conj in ("hoc van chung chi", "education certifications", "education certificates"):
        return "education"
    for field, names in ALIASES.items():
        compact_names = {name.replace(" ", "") for name in names}
        if (
            candidate in names
            or candidate_no_conj in names
            or (candidate and candidate.replace(" ", "") in compact_names)
            or (candidate_no_conj and candidate_no_conj.replace(" ", "") in compact_names)
        ):
            return field
    return None


def is_education_certifications_heading(text: str) -> bool:
    return " ".join(normalize(text).split()) in (
        "hoc van chung chi", "education certifications", "education certificates")


def is_certification_entry(text: str) -> bool:
    return bool(re.search(r"\b(?:certified|certification|certificate|chứng chỉ|chung chi)\b", text, re.I))


def miscellaneous_inline_section(text: str) -> str | None:
    """Route an explicit label in a miscellaneous section without guessing from keywords."""
    label, separator, _ = text.partition(":")
    if not separator:
        return None
    candidate = " ".join(normalize(label).split())
    candidate = re.sub(r"^([a-z]) ([a-z]{2,})$", r"\1\2", candidate)
    if candidate in ("english", "tieng anh", "foreign language", "ngoai ngu"):
        return "languages"
    if candidate in ("toeic", "ielts", "certificate", "certification", "chung chi"):
        return "certifications"
    if candidate in ("award", "awards", "honor", "honors", "honour", "honours", "prize", "prizes", "scholarship", "scholarships", "giai thuong", "thanh tich", "danh hieu", "hoc bong", "khen thuong"):
        return "awards"
    if candidate in ("publication", "publications", "paper", "papers", "research paper", "patent", "patents", "cong bo", "cong bo khoa hoc", "bai bao", "bai bao khoa hoc", "nghien cuu khoa hoc", "bang sang che"):
        return "publications"
    return None


def read_lines(page, split_boundary=None):
    """Use true PyMuPDF PDF page coordinates (pt), returning visual lines top to bottom.

    Note: ``y`` is stored as ``page_height - y0`` so existing callers that sort
    descending by ``y`` continue to read from top of page to bottom of page, while
    ``x`` is always in true PDF points (0..page_width, typically 0..595pt) regardless
    of internal CTM scaling inside Canva/Figma PDFs.
    """
    page_height = float(page.rect.height or 842.0)
    pieces = []
    for word in get_page_words(page):
        if len(word) < 5 or not str(word[4]).strip():
            continue
        x0, y0, x1, _y1, raw_tok = float(word[0]), float(word[1]), float(word[2]), float(word[3]), str(word[4])
        tok = re.sub(r"(?i)(certi|scienti)\x00", lambda m: m.group(1) + "fi", raw_tok).strip()
        if tok:
            y_inv = page_height - y0
            pieces.append((x0, y_inv, x1, tok))

    rows = []
    for x0, y_inv, x1, tok in sorted(pieces, key=lambda item: (-item[1], item[0])):
        row = next((r for r in rows if abs(r[0] - y_inv) <= 3.5), None)
        if row is None:
            row = [y_inv, []]
            rows.append(row)
        row[1].append((x0, y_inv, x1, tok))

    result = []
    for y_inv, chunks in rows:
        chunks.sort(key=lambda item: item[0])
        group = []
        last_x1 = None
        for x0, chunk_y, x1, text in chunks:
            gap = (x0 - last_x1) if last_x1 is not None else 0.0
            split = (
                last_x1 is not None
                and group
                and (
                    (split_boundary is not None and group[0][0] < split_boundary <= x0)
                    or (
                        gap > 48.0
                        and (
                            gap > 85.0
                            or abs(chunk_y - group[-1][1]) > 1.5
                            or (heading(text) is not None and heading(" ".join(t for _, _, _, t in group)) is not None)
                        )
                    )
                )
            )
            if split:
                result.append((y_inv, group[0][0], " ".join(t for _, _, _, t in group), True))
                group = []
            group.append((x0, chunk_y, x1, text))
            last_x1 = x1
        if group:
            result.append((y_inv, group[0][0], " ".join(t for _, _, _, t in group), len(chunks) > len(group)))
    return result


def column_boundary(lines):
    """Infer two independent columns from horizontally separated headings in PDF points."""
    headings = [(y, x) for y, x, text, _ in lines if heading(text)]
    if len(headings) < 2:
        return None
    left = min(x for _, x in headings)
    right = max(x for _, x in headings)
    if right - left < 110:
        return None
    return (left + right) / 2


def column_split_threshold(lines):
    """Start the right column slightly left of its heading, preserving left-column text."""
    heading_x = [x for _, x, text, _ in lines if heading(text)]
    return max(heading_x) - 18 if heading_x else None


def contextual_heading(lines, index, boundary=None):
    """Profile may mean a summary or a contact panel; avoid assuming one meaning."""
    section = heading(lines[index][2])
    if " ".join(normalize(lines[index][2]).split()) != "profile":
        return section
    following = []
    source_column = int(lines[index][1] >= boundary) if boundary is not None else None
    for _, x, text, _ in lines[index + 1:]:
        if boundary is not None and int(x >= boundary) != source_column:
            continue
        if heading(text):
            break
        following.append(text)
        if len(following) >= 4:
            break
    contact = re.compile(r"\[(?:PHONE|EMAIL|ADDRESS|DOB|DATE_OF_BIRTH|PROFILE_URL)\]|\b(?:phone|email|address|dien thoai|dia chi)\b", re.I)
    if not following or any(contact.search(text) for text in following):
        return "other"
    return "summary"


def programming_languages_subheading(lines, index, boundary, active):
    """Treat Languages as a skills subsection only with nearby programming evidence."""
    candidate = " ".join(normalize(lines[index][2]).split())
    if active != "skills" or candidate not in ("languages", "language skills"):
        return False
    if candidate == "language skills":
        return True
    current_column = int(lines[index][1] >= boundary) if boundary is not None else None
    for _, x, text, _ in lines[index + 1:]:
        if boundary is not None and int(x >= boundary) != current_column:
            continue
        if heading(text):
            return False
        return bool(re.search(r"\b(?:python|java|javascript|typescript|scala|sql|golang|rust)\b|\bc\+\+\b|\bc#", text, re.I))
    return False


TABLE_LABELS = {
    "customer": ("customer", "client", "khach hang"),
    "description": ("description", "mo ta", "mo ta du an"),
    "team_size": ("team size", "so thanh vien", "quy mo nhom"),
    "position": ("my position", "position", "role", "vai tro", "vi tri"),
    "responsibilities": ("my responsibilities", "responsibilities", "nhiem vu", "trach nhiem"),
    "technologies": ("technologies used", "technology used", "technologies", "cong nghe su dung", "cong nghe"),
}
DATE_RANGE = re.compile(r"^\s*\(?\s*\d{1,2}/\d{4}\s*[-–]\s*(?:\d{1,2}/\d{4}|present|now|nay)\s*\)?\s*$", re.I)


def table_label(text):
    """Recognize an English/Vietnamese row label and preserve its inline value."""
    text = text.strip()
    # Accented labels are matched by normalizing words individually while
    # retaining the original text for the extracted value.
    words = list(re.finditer(r"[^\s:]+", text))
    for field, aliases in TABLE_LABELS.items():
        for alias in sorted(aliases, key=len, reverse=True):
            count = len(alias.split())
            if len(words) >= count and normalize(" ".join(w.group(0) for w in words[:count])).strip() == alias:
                return field, text[words[count - 1].end():].strip(" :\t")
    return None, None


def row_label(text):
    if DATE_RANGE.fullmatch(text):
        return None, None, None
    field, value = table_label(text)
    if field:
        return field, value, None
    # Only colon-delimited unknown labels are plausible row boundaries. Keep
    # them separately rather than guessing a standard field.
    match = re.match(r"^([^:\n]{2,55}):\s*(.*)$", text.strip())
    if match and len(match.group(1).split()) <= 5 and not match.group(1).startswith(('-', '•')):
        return "unknown", match.group(2), match.group(1)
    # Preserve unfamiliar table labels with an explicit label/value separator.
    # Bare bullets and ordinary prose must not become new rows.
    match = re.match(r"^([^\n–-]{2,55}?)\s+[-–]\s+(.+)$", text.strip())
    if match and len(match.group(1).split()) <= 5 and not text.lstrip().startswith(('-', '•')):
        return "unknown", match.group(2), match.group(1).strip()
    return None, None, None


def placeholder_value(text):
    """Only accept an explicitly anonymized token as a value before its label."""
    return bool(re.fullmatch(r"\[[A-Z0-9_+\-]+\]", text.strip()))


def structured_projects(lines):
    """Candidate label/value projects; dates mark starts, not general tables.

    Only label-based projects are emitted. All inferred values need review.
    lines contains (page, text) or positioned dicts assigned to Projects.
    """
    lines = [item if isinstance(item, dict) else {"page": item[0], "text": item[1], "x": None, "y": None}
             for item in lines]
    starts = [i - 1 for i in range(1, len(lines)) if DATE_RANGE.fullmatch(lines[i]["text"])
              and lines[i - 1]["text"].strip() and not table_label(lines[i - 1]["text"])[0]]
    projects = []
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        block = lines[start:end]
        labels = [(i, *row_label(item["text"])) for i, item in enumerate(block) if i >= 2 and row_label(item["text"])[0]]
        known_x = [block[i]["x"] for i, field, _, _ in labels if field != "unknown" and block[i]["x"] is not None]
        candidate_x = [block[i]["x"] for i, _, _, _ in labels if block[i]["x"] is not None]
        label_x = min(known_x or candidate_x) if known_x or candidate_x else None
        if label_x is not None:
            labels = [entry for entry in labels if entry[1] != "unknown"
                      or block[entry[0]]["x"] is None or abs(block[entry[0]]["x"] - label_x) <= 24]
        # Require two explicit row labels; unfamiliar but clearly delimited
        # labels are preserved instead of being dropped from the project.
        if len(labels) < 2:
            continue
        values = {field: [] for field in TABLE_LABELS}
        unknown_rows = []
        table_rows = []
        for index, (offset, field, inline, original_label) in enumerate(labels):
            prev = labels[index - 1][0] if index else 1
            following = labels[index + 1][0] if index + 1 < len(labels) else len(block)
            # PDF rows with vertically centered labels may place value lines
            # before the label; assign such gaps only to these multiline rows.
            prefix_items = block[prev + 1:offset] if field in ("description", "responsibilities") else []
            # Some table readers emit an anonymized customer value before the
            # left-column label, e.g. "[CLIENT]" then "Customer".  Restrict
            # the recovery to an explicit placeholder so a project title or a
            # previous row cannot be silently re-assigned as a customer.
            if field == "customer" and offset and placeholder_value(block[offset - 1]["text"]):
                prefix_items = [block[offset - 1]]
            next_field = labels[index + 1][1] if index + 1 < len(labels) else None
            suffix_items = [] if next_field in ("description", "responsibilities") else block[offset + 1:following]
            extracted_lines = [item["text"] for item in prefix_items] + ([inline] if inline else []) + [item["text"] for item in suffix_items]
            source_items = prefix_items + [block[offset]] + suffix_items
            label = original_label if field == "unknown" else block[offset]["text"][:len(block[offset]["text"]) - len(inline or "")].strip(" :-–")
            table_rows.append({
                "label": label, "value": "\n".join(extracted_lines).strip() or None,
                "field": field if field != "unknown" else None,
                "page": block[offset]["page"],
                "sources": [{"page": item["page"], "x": item["x"], "y": item["y"], "text": item["text"]}
                            for item in source_items],
                "status": "uncertain",
            })
            if field == "unknown":
                unknown_rows.append({"label": original_label, "value": "\n".join(extracted_lines).strip() or None, "page": block[offset]["page"]})
            else:
                values[field].extend(extracted_lines)
        projects.append({
            "name": block[0]["text"], "period": block[1]["text"],
            "fields": {key: "\n".join(v).strip() or None for key, v in values.items()},
            "rows": table_rows,
            "unrecognized_rows": unknown_rows,
            "pages": sorted({item["page"] for item in block}),
            "raw_content": "\n".join(item["text"] for item in block),
            "status": "uncertain",
        })
    return projects


def split_group_and_first_item(text):
    """Split a two-column Skill row flattened as 'Group - first item'."""
    match = re.match(r"^([^\n-]{2,80}?)\s+-\s+(.+)$", text.strip())
    if not match or match.group(1).lstrip().startswith(("-", "•")):
        return None, None
    return match.group(1).strip(), match.group(2).strip()


def structured_skill_groups(lines):
    """Conservatively recover group → bullet relations from two-column Skills.

    This only emits data when group labels occupy a stable left x-position and
    their bullets a clearly separate right x-position.  It intentionally does
    not guess for ordinary one-column Skills lists.
    """
    by_page = {}
    for item in lines:
        by_page.setdefault(item["page"], []).append(item)
    groups = []
    for page, page_lines in by_page.items():
        page_lines.sort(key=lambda item: -item["y"])
        left_x = min(item["x"] for item in page_lines)
        candidates = []
        for index, item in enumerate(page_lines):
            if item["x"] > left_x + 24:
                continue
            name, first_item = split_group_and_first_item(item["text"])
            if name:
                candidates.append((index, name, first_item, item))
        # Two or more flattened label/value rows are required before emitting
        # a relationship structure; otherwise it would be an unsupported guess.
        if len(candidates) < 2:
            continue
        for candidate_index, (start, name, first_item, source) in enumerate(candidates):
            end = candidates[candidate_index + 1][0] if candidate_index + 1 < len(candidates) else len(page_lines)
            items = [first_item]
            sources = [{"page": page, "x": round(source["x"], 2), "y": round(source["y"], 2), "text": source["text"]}]
            for item in page_lines[start + 1:end]:
                if item["x"] <= left_x + 24:
                    continue
                value = item["text"].strip()
                if not value:
                    continue
                if value.startswith(("-", "•")):
                    items.append(value)
                elif items:
                    # A wrapped bullet line has no marker; retain it with the
                    # previous item rather than inventing a new group relation.
                    items[-1] = f"{items[-1]} {value}"
                sources.append({"page": page, "x": round(item["x"], 2), "y": round(item["y"], 2), "text": value})
            if items:
                groups.append({"name": name, "items": items, "page": page,
                               "sources": sources, "status": "uncertain"})
    return groups


def extract(pdf_path: Path) -> dict:
    sections = {field: {"content": None, "status": "not_found", "pages": []} for field in FIELDS}
    result = {"cv_id": pdf_path.stem, "status": "processed", "sections": sections, "warnings": []}
    gathered = {field: [] for field in FIELDS}
    project_lines = []
    skill_layout_lines = []
    unassigned_blocks = []
    current = None
    column_current = [None, None]
    mixed_current = False
    mixed_column = [False, False]
    previous_boundary = None
    previous_split_threshold = None
    had_text = False
    ambiguous = False
    unassigned = 0
    seen_supported_heading = False
    evidence_lines: list[dict] = []
    header_contact_re = re.compile(
        r"^(?:[\W_]*\[(?:FULL_NAME|EMAIL|ADDRESS|DOB|GEN|PHONE|\+?\d+_PHONE|PROFILE_URL|ORGANIZATION|NATIONAL_ID|MARITAL_STATUS)\][\W_]*)+$"
        r"|^(?:[\W_]*(?:date\s*of\s*birth|dob|gender|phone(?:\s*number)?|email(?:\s*address)?|address|location|website|github|gitlab|linkedin|ngay\s*sinh|gioi\s*tinh|dien\s*thoai|dia\s*chi)\s*[:\-]?\s*(?:\[[A-Z0-9_+]+\]\s*)*)+$",
        re.I,
    )
    try:
        doc = pymupdf.open(pdf_path)
        try:
            for page_num, page in enumerate(doc, 1):
                lines = read_lines(page)
                if not lines:
                    result["warnings"].append(f"Trang {page_num}: không đọc được văn bản; có thể là ảnh hoặc scan.")
                    ambiguous = True
                    continue
                had_text = True
                detected_boundary = column_boundary(lines)
                # Only inherit two-column boundary on page 2+ if this page actually has text in BOTH columns
                if detected_boundary is not None:
                    boundary = detected_boundary
                    previous_boundary = detected_boundary
                    previous_split_threshold = column_split_threshold(lines)
                elif previous_boundary is not None:
                    has_left = any(x < previous_boundary - 25 for _, x, _, _ in lines)
                    has_right = any(x >= previous_boundary + 25 for _, x, _, _ in lines)
                    boundary = previous_boundary if (has_left and has_right) else None
                    if boundary is None and current is None:
                        # Page transitioned from 2-column to 1-column continuation: carry over active main section
                        current = column_current[1] or column_current[0]
                else:
                    boundary = None

                if boundary is not None:
                    split_at = previous_split_threshold if previous_split_threshold is not None else boundary
                    lines = read_lines(page, split_boundary=split_at)
                    ambiguous = True
                    result["warnings"].append(
                        f"Trang {page_num}: " +
                        ("phân chia theo hai cột ước lượng" if detected_boundary is not None
                         else "tiếp tục ranh giới hai cột từ trang trước") +
                        "; cần đối chiếu ranh giới mục.")
                page_height = float(page.rect.height or 842.0)
                for line_index, (y, x, text, _) in enumerate(lines):
                    if ((text.lstrip().startswith("©") and len(text.split()) <= 8) or
                            re.fullmatch(r"\s*Page\s+\d+\s+of\s+\d+\s*", text, re.I)):
                        continue
                    y_top = round(max(0.0, page_height - y), 2)
                    column = int(x >= boundary) if boundary is not None else None
                    section = contextual_heading(lines, line_index, boundary)
                    target = current if column is None else column_current[column]
                    if section == "languages" and programming_languages_subheading(lines, line_index, boundary, target):
                        section = None
                        ambiguous = True
                        result["warnings"].append(f"Trang {page_num}: Languages được suy đoán là mục con kỹ năng lập trình; cần đối chiếu.")
                    if section == "summary" and heading(text) == "other":
                        ambiguous = True
                        result["warnings"].append(f"Trang {page_num}: mục Profile được suy đoán là giới thiệu; cần đối chiếu.")
                    if section is not None:
                        if section in gathered:
                            seen_supported_heading = True
                        if column is None:
                            current = section
                            mixed_current = is_education_certifications_heading(text)
                        else:
                            column_current[column] = section
                            mixed_column[column] = is_education_certifications_heading(text)
                    else:
                        target = current if column is None else column_current[column]
                        # If one column on page 2+ had no heading on page 2, fall back to active main section if available
                        if target is None and page_num > 1 and (current or column_current[1] or column_current[0]):
                            target = current or column_current[1] or column_current[0]
                        if target == "other":
                            target = miscellaneous_inline_section(text) or target
                        safe_match = group_for_safe_achievement_label(text)
                        if safe_match is not None:
                            target = safe_match[0]
                        if target == "education" and (mixed_current if column is None else mixed_column[column]):
                            if is_certification_entry(text):
                                target = "certifications"
                        if target in gathered:
                            gathered[target].append(text)
                            ev_id = f"ev-{len(evidence_lines) + 1}"
                            evidence_lines.append({
                                "id": ev_id,
                                "section": target,
                                "page": page_num,
                                "bbox": [round(x, 2), y_top, round(min(595.0, x + max(40.0, len(text) * 4.5)), 2), round(y_top + 12.0, 2)],
                                "text": text,
                            })
                            if target == "projects":
                                project_lines.append({"page": page_num, "x": round(x, 2), "y": round(y, 2), "text": text})
                            if target == "skills":
                                skill_layout_lines.append({"page": page_num, "x": x, "y": y, "text": text})
                            if page_num not in sections[target]["pages"]:
                                sections[target]["pages"].append(page_num)
                        elif page_num == 1 and not seen_supported_heading and header_contact_re.match(text.strip()):
                            # Anonymized header/contact lines are intentionally excluded (not unassigned content leaks)
                            continue
                        else:
                            unassigned += len(text.strip())
                            unassigned_blocks.append({"page": page_num, "x": round(x, 2), "y": round(y, 2),
                                                      "text": text,
                                                      "before_first_supported_heading": not seen_supported_heading,
                                                      "reason": "excluded_section" if target == "other" else "no_supported_heading"})
        finally:
            doc.close()
        if not had_text:
            result["status"] = "unreadable"
            result["warnings"].append("Không đọc được văn bản; không thể trích xuất các mục.")
        else:
            if not gathered["summary"]:
                summary_text, summary_indexes = infer_unheaded_summary(unassigned_blocks)
                if summary_text:
                    gathered["summary"].append(summary_text)
                    sections["summary"]["pages"] = [1]
                    sections["summary"]["inferred_without_heading"] = True
                    unassigned_blocks = [block for index, block in enumerate(unassigned_blocks)
                                         if index not in summary_indexes]
                    ambiguous = True
                    result["warnings"].append(
                        "Đoạn giới thiệu trước mục đầu tiên không có tiêu đề; giữ ở Summary với trạng thái cần kiểm tra.")
            for field, lines in gathered.items():
                if lines:
                    sections[field]["content"] = "\n".join(lines)
                    sections[field]["status"] = "uncertain" if ambiguous else "extracted"
            candidates = structured_projects(project_lines)
            sections["projects"]["structured_projects"] = candidates
            skill_groups = structured_skill_groups(skill_layout_lines)
            if skill_groups:
                sections["skills"]["structured_groups"] = skill_groups
            result["unassigned_blocks"] = unassigned_blocks
            result["evidence_lines"] = evidence_lines
            if unassigned >= 200:
                result["status"] = "needs_review"
                result["warnings"].append("Có nội dung đáng kể nằm ngoài các mục nhận diện được; có thể đã bỏ sót nội dung không có tiêu đề.")
            if candidates:
                sections["projects"]["status"] = "uncertain"
                result["status"] = "needs_review"
                result["warnings"].append("Dự án dạng nhãn/giá trị được tách theo quy tắc thử nghiệm; cần đối chiếu từng dự án với PDF.")
            if not any(gathered.values()):
                result["status"] = "needs_review"
                result["warnings"].append("Không nhận diện được nội dung trong các mục hỗ trợ.")
            elif ambiguous:
                result["status"] = "needs_review"
            result["warnings"].append("Kết quả thử nghiệm: cần đối chiếu PDF; không đảm bảo phát hiện mọi lỗi bố cục hoặc ranh giới mục.")
    except Exception as exc:
        result["status"] = "error"
        result["warnings"].append(f"Không xử lý được PDF: {type(exc).__name__}: {exc}")
    return result


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Trích xuất mục từ PDF CV đã ẩn danh, xử lý nội bộ.")
    parser.add_argument("input_dir", nargs="?", type=Path, help="Thư mục chứa PDF đã ẩn danh")
    parser.add_argument("output_dir", nargs="?", type=Path, help="Thư mục lưu JSON (phải khác thư mục đầu vào)")
    args = parser.parse_args()
    if (args.input_dir is None) != (args.output_dir is None):
        parser.error("Cung cấp cả hai thư mục, hoặc không cung cấp đối số để dùng mặc định.")
    if args.input_dir is None:
        args.input_dir = PROJECT_ROOT / "private_inputs_outputs" / "private_outputs"
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid4().hex[:8]
        args.output_dir = PROJECT_ROOT / "private_inputs_outputs" / "extracted_json" / run_id
    print(f"Đầu vào: {args.input_dir}")
    print(f"Đầu ra: {args.output_dir}")
    if not args.input_dir.is_dir():
        parser.error("Thư mục đầu vào không tồn tại.")
    if args.input_dir.resolve() == args.output_dir.resolve():
        parser.error("Thư mục đầu vào và đầu ra phải khác nhau.")
    files = sorted(p for p in args.input_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
    if not files:
        print("Không tìm thấy file PDF trong thư mục đầu vào.")
        return 1
    existing = [args.output_dir / (p.stem + ".json") for p in files if (args.output_dir / (p.stem + ".json")).exists()]
    if existing:
        print("Đã có JSON cùng tên; chọn thư mục đầu ra mới để tránh ghi đè.", file=sys.stderr)
        return 1
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for pdf in files:
        result = extract(pdf)
        (args.output_dir / (pdf.stem + ".json")).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{pdf.name}: {result['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
