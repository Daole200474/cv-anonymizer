"""Layout-aware CV extraction for anonymized PDFs.

The extractor is deliberately fail-closed about identity: it only reads files
from the anonymized input directory and writes UUID-named JSON contracts. A
small multilingual embedding model can classify section headings when present;
the deterministic parser remains the fallback so local extraction still works
offline after the model has been downloaded once.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pymupdf

from ..stages.stage_01_coordinate_extraction.ocr_fallback import (
    get_page_words,
    has_meaningful_cv_text,
)

SECTION_LABELS = {
    "summary": [
        "summary", "profile", "objective", "career objective", "career objectives",
        "professional summary", "professional overview", "about", "about me", "aims", "goals", "short-term goals", "long-term goals",
        "tóm tắt", "mục tiêu nghề nghiệp", "mục tiêu ngắn hạn", "mục tiêu dài hạn",
    ],
    "education": ["education", "academic", "học vấn", "trình độ học vấn"],
    "skills": [
        "skills", "technical skills", "skill", "expertise", "expertise includes", "expertise include",
        "technical expertise", "core expertise", "competencies", "kỹ năng", "kỹ năng chuyên môn", "computer skills",
    ],
    "experience": ["experience", "work experience", "professional experience", "kinh nghiệm làm việc", "kinh nghiệm"],
    "projects": [
        "projects", "selected projects", "featured testing project", "featured project",
        "personal projects", "dự án", "dự án nổi bật",
    ],
    "experience_projects": [
        "work experience & projects", "experience and projects", "experience & projects",
        "kinh nghiệm & dự án", "kinh nghiệm và dự án", "kinh nghiệm làm việc & dự án",
    ],
    "certifications": ["certifications", "certificates", "certificate", "chứng chỉ"],
    "awards": ["awards", "honors", "honors & awards", "giải thưởng"],
    "activities": ["activities", "volunteer", "extracurricular activities", "hoạt động", "hoạt động ngoại khóa"],
    "interests": [
        "interests", "interest", "personal interests", "hobbies", "hobby",
        "sở thích", "sở thích cá nhân",
    ],
    "languages": ["languages", "language", "foreign languages", "ngoại ngữ", "trình độ ngoại ngữ"],
    "courses": ["courses", "course", "training", "professional training", "khóa học", "đào tạo"],
    "portfolio": ["portfolio", "personal portfolio"],
    "publications": ["publications", "publication", "research publications", "công bố", "công bố khoa học"],
    "references": ["references", "reference", "referees", "người tham chiếu"],
    "licenses": ["licenses", "license", "professional licenses", "giấy phép hành nghề"],
    "achievements": ["achievements", "achievement", "accomplishments", "thành tựu"],
}

TECHNICAL_TERMS = {
    "python", "java", "javascript", "typescript", "sql", "c", "c++", "c#", "html", "html5", "css", "css3",
    "react", "react.js", "node.js", "express", "spring boot", "fastapi", "django", "flask", "vue", "angular",
    "docker", "docker compose", "git", "github", "gitlab", "mongodb", "mysql", "postgresql", "sql server",
    "redis", "postman", "swagger", "jira", "trello", "selenium", "figma", "pytorch", "tensorflow", "kubernetes",
    "manual testing", "api testing", "ui/ux testing", "black-box testing", "white-box testing", "regression testing",
    "functional testing", "integration testing", "system testing", "uat", "restful api", "graphql", "aws", "azure",
    "test case design", "test cases", "test scenario", "test scenarios",
}
LANGUAGE_NAMES = {"english", "vietnamese", "tiếng anh", "tiếng việt", "japanese", "korean", "chinese", "ielts", "toeic"}
ROLE_WORDS = re.compile(r"\b(developer|engineer|tester|testing|qa|qc|analyst|intern|manager|designer|architect|devops|manual|software|full[- ]?stack|backend|frontend|lập trình|kiểm thử|thực tập|quản lý)\b", re.IGNORECASE)
EMPLOYMENT_EVIDENCE_RE = re.compile(
    r"\[(?:ORGANIZATION|CLIENT)\]|\b(?:company|client|customer|employer|contract|contractor|"
    r"freelance|intern|fresher|full[ -]?time|part[ -]?time|worked?\s+at)\b|"
    r"(?:công ty|khách hàng|hợp đồng|làm việc tại|thực tập)",
    re.IGNORECASE,
)
STRONG_EMPLOYMENT_EVIDENCE_RE = re.compile(
    r"\[CLIENT\]|\b(?:company|customer|employer|freelance|intern|fresher|"
    r"full[ -]?time|part[ -]?time|worked?\s+at|client\s*:)\b|"
    r"(?:công ty|khách hàng|làm việc tại|thực tập)",
    re.IGNORECASE,
)
PERSONAL_PROJECT_EVIDENCE_RE = re.compile(
    r"\b(?:personal projects?|pet projects?|side projects?|capstone|course projects?|self[- ]?built)\b|"
    r"(?:dự án cá nhân|đồ án|tự thực hiện|tự xây dựng)",
    re.IGNORECASE,
)
PROJECT_LINK_EVIDENCE_RE = re.compile(r"\b(?:github\.com|gitlab\.com|bitbucket\.org|demo\s*(?:link|url)?|portfolio)\b", re.IGNORECASE)
NON_SECTION_LABELS = {
    "dob", "gen", "gender", "dateofbirth", "ngaysinh", "gioitinh", "email", "phone",
    "telephone", "address", "diachi", "website", "profile", "fullname", "name",
}
DATE_RANGE = re.compile(r"(?:19|20)\d{2}\s*[-–—]\s*(?:(?:19|20)\d{2}|present|now|hiện nay|nay)", re.IGNORECASE)
YEAR_RANGE = re.compile(r"\b((?:19|20)\d{2})\s*[-–—]\s*((?:19|20)\d{2}|present|now|hiện nay|nay)\b", re.IGNORECASE)
MONTH_RANGE = re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}\s*[-–—]\s*(?:present|now|[a-z]+\.?\s+\d{4})\b", re.IGNORECASE)
NUMERIC_MONTH_RANGE = re.compile(
    r"\b((?:19|20)\d{2})[-/](0?[1-9]|1[0-2])\s*[-–—]\s*"
    r"((?:19|20)\d{2})[-/](0?[1-9]|1[0-2])\b|"
    r"\b((?:19|20)\d{2})[-/](0?[1-9]|1[0-2])\s*[-–—]\s*"
    r"(present|now|hiện nay|nay)\b",
    re.IGNORECASE,
)
GPA_RE = re.compile(
    r"(?:gpa|grade point average)\s*[:：]?\s*"
    r"([0-9]+(?:[.,][0-9]+)?)\s*(?:/\s*([0-9]+(?:[.,][0-9]+)?))?",
    re.IGNORECASE,
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
EDUCATION_EVIDENCE_RE = re.compile(
    r"\[SCHOOL\]|\b(?:university|college|bachelor|master|\bđại học\b|"
    r"cao đẳng|education|học vấn|computer science|công nghệ\s*thông tin|"
    r"gpa|grade point average)\b",
    re.IGNORECASE,
)


def _clean(value: str) -> str:
    value = value.replace("\u00a0", " ").replace("\u200b", "")
    value = re.sub(r"[ \t]+", " ", value)
    return value.strip(" \t|·•-–—")


def _heading_norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", _clean(value).casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", value)


def _dedupe(items: Iterable[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        item = _clean(item)
        key = item.casefold()
        if item and key not in seen:
            seen.add(key)
            result.append(item)
    return result


def _markdown_to_lines(markdown: str) -> list[str]:
    """Turn layout-reader Markdown into parser-friendly logical lines."""
    lines: list[str] = []
    for raw in markdown.splitlines():
        line = raw.strip()
        if not line or line.startswith("```") or line.startswith("<!--"):
            continue
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = re.sub(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)", "", line)
        line = re.sub(r"!\[[^]]*\]\([^)]*\)", "", line)
        line = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", line)
        if line.startswith("|") and line.endswith("|"):
            line = line.strip("|")
            if re.fullmatch(r"[\s|:-]+", line):
                continue
            line = " ".join(part.strip() for part in line.split("|") if part.strip())
        line = _clean(re.sub(r"[*_`]+", "", line))
        if line:
            lines.append(line)
    return lines


def _extract_blocks_pymupdf(path: Path) -> list[str]:
    document = pymupdf.open(path)
    pages: list[tuple[int, list[tuple[float, float, str]]]] = []
    try:
        for page_number, page in enumerate(document, start=1):
            # ``blocks`` is convenient for ordinary one-column PDFs, but it
            # merges two-column headings into one block (for example
            # ``CAREER OBJECTIVE EDUCATION``). Rebuild logical lines from
            # words, retaining x-position so each column can be read top to
            # bottom without interleaving unrelated sections.
            line_map: dict[tuple[int, int], list[tuple[float, float, str]]] = defaultdict(list)
            for word in get_page_words(page):
                if len(word) < 8 or not word[4].strip():
                    continue
                x0, y0, _x1, _y1, token, block_no, line_no, _word_no = word
                line_map[(block_no, line_no)].append((x0, y0, _clean(token)))
            lines = []
            for words in line_map.values():
                words.sort(key=lambda item: item[0])
                text = _clean(" ".join(item[2] for item in words if item[2]))
                if text:
                    lines.append((min(item[0] for item in words), min(item[1] for item in words), text))
            pages.append((page_number, lines))
    finally:
        document.close()
    lines: list[str] = []
    for _page, page_lines in pages:
        if not page_lines:
            continue
        # Start a new column when the left edge jumps substantially. Small
        # indentation differences within one column stay together.
        starts = sorted({round(item[0], 1) for item in page_lines})
        column_starts: list[float] = []
        for start in starts:
            if not column_starts or start - column_starts[-1] > 120:
                column_starts.append(start)
        columns: dict[float, list[tuple[float, float, str]]] = defaultdict(list)
        for item in page_lines:
            column = min(column_starts, key=lambda start: abs(item[0] - start))
            columns[column].append(item)
        for column in column_starts:
            for _x, _y, text in sorted(columns[column], key=lambda item: (item[1], item[0])):
                lines.append(text)
    return lines


def _extract_blocks_baseline(path: Path) -> list[str]:
    """Raw PyMuPDF block order used as the benchmark baseline."""
    document = pymupdf.open(path)
    lines: list[str] = []
    try:
        for page in document:
            for block in page.get_text("blocks"):
                if len(block) < 5:
                    continue
                lines.extend(_clean(line) for line in block[4].splitlines() if _clean(line))
    finally:
        document.close()
    return lines

def _extract_blocks_docling(path: Path) -> list[str]:
    from docling.document_converter import DocumentConverter

    try:
        document = DocumentConverter().convert(str(path)).document
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            raise RuntimeError(
                "Docling model download needs Windows symlink permission. "
                "Enable Windows Developer Mode or run the terminal as Administrator, "
                "then retry."
            ) from exc
        raise
    return _markdown_to_lines(document.export_to_markdown())


def _extract_blocks_mineru(path: Path) -> list[str]:
    executable = shutil.which("mineru")
    if not executable:
        raise RuntimeError("MinerU CLI was not found; install mineru and add it to PATH")
    with tempfile.TemporaryDirectory(prefix="cv-extract-mineru-") as directory:
        output = Path(directory) / "document.md"
        completed = subprocess.run(
            [executable, "parse", str(path), "-o", str(output)],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        markdown_files = [output, *Path(directory).rglob("*.md")]
        for markdown_file in markdown_files:
            if markdown_file.is_file():
                return _markdown_to_lines(markdown_file.read_text(encoding="utf-8"))
        if completed.stdout.strip():
            return _markdown_to_lines(completed.stdout)
    raise RuntimeError("MinerU did not produce Markdown output")


def extract_blocks(path: Path, reader: str = "pymupdf") -> list[str]:
    """Read a PDF using a layout backend, falling back safely when unavailable."""
    readers = {
        "baseline": _extract_blocks_baseline,
        "docling": _extract_blocks_docling,
        "mineru": _extract_blocks_mineru,
        "pymupdf": _extract_blocks_pymupdf,
    }
    if reader not in {"auto", *readers}:
        raise ValueError(f"Unsupported reader: {reader}")
    if reader == "auto":
        for candidate in ("docling", "mineru"):
            try:
                lines = readers[candidate](path)
                if lines:
                    return lines
            except Exception:  # noqa: BLE001 - optional readers must not break offline runs
                continue
        return _extract_blocks_pymupdf(path)
    lines = readers[reader](path)
    return lines


class SectionClassifier:
    """Use a downloaded multilingual encoder for heading classification."""

    def __init__(self, model_dir: Path | None):
        self.model_dir = model_dir
        self._tokenizer = None
        self._model = None
        self._candidate_embeddings = None
        self._flat_candidates: list[tuple[str, str]] = [
            (section, label) for section, labels in SECTION_LABELS.items() for label in labels
        ]
        self.available = False
        if model_dir and (model_dir / "config.json").is_file():
            try:
                import torch
                from transformers import AutoModel, AutoTokenizer

                self._tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
                self._model = AutoModel.from_pretrained(model_dir, local_files_only=True)
                self._model.eval()
                cand_texts = [label for _, label in self._flat_candidates]
                tokens = self._tokenizer(cand_texts, padding=True, truncation=True, return_tensors="pt")
                with torch.no_grad():
                    self._candidate_embeddings = self._model(**tokens).last_hidden_state[:, 0]
                self.available = True
            except Exception:  # noqa: BLE001 - model failure must use deterministic fallback
                self.available = False

    def classify(self, line: str) -> str | None:
        normalized = _heading_norm(line.rstrip(":"))
        for section, labels in SECTION_LABELS.items():
            if normalized in {_heading_norm(label) for label in labels}:
                return section
        heading_like = line.strip().isupper()
        if (
            normalized in NON_SECTION_LABELS
            or ROLE_WORDS.search(line)
            or ":" in line
            or not self.available
            or self._candidate_embeddings is None
            or not heading_like
            or len(normalized.split()) > 8
        ):
            return None
        try:
            import torch

            q_tokens = self._tokenizer([line], padding=True, truncation=True, return_tensors="pt")
            with torch.no_grad():
                query = self._model(**q_tokens).last_hidden_state[0, 0]
            scores = torch.nn.functional.cosine_similarity(query.unsqueeze(0), self._candidate_embeddings)
            best = int(torch.argmax(scores))
            if float(scores[best]) < 0.93:
                return None
            return self._flat_candidates[best][0]
        except Exception:  # noqa: BLE001 - model failure must use deterministic fallback
            return None


def classify_mixed_experience_project_entry(text: str) -> tuple[str, str]:
    """Classify evidence without treating the word ``project`` as decisive.

    Employment evidence always wins. This prevents a project delivered for an
    employer from being duplicated as a personal project. A weak signal such as
    a technology list or a short duration is intentionally not sufficient.
    """
    clean = _clean(text)
    if STRONG_EMPLOYMENT_EVIDENCE_RE.search(clean):
        return "experience", "employment evidence"
    if PERSONAL_PROJECT_EVIDENCE_RE.search(clean):
        return "projects", "personal or academic project evidence"
    if PROJECT_LINK_EVIDENCE_RE.search(clean):
        return "projects", "project link evidence"
    if EMPLOYMENT_EVIDENCE_RE.search(clean):
        return "experience", "employment evidence"
    return "other", "insufficient evidence"


def route_experience_project_section(lines: list[str], default: str) -> tuple[str, str]:
    """Route a clearly bounded section after checking its strongest evidence.

    A CV template can call a client contract a ``PROJECT``. In that case client
    or employer evidence takes precedence over the visual heading. Only when
    the section has no strong evidence does its heading provide the fallback.
    """
    field, reason = classify_mixed_experience_project_entry("\n".join(lines))
    if field == "other":
        return default, "explicit section heading"
    return field, reason


def partition_mixed_experience_project_lines(lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Keep a combined section's descriptions with the last evidenced entry."""
    experience: list[str] = []
    projects: list[str] = []
    other: list[str] = []
    current = "other"
    for line in lines:
        field, _reason = classify_mixed_experience_project_entry(line)
        if field != "other":
            current = field
        if current == "experience":
            experience.append(line)
        elif current == "projects":
            projects.append(line)
        else:
            other.append(line)
    return experience, projects, other


