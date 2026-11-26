from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection, ExtractedBlock


class HeaderContactDetector(EntityDetector):
    """Medium-confidence PII around contact icons at the top of a CV.

    It intentionally does not scan free prose. Findings are still review-required unless
    all independent quality gates pass.
    """

    available = True
    # Font Awesome location markers vary by CV template.  U+F124 is
    # ``location-arrow``; visually it can look like a paper plane.
    LOCATION_ICONS = {"📍", "", "", "\uf041", "\uf3c5", "\uf124", "🏠", "🏡", "📌", "🚩", "🗺️"}
    CALENDAR_ICONS = {"📅", "", "\uf133", "\uf073"}
    CONTACT_ICONS = LOCATION_ICONS | CALENDAR_ICONS | {"👤", "", "\uf007", "📞", "", "\uf095", "✉", "📧", "", "\uf0e0"}
    GENDER = re.compile(
        r"^(?:male|female|other|non-binary|nam|nữ|khác|khong\s*xac\s*dinh|không\s*xác\s*định|"
        r"khong\s*muon\s*tiet\s*lo|không\s*muốn\s*tiết\s*lộ)$",
        re.I,
    )
    GENDER_WORD = re.compile(
        r"(?<![A-Za-zÀ-ỹĐđ])(male|female|other|non-binary|nam|nữ|khác|khong\s*xac\s*dinh|"
        r"không\s*xác\s*định|khong\s*muon\s*tiet\s*lo|không\s*muốn\s*tiết\s*lộ)(?![A-Za-zÀ-ỹĐđ])",
        re.I,
    )
    DATE = re.compile(
        r"(?ix)^(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,5}|"
        r"\d{1,2}(?:st|nd|rd|th)?\s*(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*,?\s*\d{4}|"
        r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*\d{1,2}(?:st|nd|rd|th)?\s*,?\s*\d{4})$"
    )
    DATE_SEARCH = re.compile(
        r"(?ix)\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,5}|"
        r"\d{1,2}(?:st|nd|rd|th)?\s*(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*,?\s*\d{4}|"
        r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*\d{1,2}(?:st|nd|rd|th)?\s*,?\s*\d{4})\b"
    )
    ROLE = re.compile(
        r"\b(?:"
        r"tester|engineer|developer|designer|manager|analyst|intern|quality\s*control|qa|qc|"
        r"architect|specialist|consultant|lead|director|head|scientist|programmer|administrator|"
        r"manual|automation|automated|software|frontend|front-end|backend|back-end|fullstack|full-stack|"
        r"mobile|devops|ui/?ux|"
        r"(?:cloud|security|embedded|system|web|data|ai|ml|iot)\s+(?:engineer|developer|architect|specialist|analyst|lead|intern|administrator|tester)|"
        r"kỹ\s*sư|lập\s*trình\s*viên|chuyên\s*viên|trưởng\s*nhóm|quản\s*lý|thực\s*tập\s*sinh"
        r")\b",
        re.I,
    )
    NAME_LINE = re.compile(r"^[A-Za-zÀ-ỹĐđ'’.-]+(?:\s+[A-Za-zÀ-ỹĐđ'’.-]+){0,4}$")
    SECTION_HEADING = re.compile(
        r"^(?:"
        r"(?:professional\s+|executive\s+|career\s+|personal\s+)?(?:summary|profile|objective|overview|statement|bio)|"
        r"(?:professional\s+|work\s+|employment\s+|career\s+|relevant\s+)?experience|"
        r"(?:work|employment|career)\s+history|"
        r"(?:academic\s+|educational\s+)?(?:background|education|qualifications)|"
        r"education\s*(?:&|and)\s*training|"
        r"(?:technical\s+|core\s+|key\s+|professional\s+)?skills?(?:\s*(?:&|and)\s*(?:competencies|abilities|expertise|tools))?|"
        r"core\s+competencies|areas\s+of\s+expertise|"
        r"(?:personal\s+|key\s+|selected\s+|academic\s+|technical\s+|featured\s+|notable\s+|typical\s+|main\s+|side\s+)?(?:testing\s+)?projects?|"
        r"certifications?|certificates?|licenses?|"
        r"honors?(?:\s*(?:&|and)\s*awards?)?|awards?|achievements?|publications?|references?|activities|interests?|"
        r"mục\s+tiêu(?:\s+(?:nghề\s+nghiệp|công\s+việc))?|định\s+hướng\s+nghề\s+nghiệp|"
        r"tóm\s+tắt(?:\s+(?:bản\s+thân|chuyên\s+môn|tiểu\s+sử))?|giới\s+thiệu(?:\s+bản\s+thân)?|"
        r"thông\s+tin\s+(?:cá\s+nhân|liên\s+hệ)|"
        r"học\s+vấn|trình\s+độ\s+học\s+vấn|quá\s+trình\s+học\s+tập|bằng\s+cấp|"
        r"kinh\s+nghiệm(?:\s+(?:làm\s+việc|chuyên\s+môn|thực\s+tế))?|quá\s+trình\s*(?:làm\s+việc|công\s+tác)|lịch\s+sử\s+làm\s+việc|"
        r"kỹ\s+năng(?:\s+(?:chuyên\s+môn|kỹ\s+thuật|nghề\s+nghiệp|chính))?|dự\s+án(?:\s+(?:tiêu\s+biểu|nổi\s+bật|cá\s+nhân))?|"
        r"chứng\s+chỉ|giải\s+thưởng|thành\s+tích|hoạt\s+động"
        r")$",
        re.I,
    )
    CONTACT_FIELD_LABEL = re.compile(
        r"^(?:"
        r"họ\s*(?:và\s*)?tên|full\s*name|name|"
        r"ngày\s*(?:tháng\s*)?(?:năm\s*)?sinh|năm\s*sinh|date\s*of\s*birth|birth\s*date|dob|"
        r"giới\s*tính|gender|sex|"
        r"(?:số\s*)?điện\s*thoại|sđt|sdt|phone|telephone|tel|mobile|"
        r"e-?mail|thư\s*(?:điện\s*)?tử|"
        r"địa\s*chỉ|address|location|nơi\s*ở|residential\s*address|"
        r"quê\s*quán|nguyên\s*quán|hometown|nơi\s*sinh|place\s*of\s*birth|tạm\s*trú|thường\s*trú|"
        r"tình\s*trạng\s*hôn\s*nhân|hôn\s*nhân|marital\s*status|"
        r"website|portfolio|linkedin|github|gitlab|facebook|fb|instagram|tiktok|telegram|zalo|twitter|x|skype|"
        r"cccd|cmnd|căn\s*cước(?:\s*công\s*dân)?|citizen\s*id|national\s*id|passport"
        r")$",
        re.I,
    )
    PROJECT_METADATA_LABEL = re.compile(
        r"^(?:"
        r"team\s*size|my\s*position|my\s*responsibilities|responsibilities|team\s*members|"
        r"project\s*name|client\s*name|company\s*name|project\s*description|description|quy\s*mô\s*nhóm|"
        r"vai\s*trò|vị\s*trí|trách\s*nhiệm|mô\s*tả\s*dự\s*án"
        r")$",
        re.I,
    )
    COMMON_TECH_WORDS = re.compile(
        r"\b(?:python|java|c\+\+|javascript|typescript|react|vue|angular|node|docker|kubernetes|aws|azure|"
        r"sql|nosql|postman|selenium|git|html|css|linux|agile|scrum|ci/cd|devops|rest|api|jira)\b",
        re.I,
    )
    COMMON_SURNAMES = {
        "nguyen", "nguyễn", "tran", "trần", "le", "lê", "pham", "phạm",
        "hoang", "hoàng", "huynh", "huỳnh", "phan", "vu", "vũ", "vo", "võ",
        "dang", "đặng", "bui", "bùi", "do", "đỗ", "ho", "hồ", "ngo", "ngô",
        "duong", "dương", "ly", "lý", "dao", "đào", "doan", "đoàn", "vuong", "vương",
        "trinh", "trịnh", "truong", "trương", "dinh", "đinh", "lam", "lâm",
        "phung", "phùng", "mai", "to", "tô", "ha", "hà", "ta", "tạ",
        "luong", "lương", "cao", "chau", "châu", "thai", "thái", "la", "trieu", "triệu",
        "smith", "johnson", "williams", "brown", "jones", "garcia", "miller", "davis",
        "rodriguez", "martinez", "hernandez", "lopez", "gonzalez", "wilson", "anderson",
        "thomas", "taylor", "moore", "jackson", "martin", "lee", "perez", "thompson",
        "white", "harris", "sanchez", "clark", "ramirez", "lewis", "robinson", "walker",
        "young", "allen", "king", "wright", "scott", "torres", "hill", "flores", "green",
        "adams", "nelson", "baker", "hall", "rivera", "campbell", "mitchell", "carter",
        "roberts", "john", "david", "michael", "james", "robert", "mary", "alex", "daniel",
    }
    ADDRESS_PART = re.compile(r"^[A-Za-zÀ-ỹĐđ0-9'’./ -]{2,}$")
    # All 63 Vietnamese provinces, centrally-governed cities, major urban districts, and major provincial cities
    PROVINCE_NAMES = (
        r"(?:tp\.?\s*)?(?:hồ\s*chí\s*minh|ho\s*chi\s*minh|hochiminh|to\s*chi\s*minh|ho\s*ti\s*minh)(?:\s*city)?|tp\.?\s*hcm|tphcm|hcmc?(?:\s*city)?(?:\s*campus)?|sài\s*gòn|sai\s*gon|"
        r"hà\s*nội|ha\s*noi|hanoi|đà\s*nẵng|da\s*nang|danang|hải\s*phòng|hai\s*phong|haiphong|cần\s*thơ|can\s*tho|cantho|"
        r"(?:thành\s*phố\s*)?(?:thủ\s*đức|thu\s*duc)(?:\s*city)?|tân\s*bình|tan\s*binh|bình\s*thạnh|binh\s*thanh|gò\s*vấp|go\s*vap|bình\s*tân|binh\s*tan|phú\s*nhuận|phu\s*nhuan|tân\s*phú|tan\s*phu|"
        r"cầu\s*giấy|cau\s*giay|đống\s*đa|dong\s*da|ba\s*đình|ba\s*dinh|thanh\s*xuân|thanh\s*xuan|nam\s*từ\s*liêm|nam\s*tu\s*liem|bắc\s*từ\s*liêm|bac\s*tu\s*liem|hoàn\s*kiếm|hoan\s*kiem|hà\s*đông|ha\s*dong|"
        r"an\s*giang|bà\s*rịa(?:\s*-\s*vũng\s*tàu)?|ba\s*ria(?:\s*-\s*vung\s*tau)?|vũng\s*tàu|vung\s*tau|"
        r"bắc\s*giang|bac\s*giang|bắc\s*kạn|bac\s*kan|bạc\s*liêu|bac\s*lieu|bắc\s*ninh|bac\s*ninh|"
        r"bến\s*tre|ben\s*tre|bình\s*định|binh\s*dinh|bình\s*dương|binh\s*duong|bình\s*phước|binh\s*phuoc|"
        r"bình\s*thuận|binh\s*thuan|cà\s*mau|ca\s*mau|cao\s*bằng|cao\s*bang|đắk\s*lắk|dak\s*lak|đắc\s*lắc|dac\s*lac|"
        r"đắk\s*nông|dak\s*nong|điện\s*biên|dien\s*bien|đồng\s*nai|dong\s*nai|đồng\s*tháp|dong\s*thap|"
        r"gia\s*lai|hà\s*giang|ha\s*giang|hà\s*nam|ha\s*nam|hà\s*tĩnh|ha\s*tinh|hải\s*dương|hai\s*duong|"
        r"hậu\s*giang|hau\s*giang|hòa\s*bình|hoa\s*binh|hưng\s*yên|hung\s*yen|khánh\s*hòa|khanh\s*hoa|nha\s*trang|"
        r"kiên\s*giang|kien\s*giang|kon\s*tum|lai\s*châu|lai\s*chau|lâm\s*đồng|lam\s*dong|đà\s*lạt|da\s*lat|"
        r"lạng\s*sơn|lang\s*son|lào\s*cai|lao\s*cai|long\s*an|nam\s*định|nam\s*dinh|nghệ\s*an|nghe\s*an|vinh|"
        r"ninh\s*bình|ninh\s*binh|ninh\s*thuận|ninh\s*thuan|phú\s*thọ|phu\s*tho|phú\s*yên|phu\s*yen|"
        r"quảng\s*bình|quang\s*binh|quảng\s*nam|quang\s*nam|quảng\s*ngãi|quang\s*ngai|quảng\s*ninh|quang\s*ninh|"
        r"quảng\s*trị|quang\s*tri|sóc\s*trăng|soc\s*trang|sơn\s*la|son\s*la|tây\s*ninh|tay\s*ninh|"
        r"thái\s*bình|thai\s*binh|thái\s*nguyên|thai\s*nguyen|thanh\s*hóa|thanh\s*hoa|"
        r"thừa\s*thiên\s*huế|thua\s*thien\s*hue|huế|hue|tiền\s*giang|tien\s*giang|trà\s*vinh|tra\s*vinh|"
        r"tuyên\s*quang|tuyen\s*quang|vĩnh\s*long|vinh\s*long|vĩnh\s*phúc|vinh\s*phuc|yên\s*bái|yen\s*bai"
    )
    HEADER_CITY = re.compile(
        rf"^(?:{PROVINCE_NAMES})(?:\s*,?\s*(?:việt\s*nam|viet\s*nam|vietnam))?$",
        re.I,
    )
    CITY_SEARCH = re.compile(
        rf"(?<![-_])\b(?:{PROVINCE_NAMES})(?:\s*[,-]?\s*(?:việt\s*nam|viet\s*nam|vietnam))?\b(?![-_][A-Za-z0-9])",
        re.I,
    )
    CONTACT_SECTION_HEADING = re.compile(
        r"^(?:"
        r"contact(?:\s+(?:info|information|details|me))?|"
        r"thông\s+tin\s+liên\s+hệ|liên\s+hệ|"
        r"personal\s+info(?:rmation)?|thông\s+tin\s+cá\s+nhân"
        r")$",
        re.I,
    )
    ADDRESS_INDICATOR = re.compile(
        r"\b(?:quận|huyện|thị\s*xã|thành\s*phố|tp\.?|tỉnh|phường|xã|district|ward|city|province|đường|street)\b",
        re.I,
    )
    KNOWN_CITIES = re.compile(
        rf"(?<![-_])\b(?:{PROVINCE_NAMES})\b(?![-_][A-Za-z0-9])",
        re.I,
    )
    INTERNATIONAL_CITIES = (
        r"singapore|tokyo|london|paris|berlin|sydney|melbourne|toronto|vancouver|seoul|"
        r"bangkok|kuala\s*lumpur|jakarta|manila|taipei|hong\s*kong|dublin|amsterdam|"
        r"new\s*york(?:\s*city)?|san\s*francisco|los\s*angeles|seattle|austin|boston|chicago|"
        r"dubai|beijing|shanghai|shenzhen|auckland|zurich|munich|frankfurt|stockholm"
    )
    COUNTRIES = (
        r"vietnam|viet\s*nam|việt\s*nam|united\s*states(?:\s*of\s*america)?|usa|u\.s\.a?|us|"
        r"united\s*kingdom|uk|u\.k\.|australia|canada|japan|germany|france|south\s*korea|korea|"
        r"thailand|malaysia|indonesia|philippines|taiwan|singapore|netherlands|ireland|"
        r"new\s*zealand|switzerland|sweden|china|india"
    )
    GLOBAL_LOCATION_SEARCH = re.compile(
        rf"""(?ix)
        \b(?:{INTERNATIONAL_CITIES})(?:\s*[,-]\s*(?:[A-Z]{{2}}\b|{COUNTRIES}))?\b
        |
        \b[A-Z][a-zA-Z\s]{{2,25}},\s*(?:{COUNTRIES})\b
        """,
        re.I,
    )
    LABEL_ADDRESS_PATTERN = re.compile(
        r"""(?ix)
        (?:^|(?<=[|•·\t;,]))\s*
        (?P<label>địa\s*chỉ|dia\s*chi|address|location|quê\s*quán|que\s*quan|nguyên\s*quán|hometown|nơi\s*ở|residential\s*address|based\s+in)\s*[:\-]\s*
        (?P<value>[^\r\n|•·;]+)
        """
    )
    FULL_VIETNAMESE_ADDRESS = re.compile(
        r"""(?ix)
        \b(?:
            (?:số\s*\d+[a-z]?|no\.?\s*\d+|thôn\s+[^,]+|xóm\s+[^,]+|khu\s+phố\s+[^,]+|tổ\s+\d+|alley\s+\d+|ngõ\s+\d+|hẻm\s+\d+)
            [ \t]*,?[ \t]*
        )?
        (?:(?:đường|street|phố|st\.?|road|rd\.?|avenue|ave\.?)\s+[A-Za-zÀ-ỹĐđ0-9\s'’.-]+)
        (?:[ \t]*,?[ \t]*(?:phường|ward|xã|thị\s*trấn|p\.?)\s+[A-Za-zÀ-ỹĐđ0-9\s'’.-]+)?
        (?:[ \t]*,?[ \t]*(?:quận|district|huyện|thị\s*xã|q\.?|dist\.?)\s+[A-Za-zÀ-ỹĐđ0-9\s'’.-]+)?
        (?:[ \t]*,?[ \t]*(?:thành\s*phố|tp\.?|tỉnh|city|province)\s+[A-Za-zÀ-ỹĐđ0-9\s'’.-]+)?
        (?:[ \t]*,?[ \t]*(?:việt\s*nam|viet\s*nam|vietnam))?
        """
    )
    ADDRESS_CONTINUATION = re.compile(
        r"""(?ix)
        ^[ \t]*(?:,|-)?[ \t]*
        (?:quận|district|huyện|phường|ward|xã|thành\s*phố|tp\.?|tỉnh|city|province|vietnam|việt\s*nam|viet\s*nam)\b
        """,
        re.I,
    )
    ANCHOR_PII_PATTERN = re.compile(
        r"(?:[a-zA-Z0-9_.+-]+[(<\[]?@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+|"
        r"(?:\+84|0)[\s.-]?(?:\d[\s.-]?){8,11}\d|"
        r"(?:linkedin\.com|github\.com|gitlab\.com|behance\.net)\S*)",
        re.I,
    )

    @classmethod
    def _is_address_candidate(cls, text: str, is_top_header: bool = False) -> bool:
        trimmed = text.strip()
        if not trimmed or len(trimmed) > 85 or len(trimmed.split()) > 12:
            return False
        if cls.DATE.fullmatch(trimmed) or cls.GENDER.fullmatch(trimmed):
            return False
        if cls.HEADER_CITY.fullmatch(trimmed):
            return True
        if "," in trimmed:
            parts = [p.strip() for p in trimmed.split(",")]
            if 2 <= len(parts) <= 5 and all(cls.ADDRESS_PART.fullmatch(p) for p in parts):
                if cls.ADDRESS_INDICATOR.search(trimmed) or cls.KNOWN_CITIES.search(trimmed):
                    return True
        return False

    @staticmethod
    def _lines(text: str):
        offset = 0
        lines = []
        for raw in text.splitlines(keepends=True):
            line = raw.rstrip("\r\n")
            lines.append((offset, line))
            offset += len(raw)
        return lines

    @staticmethod
    def _value_span(offset: int, line: str) -> tuple[int, int, str]:
        lead = len(line) - len(line.lstrip())
        value = line.strip()
        return offset + lead, offset + lead + len(value), value

    @classmethod
    def _is_name_candidate(cls, value: str) -> bool:
        """Avoid treating a one-word, role title, or common section heading as a person's name."""
        normalized = value.strip().rstrip(":：").strip()
        return (
            bool(cls.NAME_LINE.fullmatch(value))
            and 2 <= len(value.split()) <= 5
            and not cls.SECTION_HEADING.fullmatch(value)
            and not cls.is_contact_field_label(value)
            and not cls.PROJECT_METADATA_LABEL.fullmatch(normalized)
            and not cls.ROLE.search(value)
        )

    @classmethod
    def _matches_name_filter(cls, value: str) -> bool:
        """3-condition candidate name verification for header geometry detection."""
        normalized = value.strip().rstrip(":：").strip()
        words = normalized.split()
        if not (2 <= len(words) <= 5):
            return False
        # Condition 3: Not a section heading, role, contact field label, project metadata, or tech keyword
        if (
            cls.SECTION_HEADING.fullmatch(normalized)
            or cls.is_contact_field_label(normalized)
            or cls.PROJECT_METADATA_LABEL.fullmatch(normalized)
            or cls.ROLE.search(normalized)
            or cls.COMMON_TECH_WORDS.search(normalized)
        ):
            return False
        # Condition 2: Title Case or ALL CAPS
        is_title_case = all(w[0].isupper() for w in words if w)
        is_all_caps = normalized.isupper()
        if not (is_title_case or is_all_caps):
            return False
        # Condition 1: Either first/last word matches common surname or pattern conforms to NAME_LINE
        first_word = words[0].lower().strip(".,'")
        last_word = words[-1].lower().strip(".,'")
        if first_word in cls.COMMON_SURNAMES or last_word in cls.COMMON_SURNAMES:
            return True
        return bool(cls.NAME_LINE.fullmatch(normalized.title()))

    @classmethod
    def _is_role_line(cls, line: str) -> bool:
        """Check if a line represents a job title/role, ignoring emails and web links."""
        cleaned = re.sub(r"\S+@\S+", "", line)
        cleaned = re.sub(r"https?://\S+", "", cleaned)
        return bool(cls.ROLE.search(cleaned))

    @classmethod
    def is_contact_field_label(cls, value: str) -> bool:
        """Match labels independent of capitalization, typography and a trailing colon."""
        normalized = value.strip().rstrip(":：").strip()
        return bool(cls.CONTACT_FIELD_LABEL.fullmatch(normalized))

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        lines = self._lines(text)
        findings: list[Detection] = []
        section_indices = [
            index for index, (_, line) in enumerate(lines)
            if self.SECTION_HEADING.fullmatch(line.strip())
        ]
        first_section = min(section_indices) if section_indices else len(lines)
        contact_positions = [index for index, (_, line) in enumerate(lines[:20]) if line.strip() in self.CONTACT_ICONS]
        first_contact = min(contact_positions) if contact_positions else None

        contact_section_indices: set[int] = set()
        in_contact = False
        contact_line_count = 0
        for index, (_, line) in enumerate(lines):
            stripped = line.strip()
            if self.CONTACT_SECTION_HEADING.fullmatch(stripped):
                in_contact = True
                contact_line_count = 0
            elif in_contact:
                if self.SECTION_HEADING.fullmatch(stripped):
                    in_contact = False
                else:
                    contact_section_indices.add(index)
                    contact_line_count += 1
                    if contact_line_count > 10:
                        in_contact = False

        anchor_pii_lines = {
            index for index, (_, line) in enumerate(lines)
            if self.ANCHOR_PII_PATTERN.search(line) or line.strip() in self.CONTACT_ICONS
        }

        for index, (offset, line) in enumerate(lines):
            value_start, value_end, value = self._value_span(offset, line)
            previous = lines[index - 1][1].strip() if index else ""

            is_contact_context = (
                index in contact_section_indices
                or index < min(12, first_section)
                or any(abs(anchor_idx - index) <= 4 for anchor_idx in anchor_pii_lines)
            )

            # Standalone gender requires top/contact context; it avoids words in prose.
            gender_value = value.rstrip(",")
            if index < 20 and self.GENDER.fullmatch(gender_value):
                findings.append(Detection(start=value_start, end=value_start + len(gender_value), entity_type="GENDER", confidence=0.76, source="header_context"))
            elif is_contact_context:
                gm = self.GENDER_WORD.search(value)
                if gm:
                    g_start = value_start + gm.start(1)
                    findings.append(Detection(start=g_start, end=g_start + len(gm.group(1)), entity_type="GENDER", confidence=0.76, source="header_context"))

            if previous in self.CALENDAR_ICONS and self.DATE.fullmatch(value):
                findings.append(Detection(start=value_start, end=value_end, entity_type="DOB", confidence=0.78, source="header_context"))
            elif is_contact_context:
                dm = self.DATE_SEARCH.search(value)
                if dm:
                    d_start = value_start + dm.start()
                    findings.append(Detection(start=d_start, end=d_start + len(dm.group()), entity_type="DOB", confidence=0.78, source="header_context"))

            if previous in self.LOCATION_ICONS and value:
                findings.append(Detection(start=value_start, end=value_end, entity_type="EXACT_ADDRESS", confidence=0.76, source="header_context"))

            # Icon on the same line as location
            for loc_icon in self.LOCATION_ICONS:
                if loc_icon in line:
                    pos = line.find(loc_icon)
                    after_icon = line[pos + len(loc_icon):].strip()
                    if after_icon and len(after_icon) >= 3 and not self.SECTION_HEADING.fullmatch(after_icon):
                        icon_val_start = offset + line.find(after_icon, pos)
                        findings.append(
                            Detection(
                                start=icon_val_start,
                                end=icon_val_start + len(after_icon),
                                entity_type="EXACT_ADDRESS",
                                confidence=0.88,
                                source="header_icon_address",
                            )
                        )

            # Explicit address label (e.g. "Address: 123 Nguyen Hue..." or "Địa chỉ: ...")
            for m in self.LABEL_ADDRESS_PATTERN.finditer(line):
                prefix = line[max(0, m.start() - 40):m.start()]
                if re.search(r"\b(?:company|employer|client|workplace|project|công\s*ty|doanh\s*nghiệp|university|college|school|trường|đại\s*học|học\s*viện)\b", prefix, re.I):
                    continue
                addr_val = m.group("value").strip()
                if addr_val and len(addr_val) >= 3:
                    a_start = offset + m.start("value") + (len(m.group("value")) - len(m.group("value").lstrip()))
                    a_end = a_start + len(addr_val)
                    # Check if next line is continuation of multi-line address
                    if index + 1 < len(lines):
                        next_offset, next_line = lines[index + 1]
                        next_stripped = next_line.strip()
                        has_colon_label = bool(re.match(r"^[A-Za-zÀ-ỹĐđ\s]{2,20}\s*[:\-]", next_stripped))
                        if (
                            next_stripped
                            and not has_colon_label
                            and not self.is_contact_field_label(next_stripped.split(":")[0])
                            and (self.ADDRESS_CONTINUATION.search(next_stripped) or self.ADDRESS_INDICATOR.search(next_stripped) or self.KNOWN_CITIES.search(next_stripped))
                            and not self.SECTION_HEADING.fullmatch(next_stripped)
                            and not self.ROLE.search(next_stripped)
                        ):
                            a_end = next_offset + len(next_line.rstrip())
                    findings.append(
                        Detection(
                            start=a_start,
                            end=a_end,
                            entity_type="EXACT_ADDRESS",
                            confidence=0.92,
                            source="city_location" if self.HEADER_CITY.fullmatch(addr_val) else "header_label_address",
                        )
                    )

            # Full structured Vietnamese address anywhere in the text
            for m in self.FULL_VIETNAMESE_ADDRESS.finditer(line):
                addr_text = m.group().strip()
                prefix = line[max(0, m.start() - 40):m.start()]
                if re.search(r"\b(?:company|employer|client|workplace|project|công\s*ty|doanh\s*nghiệp|university|college|school|trường|đại\s*học|học\s*viện)\b", prefix, re.I):
                    continue
                if len(addr_text) >= 12 and not self.ROLE.search(addr_text):
                    m_start = offset + m.start() + (len(m.group()) - len(m.group().lstrip()))
                    m_end = m_start + len(addr_text)
                    findings.append(
                        Detection(
                            start=m_start,
                            end=m_end,
                            entity_type="EXACT_ADDRESS",
                            confidence=0.90,
                            source="full_vietnamese_address",
                        )
                    )

            # Global / international city and country locations
            for m in self.GLOBAL_LOCATION_SEARCH.finditer(line):
                loc_text = m.group().strip()
                prefix = line[max(0, m.start() - 40):m.start()]
                if re.search(r"\b(?:company|employer|client|workplace|project|công\s*ty|doanh\s*nghiệp|university|college|school|trường|đại\s*học|học\s*viện)\b", prefix, re.I):
                    continue
                g_start = offset + m.start() + (len(m.group()) - len(m.group().lstrip()))
                findings.append(
                    Detection(
                        start=g_start,
                        end=g_start + len(loc_text),
                        entity_type="EXACT_ADDRESS",
                        confidence=0.88,
                        source="city_location",
                    )
                )

            # Location values can appear as standalone lines, in bullet lists,
            # or alongside other contact fields (e.g. "email | phone | address").
            # They are detected if within the top visual header, inside a contact section,
            # or adjacent to anchor PII fields (email, phone, URL, contact icons).
            if is_contact_context:
                for segment in re.finditer(r"[^|•·]+", line):
                    raw_seg = segment.group()
                    seg_text = raw_seg.strip()
                    if self._is_address_candidate(seg_text, is_top_header=(index < 8)):
                        leading = len(raw_seg) - len(raw_seg.lstrip())
                        seg_start = offset + segment.start() + leading
                        findings.append(
                            Detection(
                                start=seg_start,
                                end=seg_start + len(seg_text),
                                entity_type="EXACT_ADDRESS",
                                confidence=0.84,
                                source="city_location" if self.HEADER_CITY.fullmatch(seg_text) else "header_address",
                            )
                        )

                # Detect city/provinces even if preceded by icons, labels, or street components on the same line
                for match in self.CITY_SEARCH.finditer(line):
                    prefix = line[max(0, match.start() - 60):match.start()]
                    if re.search(r"\b(?:company|employer|client|workplace|project|công\s*ty|doanh\s*nghiệp|university|college|school|trường|đại\s*học|học\s*viện)\b", prefix, re.I):
                        continue
                    c_start = offset + match.start()
                    c_end = offset + match.end()
                    label_match = re.search(
                        r"(?:^|(?<=[|•·\t;,]))\s*(?:[^\w\s]\s*)?(?:địa\s*chỉ|dia\s*chi|address|location|nơi\s*ở)\s*[:\-]?\s*",
                        prefix,
                        re.I,
                    )
                    if label_match:
                        val_start = offset + match.start() - (len(prefix) - label_match.end())
                    else:
                        addr_prefix = re.search(
                            r"(?:[A-Za-zÀ-ỹĐđ0-9'’./ -]*(?:district|ward|street|quận|phường|đường)\s*,?\s*)+$",
                            prefix,
                            re.I,
                        )
                        val_start = offset + match.start() - (len(prefix) - addr_prefix.start()) if addr_prefix else c_start
                    findings.append(
                        Detection(
                            start=val_start,
                            end=c_end,
                            entity_type="EXACT_ADDRESS",
                            confidence=0.88,
                            source="header_address",
                        )
                    )

            # City / province / district locations (e.g. "Da Nang", "Hanoi", "Ho Chi Minh City", "Tan Binh District")
            # anywhere in the CV (header, experience, education).
            admin_loc_re = re.compile(
                r"^(?:(?:quận|phường|huyện|thị\s*xã|district|dist\.?|ward)[ \t]+[A-Za-zÀ-ỹĐđ0-9]{1,20}"
                r"|[A-Za-zÀ-ỹĐđ0-9 ]{2,20}[ \t]+(?:district|dist\.?|ward)),?$",
                re.I,
            )
            for part in re.finditer(r"[^|•·;()–—\n\r]+", line):
                raw_part = part.group()
                part_text = raw_part.strip().lstrip("+*").strip().rstrip(",.½")
                if part_text and (self.HEADER_CITY.fullmatch(part_text) or admin_loc_re.fullmatch(part_text)):
                    pos = raw_part.find(part_text)
                    val_start = offset + part.start() + pos
                    findings.append(Detection(start=val_start, end=val_start + len(part_text), entity_type="EXACT_ADDRESS", confidence=0.88, source="city_location"))
                elif "," in raw_part or " - " in raw_part:
                    for sub in re.finditer(r"[^,]+", raw_part):
                        raw_sub = sub.group()
                        sub_text = raw_sub.strip().lstrip("+*").strip().rstrip(".½")
                        if sub_text and (self.HEADER_CITY.fullmatch(sub_text) or admin_loc_re.fullmatch(sub_text)):
                            pos = raw_sub.find(sub_text)
                            val_start = offset + part.start() + sub.start() + pos
                            findings.append(Detection(start=val_start, end=val_start + len(sub_text), entity_type="EXACT_ADDRESS", confidence=0.88, source="city_location"))
                        elif " - " in raw_sub:
                            dash_idx = 0
                            for item in raw_sub.split(" - "):
                                item_text = item.strip().lstrip("+").strip().rstrip(".")
                                if item_text and (self.HEADER_CITY.fullmatch(item_text) or admin_loc_re.fullmatch(item_text)):
                                    pos = raw_sub.find(item_text, dash_idx)
                                    if pos >= 0:
                                        val_start = offset + part.start() + sub.start() + pos
                                        findings.append(Detection(start=val_start, end=val_start + len(item_text), entity_type="EXACT_ADDRESS", confidence=0.88, source="city_location"))
                                dash_idx += len(item) + 3

            # Name immediately before a role line, e.g. "Name\nMANUAL TESTER".
            if (
                index + 1 < len(lines)
                and index < min(20, first_section)
                # An all-caps owner name is common in the first header lines,
                # while all-caps project headings appear later in the document.
                and (not value.isupper() or index == 0)
                and self._is_name_candidate(value)
                and self._is_role_line(lines[index + 1][1])
            ):
                findings.append(Detection(start=value_start, end=value_end, entity_type="PERSON_NAME", confidence=0.74, source="header_context"))
            # Name and generic job title on one contact-header line, e.g. "Name - QA Engineer".
            # A hyphen inside a compound job title (e.g. "Full-Stack") is
            # not a name/title separator. Require surrounding whitespace.
            inline = re.match(r"^(.+?)\s+[-|–—]\s+(.+)$", value)
            if index < min(20, first_section) and inline and self._is_name_candidate(inline.group(1).strip()) and self._is_role_line(inline.group(2)):
                name = inline.group(1).strip()
                findings.append(Detection(start=value_start, end=value_start + len(name), entity_type="PERSON_NAME", confidence=0.75, source="header_context"))

            # A standalone date in the visual header is treated as DOB even when
            # the PDF does not preserve its neighbouring calendar icon.
            if index < 20 and self.DATE.fullmatch(value):
                findings.append(Detection(start=value_start, end=value_end, entity_type="DOB", confidence=0.74, source="header_context"))

        # A two-line upper-case name before contact icons, e.g. "FIRST MIDDLE\nLAST".
        if first_contact is not None:
            candidate_lines = lines[:first_contact]
            for index in range(len(candidate_lines) - 1):
                first_offset, first = candidate_lines[index]
                second_offset, second = candidate_lines[index + 1]
                first_value = first.strip()
                second_value = second.strip()
                joined = f"{first_value} {second_value}"
                if (
                    first_value.isupper() and second_value.isupper()
                    and self.NAME_LINE.fullmatch(first_value.title()) and self.NAME_LINE.fullmatch(second_value.title())
                    and not self.SECTION_HEADING.fullmatch(first_value)
                    and not self.SECTION_HEADING.fullmatch(second_value)
                    # A pair of one-word all-caps section headings is common in
                    # two-column PDFs. A split personal name normally has at
                    # least two words on its first line (e.g. "FIRST MIDDLE").
                    and len(first_value.split()) >= 2
                    and 2 <= len(joined.split()) <= 5
                ):
                    start = first_offset + len(first) - len(first.lstrip())
                    end = second_offset + len(second.rstrip())
                    findings.append(Detection(start=start, end=end, entity_type="PERSON_NAME", confidence=0.68, source="header_context"))

        # Some design-heavy CVs store the name in separate upper-case blocks and
        # omit contact icons from the text layer. Detect a two-line name only in
        # the first header lines, never in the body content.
        # Without contact icons, PDF column ordering can place contact labels
        # next to each other. Only permit this text-only fallback at the very
        # beginning; geometry-based detection handles later header blocks.
        for index in range(min(1, len(lines) - 1)):
            first_offset, first = lines[index]
            second_offset, second = lines[index + 1]
            first_value = first.strip()
            second_value = second.strip()
            joined = f"{first_value} {second_value}".strip()
            if (
                first_value.isupper()
                and second_value.isupper()
                and self.NAME_LINE.fullmatch(first_value.title())
                and self.NAME_LINE.fullmatch(second_value.title())
                and not self.SECTION_HEADING.fullmatch(first_value)
                and not self.SECTION_HEADING.fullmatch(second_value)
                # Do not join independent one-word all-caps section headings
                # emitted next to each other by a PDF's reading order.
                and len(first_value.split()) >= 2
                and 2 <= len(joined.split()) <= 5
            ):
                start = first_offset + len(first) - len(first.lstrip())
                end = second_offset + len(second.rstrip())
                findings.append(Detection(start=start, end=end, entity_type="PERSON_NAME", confidence=0.72, source="header_uppercase"))

        # PDF reading order can interleave phone/email blocks between the name
        # and title. A short person-name line followed soon by a role is still a
        # strong header signal.
        for index, (offset, line) in enumerate(lines[:min(8, first_section)]):
            value_start, value_end, value = self._value_span(offset, line)
            # Display names written all-caps are covered by the dedicated
            # upper-case/layout rules.  Excluding them here prevents project
            # headings such as "FEATURED TESTING PROJECT" from becoming names
            # merely because a role appears in nearby body text.
            if not self._is_name_candidate(value) or value.isupper() or self.ROLE.search(value):
                continue
            nearby_lines = (candidate for _, candidate in lines[index + 1 : min(index + 5, len(lines))])
            if any(self._is_role_line(candidate) for candidate in nearby_lines):
                findings.append(Detection(start=value_start, end=value_end, entity_type="PERSON_NAME", confidence=0.80, source="header_nearby_role"))

        # Unlabeled header name candidate at the very top of the CV (first 5 non-empty lines)
        common_tech_words = re.compile(
            r"\b(?:python|java|c\+\+|javascript|typescript|react|vue|angular|node|docker|kubernetes|aws|azure|"
            r"sql|nosql|postman|selenium|git|html|css|linux|agile|scrum|ci/cd|devops|rest|api|jira)\b",
            re.I,
        )
        for index in range(min(5, len(lines))):
            if index >= first_section:
                break
            offset, line = lines[index]
            value_start, value_end, value = self._value_span(offset, line)
            tokens = value.split()
            if (
                2 <= len(tokens) <= 4
                and self._is_name_candidate(value)
                and (value.isupper() or all(t[0].isupper() for t in tokens if t))
                and not common_tech_words.search(value)
                and not any(f.start <= value_start and f.end >= value_end for f in findings)
            ):
                findings.append(
                    Detection(
                        start=value_start,
                        end=value_end,
                        entity_type="PERSON_NAME",
                        confidence=0.82,
                        source="header_unlabeled_name",
                    )
                )
                break  # Typically only one primary candidate name at the very top

        # Detect single-word wrapped given names in top header lines (e.g. "[FULL_NAME]\nThịnh\nFull-stack Developer")
        single_name_exclude = {
            "curriculum", "vitae", "resume", "portfolio", "expertise", "language", "languages",
            "skill", "skills", "certificate", "certificates", "education", "experience",
            "summary", "profile", "about", "contact", "objective", "objectives", "overview",
            "projects", "project", "awards", "activities", "interests", "references",
            "currently", "graduated", "staff", "center", "tools", "design", "systems",
            "management", "marketing", "microsoft",
        }
        for index in range(min(8, first_section)):
            offset, line = lines[index]
            value_start, value_end, value = self._value_span(offset, line)
            if not re.fullmatch(r"[A-ZÀ-ỸĐ][a-zà-ỹđ]{1,14}", value):
                continue
            if (
                value.casefold() in single_name_exclude
                or self.SECTION_HEADING.fullmatch(value)
                or self.is_contact_field_label(value)
                or self.PROJECT_METADATA_LABEL.fullmatch(value)
                or self.ROLE.search(value)
                or self.COMMON_TECH_WORDS.search(value)
                or self.HEADER_CITY.fullmatch(value)
            ):
                continue
            prev_val = lines[index - 1][1].strip() if index > 0 else ""
            next_val = lines[index + 1][1].strip() if index + 1 < len(lines) else ""
            prev_is_name = prev_val == "[FULL_NAME]" or any(
                f.entity_type == "PERSON_NAME" and f.start <= lines[index - 1][0] + len(lines[index - 1][1]) and f.end > lines[index - 1][0]
                for f in findings
            ) if index > 0 else False
            if (prev_is_name or index == 0) and self._is_role_line(next_val):
                findings.append(
                    Detection(
                        start=value_start,
                        end=value_end,
                        entity_type="PERSON_NAME",
                        confidence=0.86,
                        source="header_wrapped_given_name",
                    )
                )

        return findings


