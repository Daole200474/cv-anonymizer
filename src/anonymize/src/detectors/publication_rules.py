from __future__ import annotations

import re
import unicodedata

from .base import EntityDetector
from ..models import Detection, ExtractedBlock
from ..redaction.text import (
    SAFE_PUBLICATION_PUBLISHED,
    SAFE_PUBLICATION_RESEARCH,
    SAFE_PUBLICATION_UNDER_REVIEW,
)


def _fold_text(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.replace("đ", "d").replace("Đ", "D"))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9 ]+", " ", value.lower()).strip()


def _normalize_heading(line: str) -> str:
    raw = line.strip()
    raw = re.sub(r"^\s*(?:[-*•·▪●▸➢]|(?:\d+|[ivxlcdm]+)[.)])\s*", "", raw, flags=re.I)
    raw = raw.rstrip(":：-–— ").strip()
    tokens = raw.split()
    if len(tokens) >= 4 and all(len(tok) <= 2 and tok.isalpha() for tok in tokens):
        groups = re.split(r"\s{2,}", raw)
        if len(groups) >= 2:
            raw = " ".join("".join(g.split()) for g in groups if g.strip())
        else:
            raw = "".join(tokens)
    folded = " ".join(_fold_text(raw).split())
    folded = re.sub(r"\b(?:and|va)\b", " ", folded)
    return " ".join(folded.split())


def _is_empty_or_none_content(text: str) -> bool:
    stripped = re.sub(r"^[\s\-*•·▪●▸➢\d.\[\]()_:：–—|/\\]+", "", text).strip()
    stripped = re.sub(r"[\s\-*•·▪●▸➢._:：–—|/\\]+$", "", stripped).strip()
    if not stripped:
        return True
    folded = " ".join(_fold_text(stripped).split())
    if not folded:
        return True
    return folded in {
        "none", "n a", "na", "nil", "no", "null", "not applicable", "tbd", "tbu",
        "updating", "to be updated", "coming soon", "no publications", "no publication",
        "no papers", "no research", "no awards", "no award", "no honors", "no honours",
        "khong", "khong co", "chua co", "chua", "dang cap nhat", "chua co cong bo",
        "chua co bai bao", "chua co nghien cuu", "chua co giai thuong", "khong ap dung",
    }


PUBLICATION_HEADING_ALIASES = frozenset({
    "publication", "publications", "scientific publication", "scientific publications",
    "research publication", "research publications", "academic publication", "academic publications",
    "selected publication", "selected publications", "refereed publication", "refereed publications",
    "peer reviewed publication", "peer reviewed publications",
    "journal publication", "journal publications", "conference publication", "conference publications",
    "research paper", "research papers", "academic paper", "academic papers",
    "published paper", "published papers", "paper", "papers",
    "journal article", "journal articles", "conference paper", "conference papers",
    "patent", "patents", "publication patent", "publications patents",
    "research publication patent", "research publications patents",
    "research output", "research outputs", "scientific research", "academic research",
    "preprint", "preprints", "manuscript", "manuscripts",
    "cong bo", "cong bo khoa hoc", "cac cong bo", "cac cong bo khoa hoc",
    "bai bao", "bai bao khoa hoc", "cac bai bao", "cac bai bao khoa hoc",
    "nghien cuu khoa hoc", "hoat dong nghien cuu khoa hoc", "nghien cuu cong bo",
    "cong trinh nghien cuu", "cong trinh khoa hoc", "cong trinh cong bo",
    "an pham khoa hoc", "an pham nghien cuu", "bang sang che", "sang che",
    "cong bo bang sang che", "bai bao bang sang che",
})