def split_sections(lines: list[str], classifier: SectionClassifier) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = defaultdict(list)
    current = "header"
    for line in lines:
        detected = classifier.classify(line)
        if detected:
            current = detected
            continue
        sections[current].append(line)
    return dict(sections)


def _items_from_lines(lines: Iterable[str]) -> list[str]:
    items: list[str] = []
    for line in lines:
        line = re.sub(r"^[•●▪▸➢→\-–—]+\s*", "", _clean(line))
        if not line:
            continue
        if ":" in line and len(line.split(":", 1)[0]) < 45:
            _prefix, rest = line.split(":", 1)
            if rest.strip():
                items.extend(part.strip() for part in re.split(r",|;|\s+\|\s+", rest) if part.strip())
                continue
        items.extend(part.strip() for part in re.split(r",|;|\s+·\s+|\s+\|\s+", line) if part.strip())
    return _dedupe(items)


def _technical_skills(lines: list[str]) -> tuple[list[str], list[str], list[str], list[str], list[dict[str, str]]]:
    raw = _items_from_lines(lines)
    technical: list[str] = []
    tools: list[str] = []
    domain: list[str] = []
    soft: list[str] = []
    languages: list[dict[str, str]] = []
    for item in raw:
        low = item.casefold()
        matched_terms = [term for term in TECHNICAL_TERMS if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", low)]
        if matched_terms:
            if any(term in low for term in ("testing", "api", "programming", "sql", "react", "node", "python", "java", "html", "css", "backend", "frontend")):
                technical.append(item)
            else:
                tools.append(item)
        elif any(term in low for term in LANGUAGE_NAMES):
            languages.append({"language": item, "proficiency": "Not specified"})
        elif any(term in low for term in ("team", "communication", "problem", "leadership", "analytical", "adapt")):
            soft.append(item)
        elif any(term in low for term in ("crm", "e-commerce", "erp", "healthcare", "telecommunication", "finance", "education")):
            domain.append(item)
        elif len(item.split()) <= 5:
            tools.append(item)
    return _dedupe(technical), _dedupe(tools), _dedupe(domain), _dedupe(soft), languages


def _fallback_skills(lines: list[str]) -> tuple[list[str], list[str]]:
    text = " ".join(lines).casefold()
    display = {term: term.title() for term in TECHNICAL_TERMS}
    found = [display[term] for term in TECHNICAL_TERMS if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text)]
    technical = [item for item in found if any(token in item.casefold() for token in ("testing", "api", "sql", "react", "node", "python", "java", "html", "css", "backend", "frontend"))]
    tools = [item for item in found if item not in technical]
    return _dedupe(technical), _dedupe(tools)


