from __future__ import annotations

import re

from ..models import Detection


# These are public, generic skills/tools and document types, not employers.
# The guard is deliberately narrow: it only suppresses an ORGANIZATION span
# when the span overlaps one of these complete terms. Genuine organisation
# detections outside this vocabulary remain redacted.
PUBLIC_TOOL_TERMS = (
    "API testing",
    "Confluence",
    "DBEaver",
    "GitHub",
    "GitLab",
    "Google Suite",
    "Google Workspace",
    "JIRA",
    "Microsoft Office",
    "Postman",
    "PowerPoint",
    "Selenium",
    "SQL Server",
    "SRS",
    "Swagger",
    "Test Plan",
    "Trello",
    "User Guide",
    "User-story",
    "User story",
    "Word",
    "Excel",
    # A common misspelling observed in CVs; treating it as a tool is safer
    # than producing unreadable partial redactions.
    "Confuence",
)

PUBLIC_DOMAINS = {
    # Tech giants / Cloud / Platforms
    "google.com", "microsoft.com", "amazon.com", "apple.com", "meta.com",
    "aws.amazon.com", "azure.microsoft.com", "cloud.google.com", "firebase.google.com",
    "github.com", "gitlab.com", "bitbucket.org", "sourceforge.net",
    "docker.com", "kubernetes.io", "jenkins.io", "apache.org",
    # Programming languages & package registries
    "python.org", "pypi.org", "golang.org", "rust-lang.org",
    "nodejs.org", "npmjs.com", "oracle.com", "java.com",
    "php.net", "ruby-lang.org", "typescriptlang.org", "kotlinlang.org",
    "swift.org", "scala-lang.org", "dart.dev",
    # Frameworks & UI
    "react.dev", "reactjs.org", "vuejs.org", "angular.io", "angular.dev",
    "djangoproject.com", "flask.palletsprojects.com", "fastapi.tiangolo.com",
    "spring.io", "dotnet.microsoft.com", "flutter.dev",
    "getbootstrap.com", "tailwindcss.com", "mui.com",
    # Databases & infra
    "mongodb.com", "postgresql.org", "mysql.com", "redis.io", "elastic.co",
    "sqlite.org", "neo4j.com", "kafka.apache.org", "socket.io",
    # Productivity, Collaboration & Testing Tools
    "postman.com", "swagger.io", "atlassian.com", "jira.atlassian.com",
    "confluence.atlassian.com", "trello.com", "figma.com", "notion.so",
    "slack.com", "zoom.us", "selenium.dev", "cypress.io", "playwright.dev",
    # Education, Docs, References
    "w3schools.com", "geeksforgeeks.org", "stackoverflow.com",
    "medium.com", "wikipedia.org", "mozilla.org", "w3.org", "dev.to",
    "coursera.org", "udemy.com", "edx.org", "freecodecamp.org",
    "leetcode.com", "hackerrank.com", "codewars.com",
}


def is_public_domain(url_or_domain: str) -> bool:
    clean = re.sub(r"^(?:https?://)?(?:www\.)?", "", url_or_domain.strip().lower())
    host = clean.split("/")[0].split(":")[0]
    parts = host.split(".")
    for i in range(len(parts)):
        sub = ".".join(parts[i:])
        if sub in PUBLIC_DOMAINS:
            return True
    return False


VIETNAM_PROVINCES = {
    # 5 centrally-governed cities
    "hà nội", "hồ chí minh", "tp.hcm", "tphcm", "sài gòn", "đà nẵng", "hải phòng", "cần thơ",
    "hanoi", "danang", "ho chi minh city", "hcmc", "saigon", "vietnam", "viet nam", "việt nam",
    # 58 provinces & major provincial cities
    "an giang", "bà rịa - vũng tàu", "bà rịa", "vũng tàu", "bắc giang", "bắc kạn", "bạc liêu",
    "bắc ninh", "bến tre", "bình định", "bình dương", "bình phước", "bình thuận", "cà mau",
    "cao bằng", "đắk lắk", "đắc lắc", "đắk nông", "điện biên", "đồng nai", "đồng tháp",
    "gia lai", "hà giang", "hà nam", "hà tĩnh", "hải dương", "hậu giang", "hòa bình",
    "hưng yên", "khánh hòa", "nha trang", "kiên giang", "kon tum", "lai châu", "lâm đồng",
    "đà lạt", "lạng sơn", "lào cai", "long an", "nam định", "nghệ an", "vinh", "ninh bình",
    "ninh thuận", "phú thọ", "phú yên", "quảng bình", "quảng nam", "quảng ngãi", "quảng ninh",
    "quảng trị", "sóc trăng", "sơn la", "tây ninh", "thái bình", "thái nguyên", "thanh hóa",
    "thừa thiên huế", "huế", "tiền giang", "trà vinh", "tuyên quang", "vĩnh long", "vĩnh phúc", "yên bái",
    # unaccented
    "ha noi", "ho chi minh", "sai gon", "da nang", "hai phong", "can tho",
    "an giang", "ba ria - vung tau", "ba ria", "vung tau", "bac giang", "bac kan", "bac lieu",
    "bac ninh", "ben tre", "binh dinh", "binh duong", "binh phuoc", "binh thuan", "ca mau",
    "cao bang", "dak lak", "dac lac", "dak nong", "dien bien", "dong nai", "dong thap",
    "gia lai", "ha giang", "ha nam", "ha tinh", "hai duong", "hau giang", "hoa binh",
    "hung yen", "khanh hoa", "nha trang", "kien giang", "kon tum", "lai chau", "lam dong",
    "da lat", "lang son", "lao cai", "long an", "nam dinh", "nghe an", "ninh binh",
    "ninh thuan", "phu tho", "phu yen", "quang binh", "quang nam", "quang ngai", "quang ninh",
    "quang tri", "soc trang", "son la", "tay ninh", "thai binh", "thai nguyen", "thanh hoa",
    "thua thien hue", "tien giang", "tra vinh", "tuyen quang", "vinh long", "vinh phuc", "yen bai",
}


def is_vietnam_province(val: str) -> bool:
    clean = val.strip().lower()
    return clean in VIETNAM_PROVINCES


def _tool_ranges(text: str) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for term in PUBLIC_TOOL_TERMS:
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.IGNORECASE)
        ranges.extend((match.start(), match.end()) for match in pattern.finditer(text))
    return ranges


def exclude_public_tool_false_positives(text: str, detections: list[Detection]) -> list[Detection]:
    """Keep known QA/Dev tool names when a NER model mislabels them as ORG.

    The NER output may be a fragment such as ``IR`` inside ``JIRA``. Overlap,
    rather than exact equality, is therefore required to avoid corrupting a
    skill list. Direct identifiers and non-tool organisation findings are not
    altered.
    """
    tools = _tool_ranges(text)
    return [
        item
        for item in detections
        if item.entity_type != "ORGANIZATION"
        or not any(item.start < end and item.end > start for start, end in tools)
    ]