OTHER_SECTION_HEADING_ALIASES = frozenset({
    "summary", "professional summary", "executive summary", "career summary", "overview",
    "professional overview", "objective", "objectives", "career objective", "career objectives",
    "career goal", "career goals", "about", "about me", "profile", "personal details",
    "personal information", "contact", "contact info", "contact information",
    "education", "academic", "academic background", "education qualifications",
    "educational background", "qualifications", "education training",
    "experience", "work experience", "working experience", "professional experience",
    "relevant experience", "employment history", "work history", "career history",
    "skill", "skills", "technical skill", "technical skills", "tech skills", "core skills",
    "key skills", "professional skills", "additional skills", "expertise", "technical expertise",
    "core competencies", "competencies", "tools", "technologies", "tools technologies",
    "project", "projects", "personal project", "personal projects", "academic project",
    "academic projects", "side projects", "key projects", "notable projects",
    "selected project", "selected projects", "featured project", "featured projects",
    "work experience projects", "experience projects",
    "certification", "certifications", "certificate", "certificates", "licenses",
    "licenses certifications", "courses", "training", "professional training",
    "language", "languages", "language skills", "foreign languages",
    "award", "awards", "honor", "honors", "honour", "honours", "honors awards",
    "honours awards", "awards honors", "awards honours", "prizes", "scholarships",
    "achievements", "accomplishments", "awards achievements", "honors scholarships",
    "activity", "activities", "extracurricular activities", "volunteer", "volunteering",
    "interest", "interests", "research interest", "research interests", "hobbies", "hobby",
    "references", "reference", "referees",
    "strengths", "soft skills", "portfolio", "additional information",
    "additional research achievements", "research achievements", "academic achievements",
    "gioi thieu", "gioi thieu ban than", "muc tieu", "muc tieu nghe nghiep", "tom tat",
    "thong tin ca nhan", "thong tin lien he", "lien he",
    "hoc van", "trinh do hoc van", "qua trinh hoc tap", "dao tao", "hoc van dao tao",
    "kinh nghiem", "kinh nghiem lam viec", "qua trinh lam viec", "lich su lam viec",
    "ky nang", "cac ky nang", "ky nang chuyen mon", "ky nang ky thuat", "ky nang mem",
    "cong cu", "du an", "du an ca nhan", "du an tieu bieu", "du an noi bat", "do an",
    "chung chi", "chung nhan", "khoa hoc", "ngoai ngu", "ngon ngu", "trinh do ngoai ngu",
    "giai thuong", "cac giai thuong", "giai thuong thanh tich", "giai thuong danh hieu",
    "giai thuong hoc bong", "hoc bong giai thuong", "hoc bong", "danh hieu", "khen thuong",
    "thanh tich", "thanh tich noi bat", "thanh tuu", "thanh tuu noi bat",
    "hoat dong", "hoat dong ngoai khoa", "so thich", "nguoi tham chieu", "thong tin bo sung",
})

WORK_DATE_RANGE_RE = re.compile(
    r"(?i)(?:^|\s)(?:"
    r"(?:0?[1-9]|1[0-2])[/-](?:19|20)\d{2}|"
    r"(?:19|20)\d{2}[/-](?:0?[1-9]|1[0-2])|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(?:19|20)\d{2}|"
    r"(?:19|20)\d{2}"
    r")\s*(?:-|–|—|\bto\b|đến)\s*(?:"
    r"present|current|now|ongoing|hiện\s*nay|hiện\s*tại|nay|"
    r"(?:0?[1-9]|1[0-2])[/-](?:19|20)\d{2}|"
    r"(?:19|20)\d{2}[/-](?:0?[1-9]|1[0-2])|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(?:19|20)\d{2}|"
    r"(?:19|20)\d{2}"
    r")(?:\s|$|[.,;)])"
)

WORK_ROLE_LINE_RE = re.compile(
    r"(?i)\b(?:"
    r"manual\s+tester|automation\s+tester|software\s+(?:tester|engineer|developer)|"
    r"qa\s*(?:/|&|-)?\s*qc|qc\s*(?:/|&|-)?\s*qa|qa\s+engineer|qc\s+engineer|test\s+engineer|"
    r"backend\s+(?:developer|engineer)|frontend\s+(?:developer|engineer)|"
    r"full[- ]?stack\s+(?:developer|engineer)|mobile\s+(?:developer|engineer)|"
    r"web\s+developer|devops\s+engineer|data\s+(?:analyst|engineer|scientist)|"
    r"business\s+analyst|product\s+(?:manager|owner)|project\s+manager|scrum\s+master|"
    r"ui/?ux\s+designer|technical\s+lead|team\s+lead|"
    r"(?:software|qa|qc|test|testing|developer|engineering|backend|frontend|data|ai|ml|it)\s+intern(?:ship)?|"
    r"lập\s+trình\s+viên|kỹ\s+sư\s+phần\s+mềm|nhân\s+viên\s+kiểm\s+thử|chuyên\s+viên\s+kiểm\s+thử|"
    r"thực\s+tập\s+sinh"
    r")\b"
)