def _skills_from_evidence(sections: dict[str, list[str]]) -> list[str]:
    """Promote explicit testing actions in responsibilities/projects to skills."""
    text = " ".join(line for values in sections.values() for line in values).casefold()
    promoted: list[str] = []
    if re.search(r"regression testing|regression test|test hồi quy|kiểm thử hồi quy", text):
        promoted.append("Regression Testing")
    if re.search(r"test case design|design(?:ed|ing)?\s+\d*\s*test cases|thiết kế\s+\d*\s*test cases|viết\s+(?:test case|test cases)", text):
        promoted.append("Test case design")
    if re.search(r"test scenario|test scenarios|kịch bản kiểm thử", text):
        promoted.append("Test scenario design")
    return _dedupe(promoted)


def _target_role(header: list[str], sections: dict[str, list[str]]) -> str:
    candidates = header[:20] + sections.get("summary", [])[:8]
    all_text = " ".join(line for values in sections.values() for line in values[:80])
    known_roles = [
        (r"manual\s+tester", "Manual Tester"),
        (r"software\s+(?:qa|qc|tester)", "Software QC Tester"),
        (r"full[- ]stack\s+developer", "Full-Stack Developer"),
        (r"backend\s+(?:developer|node\.js)", "Backend Developer"),
        (r"ai\s+engineer", "AI Engineer"),
        (r"iot\s+developer\s*&\s*qa\s+engineer", "IoT Developer & QA Engineer"),
        (r"iot\s+(?:developer|engineer)", "IoT Developer"),
        (r"data\s+analyst", "Data Analyst"),
        (r"(?:frontend|front[- ]end)\s+developer", "Frontend Developer"),
    ]
    for pattern, label in known_roles:
        if re.search(pattern, all_text, re.IGNORECASE):
            return label
    uppercase_roles = [
        _clean(line) for line in candidates
        if line.strip().isupper() and ROLE_WORDS.search(line) and 4 < len(line) < 75
    ]
    if uppercase_roles:
        return uppercase_roles[0]
    role_tokens = [line for line in candidates if _heading_norm(line) in {"manual", "tester", "developer", "engineer", "intern", "qc", "qa"}]
    if len(role_tokens) >= 2:
        return _clean(" ".join(role_tokens[:3]))
    for line in candidates:
        if ROLE_WORDS.search(line) and 4 < len(line) < 75 and not line.startswith("[") and not re.search(r"[,.;:]", line):
            return _clean(line)
    return "Not specified"


