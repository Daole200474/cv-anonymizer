"""Evidence safety: positive statements and non-overlapping calendar credit."""
import re

_CLAUSES = re.compile(r";|[.!?](?:\s|$)|\n|\bbut\b|\bhowever\b|\bnhưng\b|\btuy nhiên\b", re.IGNORECASE)
_NEGATION = re.compile(r"(?<!\w)(?:no|not|never|without|neither|cannot|can't|haven't|hasn't|didn't|don't|doesn't|không|chưa)\b", re.IGNORECASE)
_POSITIVE_START = re.compile(r"^(?:(?:i|we|they)\s+)?(?:used?|worked?|developed?|implemented?|built|wrote|created?|performed?|tested?|validated?|maintained?|designed?|experienced?|proficient|skilled|familiar|có|đã|sử dụng|viết|triển khai|thành thạo|kinh nghiệm)\b", re.IGNORECASE)


def positive_evidence_text(text: str) -> str:
    """Drop negated clauses, including noun lists, without rejecting NoSQL.

    Contrast clauses and explicit positive verbs end inherited comma-list
    negation. Statements such as 'no errors' and 'not only' are not denials.
    """
    positive = []
    for clause in _CLAUSES.split(str(text)):
        inherited_negation = False
        for part in clause.split(","):
            part = part.strip()
            if not part:
                continue
            probe = re.sub(r"\bnot\s+only\b|\bkhông\s+chỉ\b", lambda m: " " * len(m.group()), part, flags=re.IGNORECASE)
            probe = re.sub(r"\b(?:no|without)\s+(?:any\s+)?(?:issues?|errors?|downtime|problems?|defects?)\b|\bkhông\s+(?:(?:có|gặp)\s+)?(?:lỗi|sự cố)\b", lambda m: " " * len(m.group()), probe, flags=re.IGNORECASE)
            denial = _NEGATION.search(probe)
            if denial:
                # A positive action before a denial is still evidence: building
                # RabbitMQ without Kafka proves RabbitMQ, not Kafka.
                if _POSITIVE_START.search(part) and part[:denial.start()].strip():
                    positive.append(part[:denial.start()].strip())
                inherited_negation = True
            elif _POSITIVE_START.search(part):
                inherited_negation = False
            if not inherited_negation:
                positive.append(part)
    return " ; ".join(positive)


def union_experience_years(records: list[dict]) -> float:
    """Count each inclusive calendar month once across selected work records."""
    intervals = sorted((row["start_month"], row["end_month"]) for row in records
                       if isinstance(row.get("start_month"), int) and isinstance(row.get("end_month"), int)
                       and row["end_month"] >= row["start_month"])
    months, current = 0, None
    for start, end in intervals:
        if current is None:
            current = (start, end)
        elif start <= current[1] + 1:
            current = (current[0], max(current[1], end))
        else:
            months += current[1] - current[0] + 1
            current = (start, end)
    if current is not None:
        months += current[1] - current[0] + 1
    return round(months / 12, 2)
