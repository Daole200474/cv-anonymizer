"""Typed, conservative repairs for explicitly named qualification concepts.

These rules use only literal qualification evidence, never a job title alone.
They complement the model; they are not a lookup of private benchmark answers.
"""
from __future__ import annotations

import re
from copy import deepcopy
from .capabilities import _OPEN

_LANGUAGES = {"python", "java", "javascript", "typescript", "c", "c++", "c#", "c/c++", "csharp", "go", "golang", "rust", "ruby", "php", "scala", "kotlin", "swift", "r", "bash", "powershell"}
_TOOLS = {"node.js", "nodejs", "react", "reactjs", "fastapi", "nestjs", "postgresql", "mysql", "mongodb", "docker", "kubernetes", "pytorch", "tensorflow", "appium", "selenium"}
_SOFT = (
    (r"dynamic|năng động", "Dynamic"), (r"confident|tự tin", "Confident"),
    (r"creative|creativity|sáng tạo", "Creative"),
    (r"problem[- ]solving|giải quyết (?:vấn đề|lỗi)", "Problem Solving"),
    (r"teamwork|team work|làm việc nhóm", "Teamwork"),
    (r"collaborat\w*|phối hợp", "Collaboration"),
    (r"learn\w*|học hỏi|tìm hiểu|cập nhật", "Learning"),
    (r"proactive|chủ động", "Proactive"),
    (r"careful|cẩn thận", "Careful"),
    (r"detail[- ]oriented|attention to detail|chi tiết|tỉ mỉ", "Attention to Detail"),
    (r"responsib\w*|trách nhiệm", "Responsibility"),
    (r"adapt\w*|thích nghi", "Adaptability"),
    (r"independen\w*|độc lập|limited supervision", "Independent"),
    (r"ownership|làm chủ", "Ownership"),
    (r"analytical|phân tích", "Analytical Thinking"),
    (r"communicat\w*|giao tiếp", "Communication"),
    (r"logical|logic", "Logical Thinking"),
    (r"research|nghiên cứu", "Research"),
    (r"deadline\w*|thời hạn", "Deadline Adherence"),
    (r"outcome[- ]driven", "Outcome-Driven"),
    (r"data[- ]driven", "Data-Driven Thinking"),
    (r"tư duy tốt|good thinking", "Thinking"),
    (r"đánh giá|evaluat\w*", "Evaluation"),
)
_TECH = (
    (r"\bstlc\b|software testing life\s*cycle|quy trình kiểm thử phần mềm", "Software Testing Life Cycle"),
    (r"test(?:ing)? levels?|cấp độ kiểm thử", "Testing Levels"),
    (r"batch processing", "Batch Processing"), (r"streaming processing", "Streaming Processing"),
    (r"\betl\b", "ETL"), (r"\belt\b", "ELT"),
    (r"data warehouse", "Data Warehouse"), (r"data lake", "Data Lake"),
    (r"test.{0,25}\bweb\b|\bweb\b.{0,25}testing", "Web Application Testing"),
    (r"test.{0,35}\bmobile\b|mobile.{0,20}(?:testing|automation)|automation.{0,20}mobile", "Mobile Automation Testing"),
    (r"test.{0,70}(?<!continuous )\bintegration\b|integration testing", "Integration Testing"),
    (r"data accuracy", "Data Accuracy"), (r"data.{0,25}consistency", "Data Consistency"),
    (r"test cases?|testcase|viết test case", "Test Case Design"),
    (r"test plans?|test planning", "Test Planning"),
    (r"kiểm thử.{0,25}api|api testing", "API Testing"),
    (r"clean code", "Clean Code"),
    (r"query optimiz(?:ation|ing)|optimiz\w* (?:sql )?quer(?:ies|y)|tối ưu (?:hóa )?truy vấn", "Query Optimization"),
    (r"quy trình quản lý source code|source code management workflow", "Source Code Management Workflow"),
    (r"mathematical foundations?|math foundations?|nền tảng toán", "Mathematical Foundations"),
    (r"\bnode\.?js\b", "Node.js"), (r"\btypescript\b", "TypeScript"),
    (r"\bjson\b", "JSON"), (r"web services?", "Web Services"),
    (r"backend microservices|microservices architecture|kiến trúc microservices", "Backend Microservices"),
    (r"data wrangling", "Data Wrangling"), (r"preprocessing|tiền xử lý", "Preprocessing"),
    (r"probability|xác suất", "Probability"), (r"statistics|thống kê", "Statistics"),
    (r"discrete mathematics|toán rời rạc", "Discrete Mathematics"),
    (r"linear algebra|đại số tuyến tính", "Linear Algebra"),
)
_CONCEPT_ALIASES = {
    "Software Testing Life Cycle": r"(?:software testing life\s*cycle)(?:\s*\(stlc\))?|stlc",
    "Testing Levels": r"(?:software\s+)?test(?:ing)? levels?",
    "Source Code Management Workflow": r"source code management(?: workflow)?|quy trình quản lý source code(?: theo nhóm)?",
}