def _summary(sections: dict[str, list[str]]) -> str:
    lines = sections.get("summary", [])
    if not lines:
        return ""
    return " ".join(_clean(line) for line in lines if len(line) > 20 and not line.startswith("[") and not YEAR_RE.fullmatch(line))[:1600]


def _header_summary(header: list[str]) -> str:
    lines = [
        _clean(line) for line in header
        if len(_clean(line)) > 30 and not line.startswith("[") and not re.fullmatch(r"[\W_]+", line)
    ]
    return " ".join(lines)[:1600]


def _fallback_summary(lines: list[str], classifier: SectionClassifier) -> str:
    collected: list[str] = []
    for line in lines:
        if classifier.classify(line) in {"education", "skills", "experience", "projects", "experience_projects", "certifications", "awards", "activities"}:
            if collected:
                break
            continue
        clean = _clean(line)
        if len(clean) > 30 and not clean.startswith("[") and not re.fullmatch(r"[\W_]+", clean):
            collected.append(clean)
    return " ".join(collected)[:1600]


def _years_experience(lines: list[str]) -> float:
    months = 0
    for line in lines:
        numeric_month = NUMERIC_MONTH_RANGE.search(line)
        if numeric_month:
            start_year = int(numeric_month.group(1) or numeric_month.group(5))
            start_month = int(numeric_month.group(2) or numeric_month.group(6))
            if numeric_month.group(3):
                end_year = int(numeric_month.group(3))
                end_month = int(numeric_month.group(4))
            else:
                now = datetime.now(UTC)
                end_year, end_month = now.year, now.month
            months += max(0, (end_year - start_year) * 12 + end_month - start_month)
            continue
        match = YEAR_RANGE.search(line)
        if not match:
            continue
        start = int(match.group(1))
        end = datetime.now().year if match.group(2).casefold() in {"present", "now", "hiện nay", "nay"} else int(match.group(2))
        months += max(0, end - start) * 12
    return round(months / 12, 2)