class HeaderContactFallbackDetector:
    """Fallback detector for remaining unidentified lines in the header/contact area.

    Per requirement 2: When a possible direct PII value appears in the header/contact area
    but cannot be identified exactly, automatically mask the complete related text area.
    This runs after primary detectors to prevent masking identified phone/email/education fields.
    """

    def detect_fallback(self, text: str, existing_detections: list[Detection]) -> list[Detection]:
        lines = HeaderContactDetector._lines(text)
        section_indices = [
            index for index, (_, line) in enumerate(lines)
            if HeaderContactDetector.SECTION_HEADING.fullmatch(line.strip())
        ]
        first_section = min(section_indices) if section_indices else len(lines)
        contact_positions = [
            index for index, (_, line) in enumerate(lines[:20])
            if line.strip() in HeaderContactDetector.CONTACT_ICONS
        ]
        has_anchor = any(
            HeaderContactDetector.ANCHOR_PII_PATTERN.search(line) or line.strip() in HeaderContactDetector.CONTACT_ICONS
            for _, line in lines[:min(15, first_section)]
        )
        if not has_anchor and not contact_positions:
            return []

        common_tech_words = re.compile(
            r"\b(?:python|java|c\+\+|javascript|typescript|react|vue|angular|node|docker|kubernetes|aws|azure|"
            r"sql|nosql|postman|selenium|git|html|css|linux|agile|scrum|ci/cd|devops|rest|api|jira)\b",
            re.I,
        )
        non_contact_labels = re.compile(
            r"\b(?:project|paper|award|role|publication|summary|profile|objective|statement|education|experience|"
            r"dự\s*án|bài\s*báo|giải\s*thưởng|vai\s*trò|kinh\s*nghiệm|học\s*vấn|mục\s*tiêu|tóm\s*tắt)\b",
            re.I,
        )
        findings: list[Detection] = []
        for index in range(min(12, first_section)):
            offset, line = lines[index]
            value_start, value_end, value = HeaderContactDetector._value_span(offset, line)
            if not value or len(value) < 4 or len(value) > 85:
                continue
            if (
                re.fullmatch(r"\[[A-Za-z0-9_+]+\]", value.strip())
                or HeaderContactDetector.SECTION_HEADING.fullmatch(value)
                or HeaderContactDetector.ROLE.search(value)
                or HeaderContactDetector.is_contact_field_label(value)
                or common_tech_words.search(value)
                or non_contact_labels.search(value)
            ):
                continue
            all_dets = existing_detections + findings
            if not any(f.start < value_end and f.end > value_start for f in all_dets):
                findings.append(
                    Detection(
                        start=value_start,
                        end=value_end,
                        entity_type="EXACT_ADDRESS",
                        confidence=0.75,
                        source="header_contact_fallback",
                    )
                )
        return findings