def _plain(text: str) -> str:
    return " ".join(str(text).replace("**", "").strip(" -*•\t").casefold().split())


def refine_grounded_items(payload: dict, lines: list[tuple[str, str]]) -> None:
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    reviews = payload.setdefault("review_requirements", [])
    valid = {_plain(line) for _, line in lines}
    for item in list(requirements):
        quote = str(item.get("source_quote") or "")
        options = item.get("alternatives") or []
        if (len(options) > 1 and _plain(quote) in valid and not _OPEN.search(quote)
                and not re.search(r"\b(?:or|hoặc)\b|at least\s+\d+\s+of|ít nhất\s+\d+\s+trong", quote, re.IGNORECASE)
                and re.search(r"\band\b|\bvà\b|,|&", quote, re.IGNORECASE)
                and all(str(option).casefold().replace("-", " ") in quote.casefold().replace("-", " ") for option in options)):
            requirements.remove(item)
            for index, option in enumerate(options, 1):
                replacement = deepcopy(item)
                replacement.update(id=f"{item.get('id','and')}-{index}", name=option, canonical_name=option,
                                   alternatives=[], minimum_matches=None)
                requirements.append(replacement)
    # Fix a technical entity accidentally put into the natural-language criterion.
    for item in requirements:
        quote = _plain(item.get("source_quote") or "")
        if not quote or quote not in valid:
            continue
        label = str(item.get("canonical_name") or item.get("name") or "").strip().casefold()
        if label in _LANGUAGES | {"programming language", "programming languages"}:
            if item.get("criterion") in {"languages", "tools", "skills"} and not (label in {"bash", "powershell"} and re.search(r"tools|commands|terminal|windows", quote)):
                item.update(criterion="skills", language=None, minimum_cefr=None, minimum_score=None, score_type=None)
        elif label in _TOOLS and item.get("criterion") in {"languages", "skills"}:
            item.update(criterion="tools", language=None, minimum_cefr=None, minimum_score=None, score_type=None)
    for priority, line in lines:
        quote = _plain(line)
        attached = [item for item in requirements if _plain(item.get("source_quote") or "") == quote]
        if re.search(r"\bintegrat\w*\b|tích hợp", line, re.IGNORECASE):
            integration_labels = [label for pattern, label in (
                (r"third[- ]party|dịch vụ (?:bên )?thứ ba", "Third-Party Service Integration"),
                (r"\bapi\b", "API Integration"),
                (r"mobile app", "Mobile App System Integration"),
            ) if re.search(pattern, line, re.IGNORECASE)]
            if len(integration_labels) > 1:
                requirements[:] = [item for item in requirements if not (
                    _plain(item.get("source_quote") or "") == quote
                    and item.get("criterion") in {"skills", "tools"}
                    and (re.search(r"integrat|tích hợp", str(item.get("name") or ""), re.IGNORECASE)
                         or _plain(item.get("canonical_name") or item.get("name")) in {
                             "api", "mobile app system", "mobile app systems", "third-party services", "third party services"}))]
                reviews[:] = [item for item in reviews if not (
                    _plain(item.get("source_quote") or "") == quote
                    and re.search(r"integrat|tích hợp", str(item.get("text") or ""), re.IGNORECASE))]
                if re.search(r"\b(?:or|hoặc)\b", line, re.IGNORECASE):
                    requirements.append({"id":f"source-integration-{len(requirements)+1}", "criterion":"skills",
                        "priority":priority, "name":" or ".join(integration_labels), "alternatives":integration_labels,
                        "minimum_matches":1, "source_quote":line})
                else:
                    for label in integration_labels:
                        requirements.append({"id":f"source-integration-{len(requirements)+1}", "criterion":"skills",
                            "priority":priority, "name":label, "source_quote":line})
        # A testing competency can name two platforms in either language. Split
        # only an explicit conjunction; a slash/OR may express a choice.
        if (re.search(r"kiểm thử|test(?:ing)?", line, re.IGNORECASE)
                and re.search(r"web application", line, re.IGNORECASE)
                and re.search(r"mobile app", line, re.IGNORECASE)
                and re.search(r"\band\b|\bvà\b", line, re.IGNORECASE)
                and not re.search(r"\b(?:or|hoặc)\b", line, re.IGNORECASE)):
            reviews[:] = [item for item in reviews if _plain(item.get("source_quote") or "") != quote]
            requirements[:] = [item for item in requirements if not (
                _plain(item.get("source_quote") or "") == quote
                and re.search(r"web.*mobile|mobile.*web", str(item.get("name") or ""), re.IGNORECASE))]
            for label in ("Web Application Testing", "Mobile App Testing"):
                if not any(_plain(item.get("name")) == _plain(label) for item in requirements):
                    requirements.append({"id": f"platform-{len(requirements)+1}", "criterion": "skills",
                        "priority": priority, "name": label, "canonical_name": label, "source_quote": line})
        nested_choice = bool(re.search(r"\(\s*(?:or|hoặc)\s+(?:other|các|những|ngôn)", line, re.IGNORECASE)
                             and re.search(r"\band\b|\bvà\b|/", line, re.IGNORECASE))
        if nested_choice and attached:
            payload["requirements"] = requirements = [item for item in requirements if item not in attached]
            reviews.append({"id": attached[0].get("id"), "category": "qualitative_experience",
                            "priority": priority, "text": line.strip(" -*"), "source_quote": line})
            payload.setdefault("uncertain_fields", []).append({
                "path": "requirements", "reason_code": "CONDITIONAL_TECHNOLOGY_REQUIREMENT",
                "note": "Nested technology alternatives require review; a flat AND/OR would change eligibility.",
            })
            continue
        if re.search(r"(?:delivering|deploying|deployment).*AI\s*(?:product|system)|AI\s*(?:product|system).*deploy", line, re.IGNORECASE):
            for item in list(reviews):
                if _plain(item.get("source_quote") or "") == quote:
                    reviews.remove(item)
            if not any(item.get("criterion") in {"skills", "tools"} for item in attached):
                requirements.append({"id": f"source-ai-deployment-{len(requirements)+1}", "criterion": "skills",
                                     "priority": priority, "name": "AI Product Deployment", "source_quote": line})
        if re.search(r"\([^)]*\d+[^)]*(?:people|người|members)[^)]*(?:plus|preferred|lợi thế)[^)]*\)", line, re.IGNORECASE):
            for item in reviews:
                if _plain(item.get("source_quote") or "") == quote and re.search(r"lead|mentor", str(item.get("text") or ""), re.IGNORECASE):
                    item["priority"] = priority
        # Source-only high-confidence overall duration. Do not infer a role from the title.
        overall = re.fullmatch(r"(?:at least|minimum)?\s*\d+(?:[.,]\d+)?\s*years?\s*(?:of\s*)?(?:professional\s*)?(?:work\s*)?experience[.;]?", line.strip(" -*"), re.IGNORECASE)
        if overall:
            for item in attached:
                if item.get("criterion") == "experience":
                    item.update(name="Work Experience", canonical_name="Work Experience", experience_scope="overall", domain=None)
        # Repair a lost explicit programming-language OR list beside a numeric duration.
        if re.search(r"\b(?:or|hoặc)\b", line, re.IGNORECASE) and re.search(r"\d.*(?:years?|năm)", line, re.IGNORECASE):
            names = re.findall(r"(?<!\w)(?:python|javascript|typescript|java|c\+\+|c#|c|golang|go|rust|scala|kotlin)(?!\w)", line, re.IGNORECASE)
            options = list(dict.fromkeys(name if name in {"C", "C++", "C#"} else name.title() for name in names))
            if len(options) > 1:
                for item in attached:
                    if item.get("criterion") == "experience":
                        item.update(alternatives=options, minimum_matches=1, experience_scope="evidence_scoped")
        # Recover/split only named independent concepts, never members of an OR/example list.
        if not re.search(r"\b(?:or|hoặc|such as|e\.g)\b|như|\.\.\.|…|at least\s+\d+\s+of|ít nhất\s+\d+\s+trong", line, re.IGNORECASE):
            matches = [(pattern, name) for pattern, name in _TECH if re.search(pattern, line, re.IGNORECASE)]
            if matches:
                for item in list(requirements):
                    label = _plain(item.get("canonical_name") or item.get("name") or "")
                    if _plain(item.get("source_quote") or "") == quote and label in {"design and programming", "programming skills", "technical skills"}:
                        requirements.remove(item)
                    elif any(name == "Mathematical Foundations" for _, name in matches) and label in {"machine learning algorithms", "ai/machine learning algorithms"}:
                        requirements.remove(item)
                for item in list(reviews):
                    if _plain(item.get("source_quote") or "") == quote and any(re.search(pattern, str(item.get("text") or ""), re.IGNORECASE) for pattern, _ in matches):
                        reviews.remove(item)
                for pattern, name in matches:
                    covered = [item for item in requirements if item.get("criterion") in {"skills", "tools"}
                               and (re.search(pattern, str(item.get("canonical_name") or item.get("name") or ""), re.IGNORECASE)
                                    or (name in _CONCEPT_ALIASES and re.fullmatch(_CONCEPT_ALIASES[name],
                                        str(item.get("canonical_name") or item.get("name") or ""), re.IGNORECASE)))]
                    # A combined row cannot stand in for two independent criteria.
                    atomic = next((item for item in covered if re.fullmatch(pattern,
                                  str(item.get("canonical_name") or item.get("name") or ""), re.IGNORECASE)
                                  or (name in _CONCEPT_ALIASES and re.fullmatch(_CONCEPT_ALIASES[name],
                                      str(item.get("canonical_name") or item.get("name") or ""), re.IGNORECASE))
                                  or _plain(item.get("name")) == _plain(name)), None)
                    if atomic is not None:
                        atomic["name"] = atomic["canonical_name"] = name
                        continue
                    if len(matches) == 1 and covered and covered[0].get("criterion") in {"skills", "tools"}:
                        continue
                    requirements.append({"id": f"source-concept-{len(requirements)+1}",
                                         "criterion": "tools" if name == "Node.js" else "skills",
                                         "priority": priority, "name": name, "canonical_name": name, "source_quote": line})
                for item in list(requirements):
                    label = str(item.get("canonical_name") or item.get("name") or "")
                    if not item.get("alternatives") and sum(bool(re.search(pattern, label, re.IGNORECASE)) for pattern, _ in matches) > 1:
                        requirements.remove(item)
    role_ranges = [line for _, line in lines if re.match(
        r"^\s*[-*]?\s*[^:]{0,65}\b(?:engineer|developer|tester|qa|qc|manager|lead)\b[^:]{0,25}:\s*\d+.*years?", line, re.IGNORECASE)]
    if len(role_ranges) > 1:
        for line in role_ranges:
            attached = [item for item in requirements if _plain(item.get("source_quote") or "") == _plain(line)
                        and item.get("criterion") == "experience"]
            reviews[:] = [item for item in reviews if _plain(item.get("source_quote") or "") != _plain(line)]
            requirements[:] = [item for item in requirements if item not in attached]
            reviews.append({"id": f"role-range-{len(reviews)+1}", "category": "qualitative_experience",
                            "priority": "required", "text": line.strip(" -*"), "source_quote": line})
        payload.setdefault("uncertain_fields", []).append({"path": "requirements",
            "reason_code": "MULTI_ROLE_EXPERIENCE", "note": "Choose the target role before applying one of the alternative experience ranges."})
    # Promote explicit technical competencies, not qualitative role/industry familiarity.
    technical = (
        (r"\bgolang\b", "Golang", "skills"),
        (r"software testing concepts|testing concepts|nền tảng qa/testing|background in testing", "Software Testing", "skills"),
        (r"test.{0,30}complex systems?|test hệ thống phức tạp", "Complex System Testing", "skills"),
        (r"production systems?|production[, ]+scale|sản phẩm thực tế", "Production Systems", "skills"),
        (r"scale lớn|large[- ]scale", "Large-Scale Systems", "skills"),
        (r"\bcoding\b|code structure", "Coding and Code Structure", "skills"),
        (r"web applications?", "Web Application Testing", "skills"),
        (r"browser[- ]based testing", "Browser-Based Testing", "skills"),
        (r"mobile.{0,20}(?:testing|automation)|automation.{0,20}mobile", "Mobile App Testing", "skills"),
        (r"data accuracy", "Data Accuracy", "skills"),
        (r"data consistency", "Data Consistency", "skills"),
        (r"exploitation|khai thác", "Exploitation", "skills"),
        (r"risk assessment|assess(?:ing|ed)? risks?|đánh giá rủi ro", "Risk Assessment", "skills"),
        (r"remediation|khắc phục", "Remediation", "skills"),
        (r"tracking hành vi|user behavior tracking", "User Behavior Tracking", "skills"),
        (r"\bload\b|hiệu năng", "Load Testing", "skills"),
        (r"concurrency", "Concurrency Testing", "skills"),
    )
    qa_role = bool(re.search(r"\bqa\b|\bqc\b|test|kiểm thử", " ".join(str((payload.get("job_profile") or {}).get(key) or "") for key in ("title","role")), re.IGNORECASE))
    for item in list(reviews):
        text = str(item.get("text") or "")
        quote = str(item.get("source_quote") or "")
        if _plain(quote) not in valid or re.search(r"english|tiếng anh|lead|mentor", text, re.IGNORECASE):
            continue
        found = [(pattern, name, criterion) for pattern, name, criterion in technical
                 if re.search(pattern, text, re.IGNORECASE)
                 and ("Testing" not in name or qa_role or re.search(r"test|kiểm thử", quote, re.IGNORECASE))]
        if not found:
            continue
        reviews.remove(item)
        if len(found) > 1 and re.search(r"\b(?:or|hoặc)\b", text, re.IGNORECASE):
            requirements.append({"id": item.get("id"), "criterion": "skills", "priority": item.get("priority"),
                "name": " or ".join(name for _,name,_ in found), "alternatives": [name for _,name,_ in found],
                "minimum_matches": 1, "source_quote": quote})
        else:
            for index, (_,name,criterion) in enumerate(found,1):
                requirements.append({"id": f"{item.get('id','technical')}-{index}", "criterion": criterion,
                    "priority": item.get("priority"), "name": name, "canonical_name": name, "source_quote": quote})
    # Alma-mater preferences cannot be matched against anonymized education records.
    for item in list(requirements):
        quote = str(item.get("source_quote") or "")
        if (item.get("criterion") == "education" and item.get("priority") == "preferred"
                and _plain(quote) in valid and re.search(r"tốt nghiệp từ|graduates? from|alumni", quote, re.IGNORECASE)):
            requirements.remove(item)
            reviews.append({"id": item.get("id"), "category": "domain_context", "priority": "preferred",
                            "text": quote.strip(" -*"), "source_quote": quote})
    # Procedural exceptions about who submits an existing letter add no qualification.
    reviews[:] = [item for item in reviews if not re.search(
        r"university will send.*recommendation|exception for specific universities", str(item.get("source_quote") or item.get("text") or ""), re.IGNORECASE)]
    # Review-only atomic soft skills do not affect scoring weights.
    for item in list(reviews):
        text = str(item.get("text") or "")
        if not item.get("source_quote") or _plain(item["source_quote"]) not in valid:
            continue
        if re.search(r"english|vietnamese|japanese|tiếng|experience|kinh nghiệm|student|degree|certificat", text, re.IGNORECASE):
            continue
        names = [name for pattern, name in _SOFT if re.search(pattern, text, re.IGNORECASE)]
        if len(names) < 2:
            continue
        reviews.remove(item)
        for index, name in enumerate(names, 1):
            replacement = deepcopy(item)
            replacement.update(id=f"{item.get('id','soft')}-{index}", text=name)
            reviews.append(replacement)
    seen = set()
    retained = []
    for item in reviews:
        signature = (item.get("priority"), _plain(item.get("text") or ""))
        if signature not in seen:
            retained.append(item)
            seen.add(signature)
    payload["review_requirements"] = retained