def _education(lines: list[str], all_lines: list[str] | None = None) -> list[dict[str, object]]:
    """Extract education even when a PDF's column order loses the heading.

    Anonymized CVs commonly retain ``[SCHOOL]`` while the surrounding heading
    is reconstructed in a different block. The section lines are preferred;
    evidence-based fallback lines are used only when they contain education
    markers, GPA, a degree, or a school placeholder.
    """
    source = list(lines)
    if all_lines:
        fallback = [line for line in all_lines if EDUCATION_EVIDENCE_RE.search(line)]
        if len(source) < 2 or not any(GPA_RE.search(line) for line in source):
            source.extend(fallback)
    source = _dedupe(source)
    text = " ".join(source)
    gpa = GPA_RE.search(text)
    gpa_value = float(gpa.group(1).replace(",", ".")) if gpa else None
    gpa_scale = float(gpa.group(2).replace(",", ".")) if gpa and gpa.group(2) else None
    gpa_payload: object = {"value": gpa_value, "scale": gpa_scale} if gpa_value is not None else None
    years = YEAR_RE.findall(text)
    if not years and all_lines:
        # Date ranges are often placed in a right-hand column or at the end
        # of the page, outside the logical education text block.
        ranges = [match for line in all_lines if (match := YEAR_RANGE.search(line))]
        if ranges:
            years = [ranges[0].group(1), ranges[0].group(2)]
        else:
            years = [year for line in all_lines for year in YEAR_RE.findall(line)]
    degree_line = next(
        (line for line in source if re.search(r"bachelor|master|đại học|cao đẳng", line, re.IGNORECASE)),
        "Not specified",
    )
    major_match = next(
        (line for line in source if re.search(r"computer\s*science|công nghệ\s*thông tin|software|engineering", line, re.IGNORECASE)),
        None,
    )
    institution = next(
        ("[SCHOOL]" if "[SCHOOL]" in line else _clean(line) for line in source
         if "[SCHOOL]" in line or "university" in line.casefold() or "đại học" in line.casefold()),
        "[SCHOOL]",
    )
    degree = "Bachelor" if re.search(r"bachelor|đại học", degree_line, re.IGNORECASE) else degree_line
    major = _clean(major_match) if major_match else "Not specified"
    if degree == "Not specified" and institution == "[SCHOOL]" and (gpa_value is not None or years):
        # The anonymizer removes the institution name, but a CV stating a
        # major plus study years/GPA is conventionally a bachelor's entry.
        degree = "Bachelor"
    return [{
        "institution": institution,
        "degree": degree,
        "major": major,
        "gpa": gpa_payload,
        "start_year": int(years[0]) if years else None,
        "end_year": int(years[-1]) if len(years) > 1 else None,
    }]


