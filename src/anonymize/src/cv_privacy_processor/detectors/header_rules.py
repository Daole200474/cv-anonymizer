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
    LOCATION_ICONS = {"📍", "", "", "\uf041", "\uf3c5", "\uf124"}
    CALENDAR_ICONS = {"📅", "", "\uf133", "\uf073"}
    CONTACT_ICONS = LOCATION_ICONS | CALENDAR_ICONS | {"👤", "", "\uf007", "📞", "", "\uf095"}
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
        r"\d{1,2}\s*(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*\d{4}|"
        r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*\d{1,2},?\s*\d{4})$"
    )
    DATE_SEARCH = re.compile(
        r"(?ix)\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,5}|"
        r"\d{1,2}\s*(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
        r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*\d{4}|"
        r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*\d{1,2},?\s*\d{4})\b"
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
    ADDRESS_PART = re.compile(r"^[A-Za-zÀ-ỹĐđ0-9'’./ -]{2,}$")
    # All 63 Vietnamese provinces, centrally-governed cities, and major provincial cities
    PROVINCE_NAMES = (
        r"(?:tp\.?\s*)?(?:hồ\s*chí\s*minh|ho\s*chi\s*minh|to\s*chi\s*minh|ho\s*ti\s*minh)(?:\s*city)?|hcmc?(?:\s*city)?|sài\s*gòn|sai\s*gon|"
        r"hà\s*nội|ha\s*noi|hanoi|đà\s*nẵng|da\s*nang|danang|hải\s*phòng|hai\s*phong|haiphong|cần\s*thơ|can\s*tho|cantho|"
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
                                source="header_address",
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

            # City / province locations (e.g. "Da Nang", "Hanoi", "Ho Chi Minh City")
            # anywhere in the CV (header, experience, education).
            for part in re.finditer(r"[^|•·;()–—\n\r]+", line):
                raw_part = part.group()
                part_text = raw_part.strip()
                if part_text and self.HEADER_CITY.fullmatch(part_text):
                    leading = len(raw_part) - len(raw_part.lstrip())
                    val_start = offset + part.start() + leading
                    findings.append(Detection(start=val_start, end=val_start + len(part_text), entity_type="EXACT_ADDRESS", confidence=0.88, source="city_location"))
                elif "," in raw_part or " - " in raw_part:
                    for sub in re.finditer(r"[^,]+", raw_part):
                        raw_sub = sub.group()
                        sub_text = raw_sub.strip()
                        if sub_text and self.HEADER_CITY.fullmatch(sub_text):
                            leading = len(raw_sub) - len(raw_sub.lstrip())
                            val_start = offset + part.start() + sub.start() + leading
                            findings.append(Detection(start=val_start, end=val_start + len(sub_text), entity_type="EXACT_ADDRESS", confidence=0.88, source="city_location"))
                        elif " - " in raw_sub:
                            dash_idx = 0
                            for item in raw_sub.split(" - "):
                                item_text = item.strip()
                                if item_text and self.HEADER_CITY.fullmatch(item_text):
                                    pos = raw_sub.find(item, dash_idx)
                                    leading = len(item) - len(item.lstrip())
                                    val_start = offset + part.start() + sub.start() + pos + leading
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
        return findings


class HeaderLayoutNameDetector:
    """Detect a CV owner's all-caps name from the first-page header geometry."""

    def detect_ranges(self, ranges: list[tuple[ExtractedBlock, int, int]]) -> list[Detection]:
        findings: list[Detection] = []
        for block, start, end in ranges:
            if block.page != 1 or block.source_region is None or block.page_height is None:
                continue
            leading_space = len(block.text) - len(block.text.lstrip())
            value = block.text.strip()
            word_count = len(value.split())
            is_ocr = block.extraction_method == "ocr"
            is_top_header = block.source_region[1] <= block.page_height * 0.22
            is_display_name = (
                value.isupper()
                and 2 <= word_count <= 5
                and HeaderContactDetector.NAME_LINE.fullmatch(value.title())
                and not HeaderContactDetector.SECTION_HEADING.fullmatch(value)
                and not HeaderContactDetector.ROLE.search(value)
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
        return findings


class HeaderLayoutContactDetector:
    """Map a contact label and its value when a PDF stores header columns separately."""

    ADDRESS_LABEL = re.compile(
        r"^(?:địa\s*chỉ|address|location|based\s+in|"
        r"quê\s*quán|nguyên\s*quán|hometown|nơi\s*sinh|place\s*of\s*birth|tạm\s*trú|thường\s*trú)$",
        re.I,
    )

    def detect_ranges(self, ranges: list[tuple[ExtractedBlock, int, int]]) -> list[Detection]:
        findings: list[Detection] = []
        for label_block, _label_start, _label_end in ranges:
            if label_block.page != 1 or label_block.source_region is None or label_block.page_height is None:
                continue
            if label_block.source_region[1] > label_block.page_height * 0.45:
                continue
            if not self.ADDRESS_LABEL.fullmatch(label_block.text.strip()):
                continue
            label_x0, _label_y0, _label_x1, label_y1 = label_block.source_region
            candidates = []
            for value_block, value_start, value_end in ranges:
                if value_block.page != label_block.page or value_block.source_region is None:
                    continue
                value_x0, value_y0, _value_x1, _value_y1 = value_block.source_region
                same_column = abs(value_x0 - label_x0) <= 24
                directly_below = label_y1 <= value_y0 <= label_y1 + 48
                value = value_block.text.strip()
                if same_column and directly_below and value and not self.ADDRESS_LABEL.fullmatch(value):
                    candidates.append((value_y0 - label_y1, value_block, value_start, value_end))
            if not candidates:
                continue
            _distance, value_block, value_start, value_end = min(candidates, key=lambda item: item[0])
            leading_space = len(value_block.text) - len(value_block.text.lstrip())
            trailing_space = len(value_block.text) - len(value_block.text.rstrip())
            findings.append(
                Detection(
                    start=value_start + leading_space,
                    end=value_end - trailing_space,
                    entity_type="EXACT_ADDRESS",
                    confidence=0.84,
                    source="header_layout_address",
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