class HeaderLayoutNameDetector:
    """Detect a CV owner's all-caps name from the first-page header geometry."""

    def detect_ranges(self, ranges: list[tuple[ExtractedBlock, int, int]]) -> list[Detection]:
        findings: list[Detection] = []
        page_1_blocks = [
            (b, s, e) for b, s, e in ranges
            if b.page == 1 and b.source_region is not None and b.page_height is not None and b.text.strip()
        ]
        # Identify first text block per column to support 2-column & sidebar layouts without rigid y cutoff
        first_blocks_by_col: dict[str, tuple[ExtractedBlock, int, int]] = {}
        for b, s, e in page_1_blocks:
            col_key = getattr(b, "layout_column", "single") or "single"
            if col_key not in first_blocks_by_col:
                first_blocks_by_col[col_key] = (b, s, e)
            elif b.source_region[1] < first_blocks_by_col[col_key][0].source_region[1]:
                first_blocks_by_col[col_key] = (b, s, e)
        first_block_ids = {id(b) for b, _, _ in first_blocks_by_col.values()}

        for block, start, end in ranges:
            if block.page != 1 or block.source_region is None or block.page_height is None:
                continue
            leading_space = len(block.text) - len(block.text.lstrip())
            value = block.text.strip()
            is_ocr = block.extraction_method == "ocr"
            is_first_in_col = (id(block) in first_block_ids) or (block.reading_order in (1, 2))
            is_top_header = is_first_in_col or (block.source_region[1] <= block.page_height * 0.35)
            is_display_name = (
                HeaderContactDetector._matches_name_filter(value)
                and ((block.font_size or 0) >= 14 or is_ocr)
            )
            # A display header may wrap its job title: "NAME - MANUAL\nTESTER".
            # The name remains on the left of a spaced separator and is the
            # only portion that must be redacted.
            inline = re.match(r"^(.+?)\s+[-|–—]\s+(.+)$", value, re.S)
            inline_name = inline.group(1).strip() if inline else ""
            is_wrapped_name_title = (
                bool(inline)
                and HeaderContactDetector._is_name_candidate(inline_name)
                and HeaderContactDetector.ROLE.search(inline.group(2))
            )
            # Many templates store a large name and a smaller title as two
            # lines in the same text block, with no separator between them.
            first_line = value.splitlines()[0].strip() if value else ""
            uppercase_name_lines: list[str] = []
            uppercase_name_words = 0
            for line in value.splitlines():
                candidate = line.strip()
                if (
                    not candidate
                    or not candidate.isupper()
                    or HeaderContactDetector.ROLE.search(candidate)
                    or HeaderContactDetector.SECTION_HEADING.fullmatch(candidate)
                    or not HeaderContactDetector.NAME_LINE.fullmatch(candidate.title())
                ):
                    break
                next_count = uppercase_name_words + len(candidate.split())
                if next_count > 5:
                    break
                uppercase_name_lines.append(candidate)
                uppercase_name_words = next_count
            uppercase_name = "\n".join(uppercase_name_lines)
            is_first_line_display_name = (
                "\n" in value
                and HeaderContactDetector._is_name_candidate(first_line)
                and ((block.font_size or 0) >= 18 or is_ocr)
            )
            is_split_uppercase_display_name = (
                len(uppercase_name_lines) >= 2
                and 2 <= uppercase_name_words <= 5
                and ((block.font_size or 0) >= 18 or is_ocr)
            )
            if is_top_header and (is_display_name or is_wrapped_name_title or is_first_line_display_name or is_split_uppercase_display_name):
                trailing_space = len(block.text) - len(block.text.rstrip())
                name_start = leading_space
                name_end = len(block.text) - trailing_space
                if is_wrapped_name_title:
                    name_start += inline.start(1) + (len(inline.group(1)) - len(inline.group(1).lstrip()))
                    name_end = leading_space + inline.start(1) + len(inline.group(1).rstrip())
                elif is_split_uppercase_display_name:
                    name_end = leading_space + len(uppercase_name)
                elif is_first_line_display_name:
                    name_end = leading_space + len(first_line)
                findings.append(
                    Detection(
                        start=start + name_start,
                        end=start + name_end,
                        entity_type="PERSON_NAME",
                        confidence=0.90 if is_wrapped_name_title else 0.88,
                        source="header_layout_name",
                    )
                )
            elif (
                is_top_header
                and ((block.font_size or 0) >= 20)
                and len(value.split()) == 1
                and re.fullmatch(r"[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ]{1,14}", value)
                and not HeaderContactDetector.SECTION_HEADING.fullmatch(value)
                and not HeaderContactDetector.is_contact_field_label(value)
                and not HeaderContactDetector.PROJECT_METADATA_LABEL.fullmatch(value)
                and not HeaderContactDetector.ROLE.search(value)
                and not HeaderContactDetector.COMMON_TECH_WORDS.search(value)
                and value.casefold() not in {
                    "curriculum", "vitae", "resume", "portfolio", "expertise", "language", "languages",
                    "skill", "skills", "certificate", "certificates", "education", "experience",
                    "summary", "profile", "about", "contact", "objective", "objectives", "overview",
                    "projects", "project", "awards", "activities", "interests", "references",
                }
            ):
                trailing_space = len(block.text) - len(block.text.rstrip())
                findings.append(
                    Detection(
                        start=start + leading_space,
                        end=len(block.text) - trailing_space + start,
                        entity_type="PERSON_NAME",
                        confidence=0.89,
                        source="header_layout_single_display_name",
                    )
                )

        # Detect split display names stored in separate blocks (e.g. Block 1: "JOHN", Block 2: "SMITH"
        # or Block 1: "NGUYEN VAN", Block 2: "AN" in multi-column or multi-line header layouts)
        header_blocks = [
            (b, s, e) for b, s, e in ranges
            if b.page == 1 and b.source_region and b.page_height and (
                id(b) in first_block_ids or b.reading_order in (1, 2) or b.source_region[1] <= b.page_height * 0.35
            )
        ]
        for i in range(len(header_blocks) - 1):
            b1, s1, e1 = header_blocks[i]
            b2, s2, e2 = header_blocks[i + 1]
            t1, t2 = b1.text.strip(), b2.text.strip()
            joined = f"{t1} {t2}"
            if (
                2 <= len(joined.split()) <= 5
                and (t1.isupper() or all(w and w[0].isupper() for w in t1.split()))
                and (t2.isupper() or all(w and w[0].isupper() for w in t2.split()))
                and HeaderContactDetector.NAME_LINE.fullmatch(joined.title())
                and not HeaderContactDetector.ROLE.search(joined)
                and not HeaderContactDetector.SECTION_HEADING.fullmatch(t1)
                and not HeaderContactDetector.SECTION_HEADING.fullmatch(t2)
                and not HeaderContactDetector.is_contact_field_label(t1)
                and not HeaderContactDetector.is_contact_field_label(t2)
                and abs(b1.source_region[1] - b2.source_region[1]) <= 36
            ):
                for b_cand, s_cand, e_cand in ((b1, s1, e1), (b2, s2, e2)):
                    lead = len(b_cand.text) - len(b_cand.text.lstrip())
                    trail = len(b_cand.text) - len(b_cand.text.rstrip())
                    if not any(f.start <= s_cand + lead and f.end >= e_cand - trail for f in findings):
                        findings.append(
                            Detection(
                                start=s_cand + lead,
                                end=e_cand - trail,
                                entity_type="PERSON_NAME",
                                confidence=0.88,
                                source="header_layout_split_name",
                            )
                        )

        return findings