def _projects(lines: list[str]) -> list[dict[str, object]]:
    if not lines:
        return []
    result: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    for line in lines:
        clean = _clean(line)
        if not clean:
            continue
        looks_like_name = len(clean) < 90 and not re.search(r"description|responsib|role:|technolog|trách nhiệm|skills?:", clean, re.IGNORECASE)
        if looks_like_name and (current is None or len(current.get("project_name", "")) > 70):
            if current:
                result.append(current)
            current = {"project_name": clean, "role": "Not specified", "technologies": [], "description": "", "responsibilities": []}
            continue
        if current is None:
            current = {"project_name": "Not specified", "role": "Not specified", "technologies": [], "description": "", "responsibilities": []}
        if re.search(r"role", clean, re.IGNORECASE):
            current["role"] = clean.split(":", 1)[-1].strip()
        elif re.search(r"technolog|stack|skills?", clean, re.IGNORECASE):
            current["technologies"] = _items_from_lines([clean])
        elif re.search(r"description", clean, re.IGNORECASE):
            current["description"] = clean.split(":", 1)[-1].strip()
        else:
            current["responsibilities"].append(clean)
    if current:
        result.append(current)
    return result[:20]


DATE_TOKEN_PAT = (
    r"(?:(?:0?[1-9]|1[0-2])[-/.](?:19|20)\d{2}"
    r"|(?:19|20)\d{2}[-/.](?:0?[1-9]|1[0-2])"
    r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+(?:19|20)\d{2}"
    r"|(?:19|20)\d{2})"
)
FULL_DATE_RANGE_RE = re.compile(
    rf"(?P<start>{DATE_TOKEN_PAT})\s*(?:-|–|—|\bto\b|đến)\s*"
    rf"(?P<end>present|current|now|ongoing|hiện\s*nay|hiện\s*tại|nay|{DATE_TOKEN_PAT})",
    re.IGNORECASE,
)


def _experience(lines: list[str]) -> list[dict[str, object]]:
    if not lines:
        return []
    entries: list[dict[str, object]] = []
    date_indices = [idx for idx, ln in enumerate(lines) if FULL_DATE_RANGE_RE.search(ln)]
    if not date_indices:
        roles = [line for line in lines if ROLE_WORDS.search(line) and len(line) < 100]
        companies = [line for line in lines if "[ORGANIZATION]" in line or "company" in line.casefold()]
        if not roles:
            return []
        return [{
            "company": companies[0] if companies else "[ORGANIZATION]",
            "role": roles[0],
            "start_date": None,
            "end_date": None,
            "is_current": False,
            "responsibilities": _items_from_lines(lines[:20]),
            "projects": [],
        }]

    for pos, d_idx in enumerate(date_indices):
        seg_start = max(0, d_idx - 1) if (pos == 0 or d_idx - 1 > date_indices[pos - 1]) else d_idx
        next_d = date_indices[pos + 1] if pos + 1 < len(date_indices) else len(lines)
        seg_end = max(d_idx + 1, next_d - 1) if pos + 1 < len(date_indices) else len(lines)
        seg = lines[seg_start:seg_end]
        dm = FULL_DATE_RANGE_RE.search(lines[d_idx])
        if not dm:
            continue
        start_raw = dm.group("start").strip()
        end_raw = dm.group("end").strip()
        is_cur = bool(re.fullmatch(r"present|current|now|ongoing|hiện\s*nay|hiện\s*tại|nay", end_raw, re.I))
        role_cand = next(
            (
                _clean(FULL_DATE_RANGE_RE.sub("", ln))
                for ln in seg[:4]
                if ROLE_WORDS.search(ln) and len(_clean(FULL_DATE_RANGE_RE.sub("", ln))) < 90
            ),
            None,
        )
        comp_cand = next((ln for ln in seg[:3] if "[ORGANIZATION]" in ln or "company" in ln.casefold()), "[ORGANIZATION]")
        resp_lines = [
            ln for ln in seg
            if ln != lines[d_idx] and ln != role_cand and "[ORGANIZATION]" not in ln
        ]
        entries.append({
            "company": comp_cand,
            "role": role_cand or "Not specified",
            "start_date": start_raw,
            "end_date": "Present" if is_cur else end_raw,
            "is_current": is_cur,
            "responsibilities": _items_from_lines(resp_lines[:15]),
            "projects": [],
        })
    return entries[:12]


