from __future__ import annotations

import re
from .base import EntityDetector
from .header_rules import HeaderContactDetector
from ..models import Detection


class EnglishNameDetector(EntityDetector):
    """Detector for English personal names and explicit label-value name declarations.

    Complements VietnameseNameDetector to ensure zero leakage of Western names,
    labeled names, and multi-line English names in CV headers.
    """

    available = True

    FIRST_NAMES = {
        "John", "James", "Robert", "Michael", "William", "David", "Richard", "Joseph",
        "Thomas", "Charles", "Christopher", "Daniel", "Matthew", "Anthony", "Donald",
        "Mark", "Paul", "Steven", "Andrew", "Kenneth", "Joshua", "Kevin", "Brian",
        "George", "Edward", "Ronald", "Timothy", "Jason", "Jeffrey", "Ryan", "Jacob",
        "Gary", "Nicholas", "Eric", "Jonathan", "Stephen", "Larry", "Justin", "Scott",
        "Brandon", "Benjamin", "Samuel", "Gregory", "Frank", "Alexander", "Raymond",
        "Patrick", "Jack", "Dennis", "Jerry", "Tyler", "Aaron", "Jose", "Adam",
        "Nathan", "Henry", "Douglas", "Zachary", "Peter", "Kyle", "Walter", "Harold",
        "Jeremy", "Ethan", "Carl", "Keith", "Roger", "Gerald", "Christian", "Terry",
        "Sean", "Arthur", "Austin", "Noah", "Lawrence", "Jesse", "Joe", "Bryan",
        "Billy", "Jordan", "Albert", "Dylan", "Bruce", "Willie", "Gabriel", "Alan",
        "Juan", "Logan", "Wayne", "Ralph", "Roy", "Eugene", "Randy", "Vincent",
        "Russell", "Louis", "Philip", "Bobby", "Johnny", "Bradley", "Sam", "Alex",
        "Oliver", "Lucas", "Mason", "Aiden", "Jackson", "Leo", "Luke", "Carter",
        "Max", "Ian", "Mary", "Patricia", "Jennifer", "Linda", "Elizabeth", "Barbara",
        "Susan", "Jessica", "Sarah", "Karen", "Nancy", "Lisa", "Betty", "Margaret",
        "Sandra", "Ashley", "Kimberly", "Emily", "Donna", "Michelle", "Dorothy",
        "Carol", "Amanda", "Melissa", "Deborah", "Stephanie", "Rebecca", "Sharon",
        "Laura", "Cynthia", "Kathleen", "Amy", "Shirley", "Angela", "Helen", "Anna",
        "Brenda", "Pamela", "Nicole", "Samantha", "Katherine", "Christine", "Debra",
        "Rachel", "Carolyn", "Janet", "Maria", "Catherine", "Heather", "Diane",
        "Julie", "Joyce", "Victoria", "Kelly", "Christina", "Lauren", "Joan",
        "Evelyn", "Olivia", "Judith", "Megan", "Cheryl", "Andrea", "Hannah",
        "Martha", "Jacqueline", "Frances", "Gloria", "Ann", "Teresa", "Kathryn",
        "Sara", "Janice", "Jean", "Alice", "Madison", "Doris", "Abigail", "Julia",
        "Judy", "Grace", "Denise", "Amber", "Marilyn", "Beverly", "Danielle",
        "Theresa", "Sophia", "Marie", "Diana", "Brittany", "Natalie", "Isabella",
        "Charlotte", "Chloe", "Mia", "Ava", "Harper", "Ella", "Camila", "Luna",
        "Sofia", "Avery", "Mila", "Aria", "Scarlett", "Penelope", "Layla", "Nora",
        "Riley", "Zoey", "Stella", "Hazel", "Ellie", "Paisley", "Audrey", "Skylar",
        "Violet", "Claire", "Bella", "Aurora", "Lucy", "Caroline", "Genesis", "Aaliyah",
        "Kennedy", "Kinsley", "Allison", "Maya",
    }

    _FIRST_NAME_RE = "|".join(re.escape(fn) for fn in sorted(FIRST_NAMES, key=len, reverse=True))

    # Match English Name (First Name + 1-3 capitalized words, either on same line or across 2 lines)
    ENGLISH_NAME_PATTERN = re.compile(
        rf"\b(?P<first>{_FIRST_NAME_RE})\b(?:[ \t]+|[ \t]*\r?\n[ \t]*)(?P<rest>[A-Z][a-zA-Z'’.-]+(?:[ \t]+[A-Z][a-zA-Z'’.-]+){{0,2}})\b",
        re.I,
    )

    LABEL_NAME_PATTERN = re.compile(
        r"""(?ix)
        (?:^|(?<=[|•·\t;,]))\s*
        (?P<label>họ\s*(?:và\s*)?tên|full\s*name|candidate\s*(?:name)?|applicant\s*(?:name)?|name|tên)\s*[:\-]\s*
        (?P<value>[A-Za-zÀ-ỹĐđ'’.-]+(?:\s+[A-Za-zÀ-ỹĐđ'’.-]+){1,5})
        """
    )

    NAME_LABEL_STANDALONE = re.compile(
        r"^(?:họ\s*(?:và\s*)?tên|full\s*name|candidate\s*name|applicant\s*name|name|tên)$",
        re.I,
    )

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        findings: list[Detection] = []
        lines = HeaderContactDetector._lines(text)

        # 1. Explicit label-value pairs on same line
        for match in self.LABEL_NAME_PATTERN.finditer(text):
            val = match.group("value").strip()
            # Trim trailing roles or section names if attached
            val_tokens = val.split()
            valid_tokens = []
            for tok in val_tokens:
                cleaned = tok.strip(":/,-.")
                if (
                    HeaderContactDetector.ROLE.search(cleaned)
                    or HeaderContactDetector.SECTION_HEADING.match(cleaned)
                    or HeaderContactDetector.is_contact_field_label(cleaned)
                ):
                    break
                valid_tokens.append(tok)
            if len(valid_tokens) >= 2:
                final_val = " ".join(valid_tokens)
                v_start = match.start("value")
                v_end = v_start + len(final_val)
                findings.append(
                    Detection(
                        start=v_start,
                        end=v_end,
                        entity_type="PERSON_NAME",
                        confidence=0.92,
                        source="label_value_name",
                    )
                )

        # 2. Standalone label followed by name on next line (in header/contact area)
        for i, (offset, line) in enumerate(lines[:15]):
            stripped = line.strip().rstrip(":：").strip()
            if self.NAME_LABEL_STANDALONE.fullmatch(stripped) and i + 1 < len(lines):
                next_offset, next_line = lines[i + 1]
                next_val = next_line.strip()
                tokens = next_val.split()
                if (
                    2 <= len(tokens) <= 5
                    and all(tok[0].isupper() for tok in tokens if tok)
                    and not HeaderContactDetector.ROLE.search(next_val)
                    and not HeaderContactDetector.SECTION_HEADING.fullmatch(next_val)
                ):
                    val_start = next_offset + len(next_line) - len(next_line.lstrip())
                    val_end = val_start + len(next_val)
                    findings.append(
                        Detection(
                            start=val_start,
                            end=val_end,
                            entity_type="PERSON_NAME",
                            confidence=0.91,
                            source="label_next_line_name",
                        )
                    )

        # 3. English Name Pattern
        for match in self.ENGLISH_NAME_PATTERN.finditer(text):
            full_name = match.group(0).strip()
            tokens = full_name.split()
            if len(tokens) < 2:
                continue
            # Must be capitalized words
            if not all(t[0].isupper() for t in tokens):
                continue
            # Exclude known false positives (e.g. tools, roles, section headers)
            if HeaderContactDetector.ROLE.search(full_name):
                continue
            if HeaderContactDetector.SECTION_HEADING.search(full_name):
                continue
            if HeaderContactDetector.is_contact_field_label(full_name):
                continue
            before = text[max(0, match.start() - 25):match.start()]
            if re.search(r"\b(?:street|st|road|rd|avenue|ave|district|ward|city|province)\s*$", before, re.I):
                continue
            if re.search(r"\b(?:university|college|school|company|corp|ltd|inc)\s*$", before, re.I):
                continue

            end_pos = match.end()
            # Check multi-line continuation only for short names (e.g. single first name + middle on line 1)
            # and do not swallow a subsequent independent full name
            if len(tokens) <= 2:
                rest = text[end_pos:]
                continuation = re.match(r"^[ \t]*\r?\n[ \t]*([^\r\n]+)", rest)
                if continuation:
                    next_line = continuation.group(1).strip()
                    first_next_word = next_line.split()[0] if next_line.split() else ""
                    is_new_name_start = (
                        first_next_word.capitalize() in self.FIRST_NAMES
                    )
                    if (
                        not is_new_name_start
                        and not HeaderContactDetector.ROLE.search(next_line)
                        and not HeaderContactDetector.SECTION_HEADING.fullmatch(next_line)
                        and not HeaderContactDetector.is_contact_field_label(next_line)
                    ):
                        c_tokens = next_line.split()
                        if 1 <= len(c_tokens) <= 2 and (len(tokens) + len(c_tokens) <= 4) and all(tok[0].isupper() for tok in c_tokens):
                            end_pos += continuation.end(1)

            findings.append(
                Detection(
                    start=match.start(),
                    end=end_pos,
                    entity_type="PERSON_NAME",
                    confidence=0.84,
                    source="english_name_pattern",
                )
            )

        return findings
