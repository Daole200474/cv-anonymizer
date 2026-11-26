from __future__ import annotations

import re

from .base import EntityDetector
from .organization_guard import is_public_domain
from .organization_rules import OrganizationDetector
from ..models import Detection


class RegexDetector(EntityDetector):
    """Format detectors. Semantic fields still require a neighbouring CV label."""

    available = True
    # The final domain label must contain letters. This prevents technical
    # metrics such as ``mAP@0.5`` from being mistaken for an email address.
    EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+[(<\[]?@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,63}\b")
    EMAIL_PARTIAL_REDACTED = re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9._-]*\[[A-Z0-9_+]+\]")
    EMAIL_OBFUSCATED = re.compile(
        r"""(?ix)
        \b[A-Z0-9][A-Z0-9._%+\-]{0,63}
        [ \t]*(?:@|\[[ \t]*at[ \t]*\]|\([ \t]*at[ \t]*\)|\bat\b)[ \t]*
        [A-Z0-9](?:[A-Z0-9\-]{0,61}[A-Z0-9])?
        (?:[ \t]*(?:\.|\[[ \t]*dot[ \t]*\]|\([ \t]*dot[ \t]*\)|\bdot\b)[ \t]*[A-Z]{2,63})+
        \b
        """
    )
    URL = re.compile(r"(?i)(?<!\w)(?:https?://|www\.)[^\s<>()]+")
    DEV_PORTFOLIO_URL = re.compile(
        r"""(?ix)(?<![\w@])
        (?:https?://)?
        (?:
            [a-z0-9][a-z0-9-]{2,40}\.(?:github\.io|vercel\.app|netlify\.app|onrender\.com|pages\.dev|web\.app|firebaseapp\.com)
            |
            [a-z0-9][a-z0-9-]{2,30}\.(?:dev|me|site|tech|online)
        )
        (?:/[^\s<>()]*)?
        (?=$|[ \t,;|•·\n\r])"""
    )
    SOCIAL_URL = re.compile(
        r"""(?ix)\b(?:https?://)?(?:www\.?)?
        (?:linkedin\.com/in|github\.com|gitlab\.com|facebook\.com|fb\.com|instagram\.com|
        tiktok\.com|x\.com|twitter\.com|zalo\.me|t\.me|telegram\.me|behance\.net|
        dribbble\.com|medium\.com|stackoverflow\.com/users|hub\.docker\.com/(?:u|r)|
        drive\.google\.com/(?:file/d|drive/folders)|docs\.google\.com/(?:document|spreadsheets|presentation)/d|
        coursera\.org/(?:share|account/accomplishments/verify|verify)|
        udemy\.com/certificate|verified\.sertifier\.com/[a-z]{2}/verify|
        university\.atlassian\.com/student/award|
        figma\.com/(?:file|design|proto))
        /[^\s<>()]+(?:[ \t]+\d[a-z0-9_.-]{0,11})*"""
    )
    SOCIAL_URL_CONTINUED = re.compile(
        r"""(?mx)\b(?:https?://)?(?:www\.)?
        (?:linkedin\.com/in|github\.com|gitlab\.com|facebook\.com|fb\.com|instagram\.com|
        tiktok\.com|x\.com|twitter\.com|zalo\.me|t\.me|telegram\.me|behance\.net|
        dribbble\.com|medium\.com|stackoverflow\.com/users)
        /[^\s<>()]*\r?\n[ \t]*(?!(?:https?://|www\.))[a-z0-9][a-z0-9._-]{1,}/?"""
    )
    PROFILE_URL_SPLIT = re.compile(
        r"""(?mx)(?<!\w)(?:https?://)?(?:www\.)?
        (?:github\.com|gitlab\.com|linkedin\.com/in|facebook\.com|fb\.com|instagram\.com|
        tiktok\.com|x\.com|twitter\.com|zalo\.me|t\.me|telegram\.me|behance\.net|
        dribbble\.com|medium\.com|stackoverflow\.com/users)
        /[ \t]*\r?\n[ \t]*(?!(?:https?://|www\.))[a-z0-9][a-z0-9._-]{1,}/?"""
    )
    PHONE = re.compile(
        r"""(?x)(?<!\d)
        (?:\(\+?[ \t]*8[ \t]*4[ \t]*\)[ \t]*(?:0|\([ \t]*0[ \t]*\))?|(?:\+?[ \t]*8[ \t]*4[ \t]*(?:\([ \t]*0[ \t]*\)|0)?|0))
        [ \t.()\-]*[35789](?:[ \t.()\-]*\d){8}(?!\d)
        """
    )
    PHONE_LABELLED = re.compile(
        r"""(?ix)
        \b(?:phone|tel(?:ephone)?|mobile|sđt|số[ \t]*điện[ \t]*thoại|contact)\b[ \t]*[:#-]?[ \t]*
        (?P<value>\+?[ \t]*\d{1,3}(?:[ \t.()\-]*\d){7,14})
        """
    )
    ID = re.compile(
        r"""(?imx)^\s*(?:cccd|cmnd|căn\s*cước(?:\s*công\s*dân)?|citizen\s*id|national\s*id|
        id\s*(?:number|no\.?)|passport(?:\s*(?:no\.?|number))?)\s*[:#-]?\s*
        (?P<value>[A-Z0-9][A-Z0-9 \t-]{5,31})\s*$"""
    )
    DOB = re.compile(
        r"(?ix)(?:[^\w\s]\s*)?(?:date\s*of\s*birth|birth\s*date|\bdob\b|\byob\b|birth\s*year|year\s*of\s*birth|"
        r"ng[àa]y\s*sinh|n[ăa]m\s*sinh|sinh\s*n[ăa]m|gay\s*sinh)\s*[:\-]?\s*"
        r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,5}|"
        r"\d{1,2}(?:st|nd|rd|th)?\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*,?\s*\d{4}|"
        r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?\s*,?\s*\d{4}|\b(?:19|20)\d{2}\b)"
    )

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        findings: list[Detection] = []
        for match in self.EMAIL_OBFUSCATED.finditer(text):
            findings.append(Detection(start=match.start(), end=match.end(), entity_type="EMAIL", confidence=0.97, source="regex_obfuscated"))
        for match in self.EMAIL.finditer(text):
            findings.append(Detection(start=match.start(), end=match.end(), entity_type="EMAIL", confidence=0.99, source="regex"))
        for match in self.EMAIL_PARTIAL_REDACTED.finditer(text):
            findings.append(Detection(start=match.start(), end=match.end(), entity_type="EMAIL", confidence=0.99, source="regex_partial_email"))
        for match in self.SOCIAL_URL.finditer(text):
            findings.append(Detection(start=match.start(), end=match.end(), entity_type="PERSONAL_URL", confidence=0.97, source="regex_social"))
        for match in self.SOCIAL_URL_CONTINUED.finditer(text):
            findings.append(Detection(start=match.start(), end=match.end(), entity_type="PERSONAL_URL", confidence=0.98, source="regex_social_continued"))
        for match in self.URL.finditer(text):
            val = match.group()
            if is_public_domain(val):
                continue
            if OrganizationDetector.COMPANY_DOMAIN.search(val):
                continue
            findings.append(Detection(start=match.start(), end=match.end(), entity_type="PERSONAL_URL", confidence=0.93, source="regex"))
        for match in self.DEV_PORTFOLIO_URL.finditer(text):
            val = match.group()
            if is_public_domain(val):
                continue
            findings.append(Detection(start=match.start(), end=match.end(), entity_type="PERSONAL_URL", confidence=0.91, source="regex_portfolio"))
        for match in self.PROFILE_URL_SPLIT.finditer(text):
            findings.append(Detection(start=match.start(), end=match.end(), entity_type="PERSONAL_URL", confidence=0.96, source="regex_profile_split"))
        for match in self.PHONE.finditer(text):
            digits = re.sub(r"\D", "", match.group())
            if 10 <= len(digits) <= 12:
                findings.append(Detection(start=match.start(), end=match.end(), entity_type="PHONE", confidence=0.92, source="regex"))
        for match in self.PHONE_LABELLED.finditer(text):
            value = match.group("value")
            digits = re.sub(r"\D", "", value)
            if 9 <= len(digits) <= 15:
                findings.append(Detection(start=match.start("value"), end=match.end("value"), entity_type="PHONE", confidence=0.92, source="regex_labelled"))
        for match in self.ID.finditer(text):
            value = match.group("value")
            compact = re.sub(r"[\s-]", "", value)
            is_national_id = compact.isdigit() and len(compact) in {9, 12}
            is_passport = bool(re.fullmatch(r"[A-Z]\d{6,15}", compact, re.I))
            if is_national_id or is_passport:
                findings.append(Detection(start=match.start("value"), end=match.end("value"), entity_type="NATIONAL_ID", confidence=0.99, source="regex"))
        for match in self.DOB.finditer(text):
            findings.append(Detection(start=match.start(1), end=match.end(1), entity_type="DOB", confidence=0.98, source="regex"))
        return findings