def extract_document(
    path: Path,
    classifier: SectionClassifier,
    reader: str = "pymupdf",
    *,
    document_id: str | None = None,
) -> dict:
    """Extract an anonymized PDF into the pre-enrichment CV structure.

    ``path.stem`` is the document identifier for the file-based pipeline. The
    recruiter service can materialize an S3 object under a neutral temporary
    name such as ``anonymized.pdf``; in that case it must supply the persisted
    submission UUID explicitly.
    """
    canonical_document_id = str(UUID(document_id or path.stem))
    lines = extract_blocks(path, reader=reader)
    sections = split_sections(lines, classifier)
    mixed_experience, mixed_projects, _mixed_other = partition_mixed_experience_project_lines(
        sections.get("experience_projects", [])
    )
    project_section_field, _project_section_reason = route_experience_project_section(
        sections.get("projects", []), "projects"
    )
    experience_section_field, _experience_section_reason = route_experience_project_section(
        sections.get("experience", []), "experience"
    )
    technical, tools, domain, soft, languages = _technical_skills(sections.get("skills", []))
    technical = _dedupe([*technical, *_skills_from_evidence(sections)])
    if not technical and not tools:
        technical, tools = _fallback_skills(lines)
    role = _target_role(sections.get("header", []), sections)
    experience_lines = [*mixed_experience]
    if experience_section_field == "experience":
        experience_lines.extend(sections.get("experience", []))
    if project_section_field == "experience":
        experience_lines.extend(sections.get("projects", []))
    if not experience_lines and not sections.get("projects") and not sections.get("experience_projects"):
        experience_lines = [line for line in lines if YEAR_RANGE.search(line) or MONTH_RANGE.search(line) or ROLE_WORDS.search(line)][:40]
    summary = _summary(sections) or _header_summary(sections.get("header", [])) or _fallback_summary(lines, classifier)
    result = {
        "document_id": canonical_document_id,
        "extracted_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "candidate_profile": {"target_role": role, "summary": summary, "total_years_experience": _years_experience(experience_lines)},
        "skills": {"technical_skills": technical, "tools_and_frameworks": tools, "domain_knowledge": domain, "soft_skills": soft, "languages": languages},
        "work_experience": _experience(experience_lines),
        "personal_projects": _projects([
            *(sections.get("projects", []) if project_section_field == "projects" else []),
            *(sections.get("experience", []) if experience_section_field == "projects" else []),
            *mixed_projects,
        ]),
        "education": _education(sections.get("education", []), lines),
        "certifications": [{"name": line, "issuer": "Not specified", "year": (YEAR_RE.findall(line) or ["Not specified"])[-1]} for line in sections.get("certifications", []) if len(line) > 3],
        "awards": [{"title": line, "year": (YEAR_RE.findall(line) or ["Not specified"])[-1]} for line in sections.get("awards", []) if len(line) > 3],
        "activities": [{"organization": line, "role": "Not specified", "period": "Not specified", "description": ""} for line in sections.get("activities", []) if len(line) > 3],
    }
    return result