class HeaderLayoutContactDetector:
    """Map a contact label and its value when a PDF stores header columns separately."""

    ADDRESS_LABEL = re.compile(
        r"^(?:địa\s*chỉ|dia\s*chi|address|location|based\s+in|"
        r"quê\s*quán|que\s*quan|nguyên\s*quán|nguyen\s*quan|hometown|nơi\s*sinh|noi\s*sinh|place\s*of\s*birth|tạm\s*trú|thường\s*trú)\s*[:：\-]?$",
        re.I,
    )
    NAME_LABEL = re.compile(
        r"^(?:họ\s*(?:và\s*)?tên|ho\s*(?:va\s*)?ten|full\s*name|candidate\s*name|applicant\s*name|name|tên)\s*[:：\-]?$",
        re.I,
    )
    DOB_LABEL = re.compile(
        r"^(?:ng[àa]y\s*(?:tháng\s*)?(?:năm\s*)?sinh|ngay\s*(?:thang\s*)?(?:nam\s*)?sinh|"
        r"n[ăa]m\s*sinh|date\s*of\s*birth|birth\s*date|dob|yob|birth\s*year)\s*[:：\-]?$",
        re.I,
    )

    def detect_ranges(self, ranges: list[tuple[ExtractedBlock, int, int]]) -> list[Detection]:
        findings: list[Detection] = []
        for label_block, _label_start, _label_end in ranges:
            if label_block.page != 1 or label_block.source_region is None or label_block.page_height is None:
                continue
            if label_block.source_region[1] > label_block.page_height * 0.60:
                continue
            label_txt = label_block.text.strip()
            is_addr_label = bool(self.ADDRESS_LABEL.fullmatch(label_txt))
            is_name_label = bool(self.NAME_LABEL.fullmatch(label_txt))
            is_dob_label = bool(self.DOB_LABEL.fullmatch(label_txt))
            if not is_addr_label and not is_name_label and not is_dob_label:
                continue
            label_x0, _label_y0, label_x1, label_y1 = label_block.source_region
            candidates = []
            for value_block, value_start, value_end in ranges:
                if value_block.page != label_block.page or value_block.source_region is None:
                    continue
                value_x0, value_y0, _value_x1, _value_y1 = value_block.source_region
                same_column = abs(value_x0 - label_x0) <= 28
                directly_below = label_y1 - 2 <= value_y0 <= label_y1 + 48
                same_row = abs(value_y0 - _label_y0) <= 12 and label_x1 <= value_x0 <= label_x1 + 120
                value = value_block.text.strip()
                if (same_column and directly_below) or same_row:
                    if (
                        value
                        and not self.ADDRESS_LABEL.fullmatch(value)
                        and not self.NAME_LABEL.fullmatch(value)
                        and not self.DOB_LABEL.fullmatch(value)
                        and not HeaderContactDetector.is_contact_field_label(value)
                    ):
                        if is_dob_label and not HeaderContactDetector.DATE_SEARCH.search(value):
                            continue
                        dist = abs(value_y0 - label_y1) if directly_below else abs(value_x0 - label_x1)
                        candidates.append((dist, value_block, value_start, value_end))
            if not candidates:
                continue
            _distance, value_block, value_start, value_end = min(candidates, key=lambda item: item[0])
            leading_space = len(value_block.text) - len(value_block.text.lstrip())
            trailing_space = len(value_block.text) - len(value_block.text.rstrip())
            if is_dob_label:
                ent_type = "DOB"
                src_name = "header_layout_dob"
                conf = 0.90
            elif is_name_label:
                ent_type = "PERSON_NAME"
                src_name = "header_layout_name"
                conf = 0.88
            else:
                ent_type = "EXACT_ADDRESS"
                src_name = "header_layout_address"
                conf = 0.84
            findings.append(
                Detection(
                    start=value_start + leading_space,
                    end=value_end - trailing_space,
                    entity_type=ent_type,
                    confidence=conf,
                    source=src_name,
                )
            )
        # PDF reading order can put header fields into independent blocks. Use
        # geometry to detect a standalone city in the header/contact area. A
        # sidebar often continues well below a compact top header, so include
        # the upper half of page one. The exact-city requirement avoids
        # treating a prose sentence or a company line as an address.
        for block, start, end in ranges:
            if block.page != 1 or block.source_region is None or block.page_height is None:
                continue
            if block.source_region[1] > block.page_height * 0.55:
                continue
            value = block.text.strip()
            if not HeaderContactDetector.HEADER_CITY.fullmatch(value):
                continue
            leading_space = len(block.text) - len(block.text.lstrip())
            trailing_space = len(block.text) - len(block.text.rstrip())
            findings.append(
                Detection(
                    start=start + leading_space,
                    end=end - trailing_space,
                    entity_type="EXACT_ADDRESS",
                    confidence=0.86,
                    source="header_layout_city",
                )
            )
        return findings
