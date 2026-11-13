from __future__ import annotations

import re
import unicodedata
from ..models import Detection


TECH_ACRONYMS = frozenset({
    "C", "R", "GO", "JS", "TS", "UI", "UX", "QA", "QC", "AI", "ML", "SQL",
    "DB", "API", "OS", "GIT", "AWS", "GCP", "IT", "HR", "PM", "BA", "PO",
    "PHP", "CSS", "HTML", "VUE", "NET",
})


COMMON_STOPWORDS = frozenset({
    "it", "me", "to", "at", "on", "in", "by", "of", "or", "and", "an", "as", "is", "be",
    "cv", "hr", "qa", "qc", "dev", "app", "web", "com", "net", "org", "gmail", "yahoo",
})


def remove_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).replace("đ", "d").replace("Đ", "D")


def propagate_name_and_contact_aliases(
    text: str,
    detections: list[Detection],
) -> list[Detection]:
    """Generate and propagate candidate name and contact aliases across all sections.

    1. Collects primary names from HeaderLayoutNameDetector or early PERSON_NAME detections.
    2. Collects email usernames (unconditionally, regardless of length).
    3. Generates unaccented, Title Case, ALL CAPS, and username aliases.
    4. Searches for exact matches across the full text:
       - Multi-word names (>= 2 syllables): redacted with word boundaries.
       - Single-word names (< 4 chars): ONLY redacted if Title Case or ALL CAPS, NOT lowercase,
         and NOT in TECH_ACRONYMS / COMMON_STOPWORDS.
       - Email usernames: redacted across the text when appearing as discrete tokens or URL slugs.
    """
    new_detections: list[Detection] = []
    all_spans = {(d.start, d.end) for d in detections}

    # 1. Collect candidate names
    name_strings: set[str] = set()
    for d in detections:
        if d.entity_type == "PERSON_NAME":
            raw_val = text[d.start:d.end].strip()
            if 2 <= len(raw_val.split()) <= 5:
                name_strings.add(raw_val)

    # 2. Collect email usernames (unconditionally, even if < 4 characters)
    email_usernames: set[str] = set()
    email_user_parts: set[str] = set()
    for d in detections:
        if d.entity_type == "EMAIL":
            val = text[d.start:d.end].strip()
            if "@" in val:
                u = val.split("@")[0].strip()
                if u and u.lower() not in COMMON_STOPWORDS and u.upper() not in TECH_ACRONYMS:
                    email_usernames.add(u)
                for part in re.split(r"[._\-+]", u):
                    if len(part) >= 2 and part.lower() not in COMMON_STOPWORDS and part.upper() not in TECH_ACRONYMS:
                        if len(part) >= 4:
                            email_usernames.add(part)
                        else:
                            email_user_parts.add(part)

    # 3. Generate name aliases
    alias_phrases: set[str] = set()
    alias_single_words: set[str] = set()

    for name in name_strings:
        alias_phrases.add(name)
        unacc = remove_accents(name)
        alias_phrases.add(unacc)
        alias_phrases.add(name.upper())
        alias_phrases.add(unacc.upper())
        alias_phrases.add(name.title())
        alias_phrases.add(unacc.title())
        words = name.split()
        unacc_words = unacc.split()
        for w in (words[-1], unacc_words[-1]):
            if len(w) >= 2 and w.lower() not in COMMON_STOPWORDS:
                alias_single_words.add(w)

    for p in email_user_parts:
        alias_single_words.add(p)

    # 4. Search and create detections for email usernames across text
    for username in email_usernames:
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(username)}(?![A-Za-z0-9])", re.I)
        for m in pattern.finditer(text):
            span = (m.start(), m.end())
            if span not in all_spans:
                inside = any(start <= m.start() and m.end() <= end for start, end in all_spans)
                if not inside:
                    new_detections.append(
                        Detection(
                            start=m.start(),
                            end=m.end(),
                            entity_type="PERSON_NAME",
                            confidence=0.92,
                            source="email_username_alias",
                        )
                    )
                    all_spans.add(span)

    # 5. Search multi-word aliases
    for phrase in sorted(alias_phrases, key=len, reverse=True):
        pattern = re.compile(rf"(?<![A-Za-z0-9À-ỹĐđ]){re.escape(phrase)}(?![A-Za-z0-9À-ỹĐđ])")
        for m in pattern.finditer(text):
            span = (m.start(), m.end())
            if span not in all_spans:
                inside = any(start <= m.start() and m.end() <= end for start, end in all_spans)
                if not inside:
                    new_detections.append(
                        Detection(
                            start=m.start(),
                            end=m.end(),
                            entity_type="PERSON_NAME",
                            confidence=0.95,
                            source="name_alias_propagation",
                        )
                    )
                    all_spans.add(span)

    # 6. Search single-word aliases (< 4 chars requires Title Case / ALL CAPS, never lowercase)
    for single in alias_single_words:
        if single.upper() in TECH_ACRONYMS or single.lower() in COMMON_STOPWORDS:
            continue
        pattern = re.compile(
            rf"(?<![A-Za-z0-9À-ỹĐđ])({re.escape(single.title())}|{re.escape(single.upper())})(?![A-Za-z0-9À-ỹĐđ])"
        )
        for m in pattern.finditer(text):
            span = (m.start(), m.end())
            matched_str = m.group(1)
            # Never match lowercase (e.g. 'an' in 'an toan', 'nam' in 'viet nam')
            if matched_str.islower():
                continue
            if span not in all_spans:
                inside = any(start <= m.start() and m.end() <= end for start, end in all_spans)
                if not inside:
                    prefix = text[max(0, m.start() - 30):m.start()].lower()
                    has_name_context = any(
                        term in prefix
                        for term in ("tên", "ứng viên", "candidate", "mr", "ms", "họ", "name", ":", "-")
                    )
                    if len(matched_str) >= 4 or has_name_context:
                        new_detections.append(
                            Detection(
                                start=m.start(),
                                end=m.end(),
                                entity_type="PERSON_NAME",
                                confidence=0.85,
                                source="single_name_alias",
                            )
                        )
                        all_spans.add(span)

    return detections + new_detections