def build_coordinate_section_evidence(path: Path, classifier: SectionClassifier) -> dict:
    """Keep coordinate-backed section evidence for Gemini review.

    This is intentionally conservative: only recognised headings open a
    section, while unassigned text remains explicit evidence instead of being
    silently guessed into a field.
    """
    document = pymupdf.open(path)
    sections: dict[str, list[dict]] = defaultdict(list)
    unassigned: list[dict] = []
    try:
        for page_number, page in enumerate(document, start=1):
            rows: dict[tuple[int, int], list[tuple[float, float, float, float, str]]] = defaultdict(list)
            for word in get_page_words(page):
                if len(word) >= 8 and str(word[4]).strip():
                    x0, y0, x1, y1, token, block_no, line_no, _ = word
                    rows[(int(block_no), int(line_no))].append((x0, y0, x1, y1, _clean(token)))
            current_by_column: dict[int, str | None] = defaultdict(lambda: None)
            for words in sorted(rows.values(), key=lambda items: (min(item[1] for item in items), min(item[0] for item in items))):
                words.sort(key=lambda item: item[0])
                text = _clean(" ".join(item[4] for item in words))
                if not text:
                    continue
                x0, y0 = min(item[0] for item in words), min(item[1] for item in words)
                x1, y1 = max(item[2] for item in words), max(item[3] for item in words)
                column = 0 if x0 < page.rect.width / 2 else 1
                heading = classifier.classify(text.rstrip(":"))
                if heading:
                    current_by_column[column] = heading
                    continue
                item = {"page": page_number, "bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)], "text": text}
                field = current_by_column[column]
                if field:
                    sections[field].append(item)
                else:
                    unassigned.append(item)
    finally:
        document.close()
    return {
        "sections": {field: items for field, items in sections.items()},
        "unassigned_blocks": unassigned,
        "warning": "Coordinate evidence is deterministic; Gemini must not infer facts outside this evidence or source text.",
    }


def extract_document_canonical(path: Path, classifier: SectionClassifier, reader: str = "pymupdf") -> dict:
    """Extract one anonymized PDF into the canonical CV contract."""
    from ..contract.schema import normalize_payload, preserve_placeholders
    from ..contract.timeline import normalize_timeline_v2

    source_text = "\n".join(extract_blocks(path, reader=reader))
    legacy = preserve_placeholders(
        normalize_payload(extract_document(path, classifier, reader=reader), document_id=path.stem),
        source_text,
    )
    return normalize_timeline_v2(legacy, document_id=path.stem, reader=reader)


def _safe_error_reason(error: Exception) -> str:
    msg = str(error)
    if "Gemini HTTP 429" in msg or "quota" in msg.casefold():
        return "GEMINI_HTTP_429_QUOTA"
    if "Gemini HTTP 503" in msg:
        return "GEMINI_HTTP_503_UNAVAILABLE"
    if "Gemini invalid JSON" in msg:
        return "GEMINI_INVALID_JSON"
    if "LLM extraction validation failed:" in msg:
        return msg.split("LLM extraction validation failed:", 1)[1].strip()[:120]
    return type(error).__name__


def extract_directory(
    input_dir: Path,
    output_dir: Path,
    model_dir: Path | None = None,
    reader: str = "layout-gemini",
    use_llm: bool = False,
    *,
    workers: int = 1,
    resume: bool = False,
) -> list[Path]:
    from concurrent.futures import ThreadPoolExecutor
    from .stages import (
        enrich_payload,
        extract_coordinate_rules,
        validate_canonical_payload,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    classifier = SectionClassifier(model_dir)
    sources = sorted(input_dir.glob("*.pdf"))

    def _process_one(source: Path) -> tuple[Path | None, dict[str, str]]:
        destination = output_dir / f"{source.stem}.json"
        if resume and destination.is_file():
            try:
                existing = json.loads(destination.read_text(encoding="utf-8"))
                if isinstance(existing, dict) and existing.get("document_id") == source.stem:
                    return destination, {"document_id": source.stem, "status": "EXTRACTED", "resumed": "true"}
            except (OSError, json.JSONDecodeError):
                pass
        effective_reader = "pymupdf" if reader == "layout-gemini" else reader
        payload = extract_document(source, classifier, reader=effective_reader)
        source_text = "\n".join(extract_blocks(source, reader=effective_reader))
        if not has_meaningful_cv_text(source_text):
            return None, {
                "document_id": source.stem,
                "status": "BLOCKED",
                "error_category": "OCR_REQUIRED",
            }
        if use_llm or reader == "layout-gemini":
            try:
                evidence = extract_coordinate_rules(source) if reader == "layout-gemini" else None
                payload = enrich_payload(payload, source_text, deterministic_evidence=evidence)
            except Exception as error:  # fail closed: no scoring JSON for this CV
                return None, {
                    "document_id": source.stem,
                    "status": "BLOCKED",
                    "error_category": type(error).__name__,
                    "error_reason": _safe_error_reason(error),
                }
        payload = validate_canonical_payload(
            payload,
            source_text=source_text,
            document_id=source.stem,
            reader=reader,
        )
        destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return destination, {"document_id": source.stem, "status": "EXTRACTED"}

    if workers > 1 and len(sources) > 1:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_process_one, sources))
    else:
        results = [_process_one(s) for s in sources]

    outputs = [dest for dest, _ in results if dest is not None]
    documents = [doc_meta for _, doc_meta in results]
    manifest = {
        "input_count": len(documents),
        "reader": reader,
        "llm": use_llm or reader == "layout-gemini",
        "outbound_processing": reader == "layout-gemini",
        "model": str(model_dir) if classifier.available else "heuristic-fallback",
        "outputs": [path.name for path in outputs],
        "documents": documents,
        "blocked_count": sum(item["status"] == "BLOCKED" for item in documents),
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return outputs