class PublicationDetector(EntityDetector):
    """Detect and de-identify scientific publications, research papers, manuscripts, patents, and DOIs.

    Redacts titles, authors, venues, DOIs, URLs, and event/date details at the anonymization stage,
    replacing each item with one of three canonical privacy-safe labels based solely on explicit status:
    - Published: "Có công bố khoa học"
    - Under review: "Có bản thảo đang xét duyệt"
    - Unclear / general research: "Có nghiên cứu khoa học"

    Does not infer academic domains from titles and avoids false positives on software/web publishing.
    """

    available = True

    SECTION_EXIT = re.compile(
        r"(?i)^(?:"
        r"main\s*responsibilities|responsibilities|nhiệm\s*vụ|trách\s*nhiệm|"
        r"project\s*description|mô\s*tả\s*dự\s*án|project(?:\s*name)?\s*[:：]|dự\s*án\s*[:：]|"
        r"team\s*size|quy\s*mô\s*nhóm|client\s*[:：]|customer\s*[:：]|khách\s*hàng\s*[:：]|"
        r"company\s*[:：]|employer\s*[:：]|công\s*ty\s*[:：]|"
        r"technologies(?:\s+used)?\s*[:：]|tech\s*stack\s*[:：]|công\s*nghệ(?:\s+sử\s+dụng)?\s*[:：]|"
        r"skills?\s*[:：]|kỹ\s*năng\s*[:：]|languages?\s*[:：]|ngoại\s*ngữ\s*[:：]|"
        r"certifications?\s*[:：]|chứng\s*chỉ\s*[:：]|education\s*[:：]|học\s*vấn\s*[:：]|"
        r"awards?\s*[:：]|giải\s*thưởng\s*[:：]"
        r")"
    )
    WORK_TASK_TERMS = re.compile(
        r"(?i)\b(?:"
        r"test\s*case|test\s*plan|bug\s*report|jira|postman|swagger|selenium|playwright|cypress|"
        r"stakeholder|main\s+responsibilities|agile\s+odc|odc-project|team\s*size|"
        r"sprint\s+planning|daily\s+standup|pull\s+request|code\s+review"
        r")\b"
    )
    SOFTWARE_PUBLISH_FALSE_POSITIVE = re.compile(
        r"(?i)(?:"
        r"\b(?:publish(?:ed|ing)?|release[ds]?|deploy(?:ed|ing)?)\s+(?:a\s+|an\s+|the\s+|our\s+|new\s+|mobile\s+|web\s+|android\s+|ios\s+|flutter\s+|react\s+)*"
        r"(?:app|apps|application|applications|mobile\s+app|website|web\s+app|site|landing\s+page|"
        r"package|packages|npm|pypi|nuget|sdk|library|plugin|extension|docker\s+image|container|"
        r"version|release|v\d+|api|apis|documentation|docs|blog|post|posts|content|campaign|"
        r"report|dashboard|power\s*bi|tableau|product|feature|service|event|events|message|messages|topic|queue)"
        r"|\b(?:google\s+play|play\s+store|app\s+store|ch\s+play|npm\s+registry|docker\s+hub|pub/?sub|publish[-/\s]subscribe)\b"
        r"|(?:xuất\s+bản|công\s+bố|phát\s+hành|đăng\s+tải)\s+(?:ứng\s+dụng|app|website|web|phần\s+mềm|gói|thư\s+viện|phiên\s+bản|sản\s+phẩm|báo\s+cáo|bài\s+viết|nội\s+dung|blog|fanpage)"
        r")"
    )
    DOI_PATTERN = re.compile(
        r"(?i)(?:\bhttps?://(?:dx\.)?doi\.org/|\bdoi\s*[:：]\s*)(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)"
    )
    ACADEMIC_URL_PATTERN = re.compile(
        r"(?i)\bhttps?://(?:www\.)?(?:"
        r"(?:dx\.)?doi\.org/10\.\d{4,9}/[^\s<>()]+|"
        r"arxiv\.org/(?:abs|pdf)/[^\s<>()]+|"
        r"ieeexplore\.ieee\.org/(?:document|abstract/document)/[^\s<>()]+|"
        r"dl\.acm\.org/doi/[^\s<>()]+|"
        r"link\.springer\.com/(?:article|chapter|book)/[^\s<>()]+|"
        r"(?:www\.)?sciencedirect\.com/science/article/[^\s<>()]+|"
        r"aclanthology\.org/[^\s<>()]+|"
        r"openreview\.net/forum[^\s<>()]+|"
        r"pubmed\.ncbi\.nlm\.nih\.gov/\d+[^\s<>()]*|"
        r"researchgate\.net/publication/[^\s<>()]+|"
        r"scholar\.google\.[a-z.]+/citations[^\s<>()]+|"
        r"orcid\.org/\d{4}-\d{4}-\d{4}-[\dX]{4}|"
        r"ssrn\.com/abstract[^\s<>()]+"
        r")"
    )
    PATENT_NO = re.compile(
        r"(?i)\b(?:patent\s*(?:no\.?|number|id)|số\s*bằng\s*sáng\s*chế)\s*[:：]?\s*([A-Za-z0-9\-_/]+)"
    )
    INLINE_PUB_LABEL = re.compile(
        r"""(?ix)
        ^\s*(?:[-*•·▪●▸➢]|\[?\d+[\]\).])?[ \t]*
        (?P<label>
            scientific\s+publication|research\s+publication|academic\s+publication|
            research\s+paper|research\s+article|journal\s+article|conference\s+paper|
            published\s+paper|paper|publication|patent|preprint|manuscript|
            bài\s+báo(?:\s+khoa\s+học)?|công\s+bố(?:\s+khoa\s+học)?|
            công\s+trình(?:\s+(?:nghiên\s+cứu|khoa\s+học))?|
            nghiên\s+cứu\s+khoa\s+học|bằng\s+sáng\s+chế|ấn\s+phẩm\s+khoa\s+học
        )
        [ \t]*[:：][ \t]*
        (?P<value>.+)$
        """
    )
    ITEM_MARKER = re.compile(r"^\s*(?:[-*•·▪●▸➢○]|\[?\d+[\]\).])[ \t]+")
    NUMBERED_ITEM_MARKER = re.compile(r"^\s*\[?\d+[\]\).][ \t]+")
    BULLET_ITEM_MARKER = re.compile(r"^\s*[-*•·▪●▸➢○][ \t]+")
    CONTINUATION_PREFIX = re.compile(
        r"(?i)^(?:"
        r"doi\s*[:：]|https?://|www\.|url\s*[:：]|link\s*[:：]|"
        r"published\b|accepted\b|submitted\b|under\s+(?:peer\s+)?review\b|in\s+review\b|"
        r"in\s+press\b|status\s*[:：]|trạng\s+thái\s*[:：]|track\s*[:：]|"
        r"authors?\s*[:：]|tác\s+giả\s*[:：]|co-?authors?\s*[:：]|đồng\s+tác\s+giả\s*[:：]|"
        r"\(?first\s+author\)?|\(?co-?author\)?|"
        r"role\s*[:：]|vai\s+trò\s*[:：]|venue\s*[:：]|journal\s*[:：]|conference\s*[:：]|"
        r"nơi\s+công\s+bố\s*[:：]|tạp\s+chí\s*[:：]|hội\s+nghị\s*[:：]|"
        r"the\s+\d+(?:st|nd|rd|th)?\s+international\s+conference\b|international\s+conference\b|"
        r"best\s+(?:oral\s+presentation|paper|poster|student|presentation)\s+award\b|"
        r"đã\s+(?:công\s+bố|xuất\s+bản|đăng|gửi)|đang\s+(?:gửi\s+)?(?:xét\s+duyệt|phản\s+biện)|"
        r"in\s+proceedings\b|proceedings\s+of\b|vol\.?\s*\d|volume\s+\d|pp\.?\s*\d|issn\b|isbn\b|"
        r"arxiv\b|preprint\b|kỷ\s+yếu\b"
        r")"
    )
    INLINE_PROSE_PUBLICATION_RE = re.compile(
        r"(?i)(?:"
        r"(?:,\s*)?\bwith\s+(?:one|two|three|four|five|\d+)\s+(?:international\s+|national\s+|peer[- ]reviewed\s+)?(?:conference|journal|research|scientific)\s+papers?\b[^.\r\n]*"
        r"|\b(?:a\s+|an\s+)?(?:first[- ]author\s+|co[- ]author\s+)?(?:research\s+|conference\s+|journal\s+)?paper\s+(?:accepted|published|submitted|under\s+review)\s+(?:at|in|to|by)\b[^.\r\n]*"
        r"|\b(?:published|accepted)\s+(?:at|in)\s+(?:ieee(?:\s+xplore)?|acm|springer|elsevier|scopus|neurips|icml|iclr|cvpr|acl|emnlp|aaai)\b[^.\r\n]*"
        r"|(?:bài\s+báo\s+(?:khoa\s+học\s+)?(?:đã\s+(?:được\s+)?(?:công\s+bố|chấp\s+nhận|đăng)|đang\s+(?:gửi\s+)?(?:xét\s+duyệt|phản\s+biện)))[^.\r\n]*"
        r")"
    )
    PUB_SECTION_AWARD_CUE_RE = re.compile(
        r"(?i)\b(?:best\s+(?:oral\s+presentation|paper|poster|student|presentation)\s+award|"
        r"(?:promising|potential|first|second|third|excellence|outstanding)\s+(?:award|prize))\b|"
        r"(?:giải\s+(?:nhất|nhì|ba|khuyến\s+khích|xuất\s+sắc|triển\s+vọng|tiềm\s+năng))"
    )
    FLEXIBLE_PUB_HEADING_RE = re.compile(
        r"^(?:selected|additional|key|notable|academic|scientific|research|peer reviewed|refereed|my|list of|cac)?\s*"
        r"(?:publications?|research papers?|academic papers?|published papers?|conference papers?|journal articles?|patents?|preprints?|manuscripts?|"
        r"cong bo(?: khoa hoc)?|bai bao(?: khoa hoc)?|nghien cuu khoa hoc|cong trinh(?: nghien cuu| khoa hoc| cong bo)?|an pham(?: khoa hoc)?|bang sang che)"
        r"(?:\s+(?:patents?|presentations?|talks?|research awards?|awards?|honors?|honours?|achievements?|giai thuong|thanh tich|bang sang che))*$"
    )
    FLEXIBLE_AWARD_EXIT_RE = re.compile(
        r"^(?:additional|selected|key|notable|academic|scientific|research|other|my|cac)?\s*"
        r"(?:awards?|honors?|honours?|prizes?|scholarships?|distinctions?|recognitions?|"
        r"(?:research|academic)\s+achievements?|giai thuong|hoc bong|danh hieu|khen thuong|"
        r"thanh tich\s+(?:nghien cuu|hoc tap))"
        r"(?:\s+(?:awards?|honors?|honours?|prizes?|scholarships?|achievements?|giai thuong|thanh tich|danh hieu|hoc bong))*$"
    )

    UNDER_REVIEW_RE = re.compile(
        r"(?i)(?:"
        r"\bunder\s+(?:peer\s+|blind\s+|double[- ]blind\s+)?review\b|"
        r"\bin\s+(?:peer\s+)?review\b|"
        r"\bunder\s+(?:major\s+|minor\s+)?revision\b|"
        r"\brevise\s+and\s+resubmit\b|"
        r"\bsubmitted(?:\s+(?:to|for|at|in))?\b|"
        r"\bin\s+submission\b|"
        r"\bawaiting\s+(?:review|decision|acceptance)\b|"
        r"\bpending\s+(?:review|acceptance)\b|"
        r"\bfor\s+(?:peer\s+)?review\b|"
        r"đang\s+(?:gửi\s+)?(?:xét\s+duyệt|phản\s+biện|bình\s+duyệt)|"
        r"gửi\s+(?:xét\s+duyệt|phản\s+biện)|"
        r"đã\s+gửi\s+(?:bài|xét\s+duyệt|đăng|tạp\s+chí|hội\s+nghị)|"
        r"chờ\s+(?:xét\s+duyệt|phản\s+biện|duyệt)|"
        r"đang\s+chờ\s+(?:xét\s+duyệt|phản\s+biện|duyệt)|"
        r"bản\s+thảo\s+đang\s+(?:gửi\s+)?(?:xét\s+duyệt|phản\s+biện)|"
        r"đang\s+chỉnh\s+sửa\s+theo\s+phản\s+biện"
        r")"
    )
    UNCLEAR_DRAFT_RE = re.compile(
        r"(?i)(?:"
        r"\bpreprint\b|\bworking\s+paper\b|\bunpublished\b|\bin\s+preparation\b|"
        r"\bmanuscript\s+in\s+preparation\b|\bdraft\b|\barxiv\b|"
        r"chưa\s+(?:công\s+bố|xuất\s+bản|đăng)|đang\s+(?:thực\s+hiện|viết|hoàn\s+thiện)"
        r")"
    )
    PUBLISHED_EXPLICIT_RE = re.compile(
        r"(?i)(?:"
        r"\bpublished(?:\s+(?:in|at|by|on))?\b|"
        r"\baccepted(?:\s+(?:without\s+revision|at|in|for|by|to))?\b|"
        r"\bin\s+press\b|\bappears?\s+in\b|\bappeared\s+in\b|"
        r"\bproceedings\s+of\b|\bgranted\b|"
        r"đã\s+(?:được\s+)?(?:công\s+bố|xuất\s+bản|đăng(?:\s+tải)?|chấp\s+nhận(?:\s+đăng)?)|"
        r"được\s+(?:công\s+bố|xuất\s+bản|đăng|chấp\s+nhận(?:\s+đăng)?)|"
        r"đăng\s+(?:trên|tại)\s+(?:tạp\s+chí|kỷ\s+yếu|hội\s+nghị|hội\s+thảo)|"
        r"kỷ\s+yếu\s+hội\s+(?:nghị|thảo)|đã\s+cấp\s+bằng"
        r")"
    )
    PUBLISHED_BIBLIO_RE = re.compile(
        r"(?i)(?:"
        r"\b(?:https?://(?:dx\.)?doi\.org/|doi\s*[:：]\s*)10\.\d{4,9}/|"
        r"\b(?:issn|isbn)\s*[:：]?\s*[0-9X\-]{8,}|"
        r"\bvol(?:ume)?\.?\s*\d+\b|"
        r"\bpp\.?\s*\d+\s*[-–—]\s*\d+\b|"
        r"tập\s*\d+\s*,?\s*số\s*\d+"
        r")"
    )
    PUBLISHED_VENUE_RE = re.compile(
        r"(?i)\b(?:"
        r"ieee(?:\s+(?:xplore|access|transactions|international|conference|symposium|icassp|cvpr|iccv|icra|infocom|globecom|icc))?|"
        r"acm(?:\s+(?:transactions|sigir|sigmod|chi|kdd|multimedia))?|"
        r"springer|elsevier|wiley|mdpi|lncs|nature|science|scopus|scie|ssci|isi|"
        r"q[1-4]\s*(?:journal|tạp\s*chí)|"
        r"neurips|icml|iclr|cvpr|iccv|eccv|acl|emnlp|naacl|aaai|ijcai|kdd|sigir|www|icse|fse|ase|"
        r"journal\s+of\b|transactions\s+on\b|international\s+conference\s+on\b|symposium\s+on\b|"
        r"tạp\s+chí\s+khoa\s+học|tạp\s+chí\s+công\s+nghệ|hội\s+nghị\s+khoa\s+học"
        r")\b"
    )
    YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")

    @classmethod
    def is_publication_heading(cls, line: str) -> bool:
        stripped = line.strip()
        if not stripped or len(stripped.split()) > 8 or "." in stripped or ";" in stripped:
            return False
        norm = _normalize_heading(stripped)
        if not norm:
            return False
        return norm in PUBLICATION_HEADING_ALIASES or bool(cls.FLEXIBLE_PUB_HEADING_RE.fullmatch(norm))

    @classmethod
    def is_other_section_heading(cls, line: str) -> bool:
        stripped = line.strip()
        if not stripped or len(stripped.split()) > 8 or "." in stripped or ";" in stripped:
            return False
        norm = _normalize_heading(stripped)
        if not norm or cls.is_publication_heading(stripped):
            return False
        return norm in OTHER_SECTION_HEADING_ALIASES or bool(cls.FLEXIBLE_AWARD_EXIT_RE.fullmatch(norm))

    @classmethod
    def classify_status_label(cls, text: str) -> str:
        """Deterministically map publication content to one of the three safe Vietnamese labels.

        Does not infer domain/field and never asserts published status when unclear.
        """
        if cls.UNDER_REVIEW_RE.search(text):
            return SAFE_PUBLICATION_UNDER_REVIEW
        has_explicit_published = bool(
            cls.PUBLISHED_EXPLICIT_RE.search(text)
            or cls.PUBLISHED_BIBLIO_RE.search(text)
            or cls.PATENT_NO.search(text)
        )
        if has_explicit_published:
            return SAFE_PUBLICATION_PUBLISHED
        if cls.UNCLEAR_DRAFT_RE.search(text):
            return SAFE_PUBLICATION_RESEARCH
        if cls.PUBLISHED_VENUE_RE.search(text) and cls.YEAR_RE.search(text):
            return SAFE_PUBLICATION_PUBLISHED
        return SAFE_PUBLICATION_RESEARCH

    @staticmethod
    def classify_topic(text: str) -> str | None:
        """Keep one controlled professional description, never a searchable title."""
        folded = _fold_text(text)
        if re.search(r"\b(?:cv|resume|curriculum vitae|tuyen dung|recruitment|hiring|job matching|candidate screening)\b", folded):
            return "xử lý CV và tuyển dụng"
        if re.search(r"\b(?:anonymization|anonymisation|de identification|privacy preserving|data privacy|bao ve du lieu|an danh|khu nhan dang)\b", folded):
            return "bảo vệ dữ liệu"
        if re.search(r"\b(?:document layout|document processing|document analysis|ocr|optical character recognition|pdf extraction|bo cuc tai lieu|xu ly tai lieu)\b", folded):
            return "xử lý tài liệu và OCR"
        if re.search(r"\b(?:cybersecurity|cyber security|information security|an toan thong tin|bao mat|cryptography)\b", folded):
            return "an toàn thông tin"
        if re.search(r"\b(?:software testing|test automation|kiem thu phan mem|kiem thu tu dong)\b", folded):
            return "kiểm thử phần mềm"
        if re.search(r"\b(?:database|sql query|co so du lieu|data storage)\b", folded):
            return "cơ sở dữ liệu"
        if re.search(r"\b(?:networking|computer networks|distributed systems|mang may tinh|he thong phan tan)\b", folded):
            return "mạng và hệ thống"
        if re.search(r"\b(?:software engineering|software architecture|software development|ky thuat phan mem|phat trien phan mem)\b", folded):
            return "phát triển phần mềm"
        if re.search(r"\b(?:deep learning|machine learning|neural network|large language model|reinforcement learning|hoc may|hoc sau)\b", folded):
            return "mô hình học máy"
        if re.search(r"\b(?:data science|data mining|data analytics|synthetic data|khoa hoc du lieu|phan tich du lieu)\b", folded):
            return "phân tích dữ liệu"
        if re.search(r"\b(?:artificial intelligence|machine learning|deep learning|data science|tri tue nhan tao|khoa hoc du lieu|synthetic data)\b", folded):
            return "AI và dữ liệu"
        return None

    @staticmethod
    def _lines(text: str) -> list[tuple[int, int, str]]:
        offset = 0
        result: list[tuple[int, int, str]] = []
        for raw in text.splitlines(keepends=True):
            line = raw.rstrip("\r\n")
            result.append((offset, offset + len(line), line))
            offset += len(raw)
        return result

    @staticmethod
    def _block_meta_for_offset(
        offset: int,
        text_ranges: list[tuple[ExtractedBlock, int, int]] | None,
    ) -> tuple[int, int, str] | None:
        if not text_ranges:
            return None
        for block, start, end in text_ranges:
            if start <= offset < end:
                return (block.page, block.layout_band, block.layout_column)
        return None

    @staticmethod
    def _layout_exited(
        section_meta: tuple[int, int, str] | None,
        current_meta: tuple[int, int, str] | None,
    ) -> bool:
        if section_meta is None or current_meta is None:
            return False
        s_page, _s_band, s_col = section_meta
        c_page, _c_band, c_col = current_meta
        # Moving to a different column on the same page always ends the section.
        if c_page == s_page and s_col != c_col:
            return True
        # Moving across pages is allowed only when staying in the same column or single-column flow.
        if c_page > s_page and c_col != s_col and c_col != "single":
            return True
        return False

    @classmethod
    def _looks_like_work_transition(cls, lines: list[tuple[int, int, str]], idx: int) -> bool:
        """Detect unheaded transitions from an achievement section directly into work experience."""
        _, _, cur = lines[idx]
        trimmed = cur.strip()
        if cls.SECTION_EXIT.match(trimmed) or cls.WORK_TASK_TERMS.search(trimmed):
            return True
        lookahead = [lines[j][2].strip() for j in range(idx, min(idx + 3, len(lines))) if lines[j][2].strip()]
        has_role = any(WORK_ROLE_LINE_RE.search(ln) for ln in lookahead[:2])
        has_date = any(WORK_DATE_RANGE_RE.search(ln) for ln in lookahead)
        if has_role and has_date:
            return True
        if WORK_ROLE_LINE_RE.fullmatch(trimmed) and len(lookahead) >= 2 and WORK_DATE_RANGE_RE.search(lookahead[1]):
            return True
        return False

    @classmethod
    def _group_section_items(
        cls,
        section_lines: list[tuple[int, int, str]],
    ) -> list[tuple[int, int, str]]:
        """Group multi-line publication entries so one paper yields one status classification."""
        has_numbered = any(cls.NUMBERED_ITEM_MARKER.match(line) for _, _, line in section_lines if line.strip())
        groups: list[list[tuple[int, int, str]]] = []
        for start, end, line in section_lines:
            trimmed = line.strip()
            if not trimmed:
                if not has_numbered and groups and groups[-1]:
                    groups.append([])
                continue
            if _is_empty_or_none_content(trimmed):
                continue
            starts_numbered = bool(cls.NUMBERED_ITEM_MARKER.match(line))
            starts_bullet = bool(cls.BULLET_ITEM_MARKER.match(line))
            clean_after_bullet = cls.BULLET_ITEM_MARKER.sub("", line).strip()
            is_cont = bool(
                cls.CONTINUATION_PREFIX.match(trimmed)
                or (starts_bullet and cls.CONTINUATION_PREFIX.match(clean_after_bullet))
            )
            if not groups or not groups[-1]:
                if not groups:
                    groups.append([])
                groups[-1].append((start, end, line))
            elif starts_numbered:
                groups.append([(start, end, line)])
            elif has_numbered:
                # Sub-bullets and wrapped lines under [1], [2], ... belong to the active numbered paper.
                groups[-1].append((start, end, line))
            elif starts_bullet and not is_cont:
                groups.append([(start, end, line)])
            elif is_cont:
                groups[-1].append((start, end, line))
            else:
                prev_text = " ".join(item[2].strip() for item in groups[-1])
                prev_complete = bool(
                    cls.DOI_PATTERN.search(prev_text)
                    or cls.UNDER_REVIEW_RE.search(prev_text)
                    or (cls.YEAR_RE.search(prev_text) and len(prev_text) >= 40)
                )
                if prev_complete and not line.startswith(("  ", "\t")):
                    groups.append([(start, end, line)])
                else:
                    groups[-1].append((start, end, line))

        result: list[tuple[int, int, str]] = []
        for group in groups:
            if not group:
                continue
            g_start = group[0][0]
            g_end = group[-1][1]
            g_text = "\n".join(item[2].strip() for item in group if item[2].strip())
            if g_text and not _is_empty_or_none_content(g_text):
                result.append((g_start, g_end, g_text))
        return result

    def detect_ranges(
        self,
        text: str,
        text_ranges: list[tuple[ExtractedBlock, int, int]] | None = None,
    ) -> list[Detection]:
        lines = self._lines(text)
        findings: list[Detection] = []
        covered_spans: list[tuple[int, int]] = []
        emitted_labels: set[str] = set()

        def is_covered(start: int, end: int) -> bool:
            return any(c_start <= start and end <= c_end for c_start, c_end in covered_spans)

        def add_pub(start: int, end: int, confidence: float, source: str, raw_content: str) -> None:
            if start >= end or is_covered(start, end):
                return
            if _is_empty_or_none_content(raw_content):
                return
            label = self.classify_status_label(raw_content)
            topic = self.classify_topic(raw_content)
            if topic:
                label = f"{label} về {topic}"
            replacement = "" if label in emitted_labels else label
            emitted_labels.add(label)
            covered_spans.append((start, end))
            findings.append(
                Detection(
                    start=start,
                    end=end,
                    entity_type="PUBLICATION",
                    confidence=confidence,
                    source=source,
                    replacement=replacement,
                )
            )

        # 1. Section-level scan (layout-aware when text_ranges is provided)
        idx = 0
        while idx < len(lines):
            start, end, line = lines[idx]
            trimmed = line.strip()
            if trimmed and self.is_publication_heading(trimmed):
                section_meta = self._block_meta_for_offset(start, text_ranges)
                idx += 1
                section_body: list[tuple[int, int, str]] = []
                while idx < len(lines):
                    b_start, b_end, b_line = lines[idx]
                    b_trim = b_line.strip()
                    if not b_trim:
                        section_body.append((b_start, b_end, b_line))
                        idx += 1
                        continue
                    cur_meta = self._block_meta_for_offset(b_start, text_ranges)
                    if self._layout_exited(section_meta, cur_meta):
                        break
                    if self.is_publication_heading(b_trim) or self.is_other_section_heading(b_trim):
                        break
                    if self._looks_like_work_transition(lines, idx):
                        break
                    section_body.append((b_start, b_end, b_line))
                    idx += 1

                for item_start, item_end, item_text in self._group_section_items(section_body):
                    if self.SOFTWARE_PUBLISH_FALSE_POSITIVE.search(item_text) and not (
                        self.DOI_PATTERN.search(item_text)
                        or self.ACADEMIC_URL_PATTERN.search(item_text)
                        or self.PUBLISHED_VENUE_RE.search(item_text)
                    ):
                        continue
                    # If an item in a Publications / Publications & Research Awards section also
                    # contains an award sub-line (e.g. Best Oral Presentation Award), split off
                    # that line as an AWARD detection so both safe labels are emitted cleanly.
                    award_split_done = False
                    if self.PUB_SECTION_AWARD_CUE_RE.search(item_text):
                        sub_lines = [
                            (ls, le, lt) for ls, le, lt in section_body
                            if ls >= item_start and le <= item_end and lt.strip()
                        ]
                        award_indices = {i for i, (_, _, lt) in enumerate(sub_lines) if self.PUB_SECTION_AWARD_CUE_RE.search(lt)}
                        if award_indices and len(award_indices) < len(sub_lines):
                            award_split_done = True
                            # Emit contiguous publication runs and award lines without overlapping spans.
                            pub_run_start: int | None = None
                            pub_run_end: int | None = None
                            for i, (ls, le, lt) in enumerate(sub_lines):
                                if i in award_indices:
                                    if pub_run_start is not None and pub_run_end is not None:
                                        add_pub(pub_run_start, pub_run_end, 0.96, "publication_section", item_text)
                                        pub_run_start = pub_run_end = None
                                    if not is_covered(ls, le):
                                        covered_spans.append((ls, le))
                                        findings.append(
                                            Detection(
                                                start=ls,
                                                end=le,
                                                entity_type="AWARD",
                                                confidence=0.95,
                                                source="publication_section_award",
                                                replacement="Có giải thưởng",
                                            )
                                        )
                                else:
                                    if pub_run_start is None:
                                        pub_run_start = ls
                                    pub_run_end = le
                            if pub_run_start is not None and pub_run_end is not None:
                                add_pub(pub_run_start, pub_run_end, 0.96, "publication_section", item_text)
                    if not award_split_done:
                        add_pub(item_start, item_end, 0.96, "publication_section", item_text)
                continue
            idx += 1

        # 2. Inline labeled publications and explicit prose conference/journal mentions outside sections
        for start, end, line in lines:
            if is_covered(start, end):
                continue
            trimmed = line.strip()
            if not trimmed:
                continue
            match = self.INLINE_PUB_LABEL.match(line)
            if match:
                val = match.group("value").strip()
                if _is_empty_or_none_content(val):
                    continue
                if self.SOFTWARE_PUBLISH_FALSE_POSITIVE.search(trimmed) and not (
                    self.DOI_PATTERN.search(trimmed) or self.ACADEMIC_URL_PATTERN.search(trimmed)
                ):
                    continue
                add_pub(start, end, 0.94, "publication_inline_label", trimmed)
                continue
        for match in self.INLINE_PROSE_PUBLICATION_RE.finditer(text):
            m_start, m_end = match.start(), match.end()
            val = match.group().strip()
            if not val or is_covered(m_start, m_end):
                continue
            if self.SOFTWARE_PUBLISH_FALSE_POSITIVE.search(val):
                continue
            # Also capture wrapped continuation until the end of the sentence ('.') if it spans a newline.
            sent_end = text.find(".", m_end)
            if sent_end != -1 and sent_end - m_end <= 240 and "\n\n" not in text[m_end:sent_end]:
                m_end = sent_end
                val = text[m_start:m_end].strip()
            add_pub(m_start, m_end, 0.93, "publication_prose_mention", val)

        # 3. Direct DOIs, academic publication URLs, and patent numbers anywhere outside covered spans
        for pattern, src, conf in (
            (self.DOI_PATTERN, "publication_doi", 0.96),
            (self.ACADEMIC_URL_PATTERN, "publication_academic_url", 0.95),
            (self.PATENT_NO, "patent_number", 0.93),
        ):
            for match in pattern.finditer(text):
                if is_covered(match.start(), match.end()):
                    continue
                # Expand to the surrounding line if it is a standalone citation/DOI line
                line_start = text.rfind("\n", 0, match.start()) + 1
                line_end = text.find("\n", match.end())
                if line_end == -1:
                    line_end = len(text)
                line_text = text[line_start:line_end].strip()
                if not self.WORK_TASK_TERMS.search(line_text) and not self.SOFTWARE_PUBLISH_FALSE_POSITIVE.search(line_text):
                    add_pub(line_start, line_end, conf, src, line_text)
                else:
                    add_pub(match.start(), match.end(), conf, src, match.group())

        return findings

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        return self.detect_ranges(text, None)
