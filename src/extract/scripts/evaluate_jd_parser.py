"""Run privacy-safe synthetic JD cases through the configured live parser."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_EXTRACT_ROOT = Path(__file__).resolve().parents[1]
_REPOSITORY_ROOT = _EXTRACT_ROOT.parents[1]
for _path in (str(_REPOSITORY_ROOT), str(_EXTRACT_ROOT / "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from jd_extraction.parser import JDParserBlocked, JDValidationError, normalize_jd_text  # noqa: E402


CASES: tuple[dict[str, Any], ...] = (
    {
        "id": "full_stack_conflicting_level",
        "text": """Senior Full-Stack Developer

Job Overview
We are looking for a Middle Full-Stack Developer.

Requirements
- 5+ years of professional full-stack development experience.
- Strong experience with at least 2 of the following: TypeScript, Python/Rust.
- Build RESTful APIs and frontend applications.
- Experience with Git and Linux CLI and shell scripting.
- Unit and integration testing.
- Good English communication skills.

Nice to have
- React, Kafka or WebSockets, Docker or Kubernetes.
- Experience with financial systems or trading domain.

Benefits
- Salary up to 50M VND and private insurance.
""",
        "required": ("REST", "frontend", "Git", "Linux", "testing"),
        "preferred": ("React", "Kafka", "WebSocket", "Docker", "Kubernetes"),
        "review": ("English", "Financial"),
        "experience": (5.0, "evidence_scoped"),
        "choices": ((2, ("TypeScript", "Python", "Rust")),),
        "conflict": True,
        "excluded": ("Salary", "insurance"),
    },
    {
        "id": "backend_language_and_education",
        "text": """Backend Engineer

Requirements
- At least 3 years of Java backend development experience.
- Spring Boot, REST APIs, PostgreSQL and SQL.
- Bachelor's degree in Computer Science or a related field.
- English TOEIC score of at least 700.
- Strong problem solving and teamwork.

Preferred
- AWS or Azure cloud experience.
- Docker and CI/CD.

Working hours
Monday to Friday, 08:00 to 17:00.
""",
        "required": ("Java", "Spring", "REST", "PostgreSQL", "SQL"),
        "preferred": ("AWS", "Azure", "Docker", "CI/CD"),
        "review": ("problem", "teamwork"),
        "experience": (3.0, "evidence_scoped"),
        "language_score": ("English", "TOEIC", 700.0),
        "education": ("Bachelor", "Computer Science"),
        "excluded": ("Monday", "08:00"),
    },
    {
        "id": "qa_non_numeric_experience",
        "text": """QA Engineer

Requirements
- 2 years of manual testing and API testing experience.
- Postman, SQL and Jira.
- Experience working with automation tools such as Selenium or Playwright is a plus.
- Collaborate well with product and engineering teams.

Benefits
Health insurance and annual company trip.
""",
        "required": ("manual testing", "API testing", "Postman", "SQL", "Jira"),
        "preferred": ("Selenium", "Playwright"),
        "review": ("Collaborate",),
        "experience": (2.0, "evidence_scoped"),
        "excluded": ("insurance", "trip"),
    },
    {
        "id": "data_analytics_choice_group",
        "text": """Data Analyst

Requirements
- At least 2 years of data analysis experience.
- Python, SQL and Statistics.
- At least 1 of the following: Power BI, Tableau, Looker.
- Bachelor's degree in Computer Science, Mathematics or Statistics.
- English B2.

Preferred
- E-commerce analytics experience.

Work location
Ho Chi Minh City.
Compensation
Negotiable.
""",
        "required": ("Python", "SQL", "Statistics"),
        "review": ("E-commerce",),
        "experience": (2.0, "evidence_scoped"),
        "choices": ((1, ("Power BI", "Tableau", "Looker")),),
        "education": ("Bachelor", "Computer Science"),
        "language_cefr": ("English", "B2"),
        "excluded": ("Ho Chi Minh", "Negotiable"),
    },
    {
        "id": "vi_qa_automation_istqb_toeic",
        "text": """Senior QA Engineer (Manual & Automation)

Mô tả công việc
- Phối hợp với đội phát triển để lập kế hoạch kiểm thử cho sản phẩm tài chính.

Yêu cầu ứng viên
- Tối thiểu 3 năm kinh nghiệm kiểm thử phần mềm (QA/QC).
- Thành thạo kiểm thử API với Postman và truy vấn SQL.
- Tốt nghiệp Đại học chuyên ngành Công nghệ thông tin hoặc Khoa học máy tính.
- Tiếng Anh TOEIC tối thiểu 650.
- Tư duy phân tích tốt, chủ động trong công việc.

Ưu tiên
- Có chứng chỉ ISTQB Foundation.
- Biết sử dụng Selenium hoặc Playwright.

Quyền lợi
- Thu nhập lên tới 35M VND, thưởng tháng 13, bảo hiểm sức khỏe.
- Liên hệ: hr@samplecorp.vn
""",
        "required": ("API", "Postman", "SQL"),
        "preferred": ("ISTQB", "Selenium", "Playwright"),
        "review": ("phân tích",),
        "experience": (3.0, "evidence_scoped"),
        "language_score": ("English", "TOEIC", 650.0),
        "education": ("Đại học", "Công nghệ thông tin"),
        "excluded": ("35M", "hr@samplecorp.vn", "bảo hiểm"),
    },
    {
        "id": "vi_business_analyst_banking",
        "text": """Chuyên viên Phân tích Nghiệp vụ (Business Analyst)

Trách nhiệm
- Thu thập yêu cầu nghiệp vụ và viết tài liệu SRS/BRD.

Yêu cầu công việc
- Ít nhất 2 năm kinh nghiệm ở vị trí IT Business Analyst.
- Sử dụng thành thạo SQL, Jira, Confluence và BPMN hoặc UML.
- Kỹ năng giao tiếp và giải quyết vấn đề tốt.
- Đọc hiểu tài liệu kỹ thuật bằng tiếng Anh.

Ưu tiên
- Có kinh nghiệm trong mảng ngân hàng số hoặc thanh toán điện tử.

Địa điểm làm việc
Quận Cầu Giấy, Hà Nội.
""",
        "required": ("SQL", "Jira", "Confluence"),
        "review": ("giao tiếp", "English"),
        "experience": (2.0, "evidence_scoped"),
        "excluded": ("Cầu Giấy", "Hà Nội"),
    },
    {
        "id": "mobile_flutter_react_native",
        "text": """Junior Mobile Application Developer

Requirements
- At least 1 year of mobile app development experience.
- At least 1 of the following: Flutter, React Native.
- Experience integrating RESTful APIs, Firebase, and Git.
- Strong teamwork and ownership mindset.

Nice to have
- Published apps on App Store or Google Play.
- GraphQL or WebSockets.

Compensation
Salary 15M - 22M VND, free lunch.
""",
        "required": ("REST", "Firebase", "Git"),
        "preferred": ("GraphQL", "WebSocket"),
        "review": ("teamwork",),
        "experience": (1.0, "evidence_scoped"),
        "choices": ((1, ("Flutter", "React Native")),),
        "excluded": ("15M", "lunch"),
    },
    {
        "id": "ai_ml_engineer_ielts",
        "text": """AI / Machine Learning Engineer

Requirements
- 2+ years of experience in Machine Learning or NLP.
- Proficient in Python, PyTorch, FastAPI, and Docker.
- Master's degree in Computer Science or Artificial Intelligence.
- English IELTS at least 6.5.

Preferred
- Experience with RAG, Vector Database, or Kubernetes.
- Strong research mindset.

Benefits
15 days annual leave, MacBook Pro provided.
""",
        "required": ("Python", "PyTorch", "FastAPI", "Docker"),
        "preferred": ("RAG", "Kubernetes"),
        "review": ("research",),
        "experience": (2.0, "evidence_scoped"),
        "language_score": ("English", "IELTS", 6.5),
        "education": ("Master", "Computer Science"),
        "excluded": ("annual leave", "MacBook"),
    },
    {
        "id": "frontend_react_nextjs_vi",
        "text": """Frontend Developer (ReactJS / NextJS)

Yêu cầu bắt buộc
- Tối thiểu 2 năm kinh nghiệm lập trình Frontend với ReactJS và TypeScript.
- Nắm vững HTML5, CSS3, Tailwind CSS và tích hợp RESTful API.
- Sử dụng thành thạo Git.
- Có khả năng làm việc nhóm trong môi trường Agile/Scrum.

Tiêu chí ưu tiên
- Có kinh nghiệm với NextJS hoặc Redux.
- Tiếng Anh giao tiếp cơ bản.

Chế độ đãi ngộ
Du lịch hàng năm, khám sức khỏe định kỳ.
""",
        "required": ("React", "TypeScript", "HTML", "CSS", "Tailwind", "REST", "Git"),
        "preferred": ("Next", "Redux"),
        "experience": (2.0, "evidence_scoped"),
        "excluded": ("Du lịch", "khám sức khỏe"),
    },
    {
        "id": "devops_cloud_aws_cert",
        "text": """Senior DevOps Engineer

Requirements
- At least 4 years of DevOps or SRE experience.
- Hands-on experience with AWS, Docker, Kubernetes, Terraform, and CI/CD pipelines.
- Linux system administration and Bash or Python scripting.
- Strong troubleshooting and communication skills.

Preferred
- AWS Certified Solutions Architect Associate or CKA certification.
- Monitoring with Prometheus and Grafana.

Working time
9:00 AM - 6:00 PM, hybrid working.
""",
        "required": ("AWS", "Docker", "Kubernetes", "Terraform", "CI/CD", "Linux"),
        "preferred": ("AWS Certified", "Prometheus", "Grafana"),
        "review": ("communication",),
        "experience": (4.0, "evidence_scoped"),
        "excluded": ("9:00 AM",),
    },
    {
        "id": "vi_choice_group_backend",
        "text": """Backend Software Engineer

Yêu cầu ứng viên
- Tối thiểu 3 năm kinh nghiệm phát triển hệ thống Backend.
- Thành thạo ít nhất 1 trong các ngôn ngữ sau: Golang, Java, Node.js.
- Kinh nghiệm làm việc với PostgreSQL, Redis và Docker.
- Chủ động, trách nhiệm cao trong công việc.

Ưu tiên
- Có kinh nghiệm thiết kế Microservices hoặc Kafka.

Thông tin liên hệ
Gửi CV về tuyendung@techsample.vn - Hotline: 0901234567
""",
        "required": ("PostgreSQL", "Redis", "Docker"),
        "preferred": ("Microservices", "Kafka"),
        "review": ("Chủ động",),
        "experience": (3.0, "evidence_scoped"),
        "choices": ((1, ("Golang", "Java", "Node.js")),),
        "excluded": ("tuyendung@techsample.vn", "0901234567"),
    },
    {
        "id": "manual_tester_fresher_no_years",
        "text": """Fresher Software Tester

Job Description
- Execute manual test cases for web and mobile products.

Requirements
- Bachelor's degree in Information Technology or Software Engineering.
- Knowledge of Software Testing Theory, Test Case Design, SQL, and Postman.
- Careful, detail-oriented, eager to learn.

Nice to have
- Familiarity with Jira and Git.
""",
        "required": ("Software Testing Theory", "Test Case Design", "SQL", "Postman"),
        "preferred": ("Jira", "Git"),
        "review": ("detail",),
        "education": ("Bachelor", "Information Technology"),
    },
)


def fold(value: object) -> str:
    return " ".join(str(value or "").casefold().replace("-", " ").split())


def requirement_text(requirement: dict[str, Any]) -> str:
    values = [
        requirement.get("name"), requirement.get("canonical_name"), requirement.get("domain"),
        requirement.get("language"), requirement.get("degree"), requirement.get("major"),
        *(requirement.get("alternatives") or []),
    ]
    return fold(" ".join(str(value) for value in values if value))


def missing_terms(text: str, expected: tuple[str, ...]) -> list[str]:
    return [term for term in expected if fold(term) not in text]


def compare(case: dict[str, Any], normalized: dict[str, Any]) -> dict[str, Any]:
    requirements = [item for item in normalized.get("requirements", []) if isinstance(item, dict)]
    required = fold(" ".join(requirement_text(item) for item in requirements if item.get("priority") == "required"))
    preferred = fold(" ".join(requirement_text(item) for item in requirements if item.get("priority") == "preferred"))
    review = fold(" ".join(str(item.get("text") or "") for item in normalized.get("review_requirements", []) if isinstance(item, dict)))
    all_text = f"{required} {preferred} {review}"
    missing: dict[str, list[str]] = {}
    for label, source, expected_terms in (
        ("required", required, case.get("required", ())),
        ("preferred", preferred, case.get("preferred", ())),
        ("review", review, case.get("review", ())),
    ):
        if absent := missing_terms(source, tuple(expected_terms)):
            missing[label] = absent
    failed: list[str] = []
    if case.get("experience"):
        years, scope = case["experience"]
        if not any(item.get("criterion") == "experience" and item.get("minimum_years") == years and item.get("experience_scope") == scope for item in requirements):
            failed.append(f"experience:{years}:{scope}")
    if case.get("language_score"):
        language, score_type, score = case["language_score"]
        if not any(item.get("criterion") == "languages" and fold(item.get("language")) == fold(language) and fold(item.get("score_type")) == fold(score_type) and item.get("minimum_score") == score for item in requirements):
            failed.append(f"language_score:{language}:{score_type}:{score:g}")
    if case.get("language_cefr"):
        language, cefr = case["language_cefr"]
        if not any(item.get("criterion") == "languages" and fold(item.get("language")) == fold(language) and fold(item.get("minimum_cefr")) == fold(cefr) for item in requirements):
            failed.append(f"language_cefr:{language}:{cefr}")
    education = fold(" ".join(requirement_text(item) for item in requirements if item.get("criterion") == "education"))
    if case.get("education") and (absent := missing_terms(education, case["education"])):
        missing["education"] = absent
    for count, options in case.get("choices", ()):
        expected_options = {fold(option).replace("golang", "go") for option in options}
        if not any(
            item.get("minimum_matches") == count
            and {fold(option).replace("golang", "go") for option in item.get("alternatives") or []} == expected_options
            for item in requirements
        ):
            failed.append(f"choice_group:{count}:{','.join(options)}")
    conflict = any(isinstance(item, dict) and item.get("reason_code") == "CONFLICTING_TARGET_LEVEL" for item in normalized.get("uncertain_fields", []))
    if case.get("conflict") and not conflict:
        failed.append("missing_conflicting_target_level_warning")
    failed.extend(f"excluded_content:{term}" for term in case.get("excluded", ()) if fold(term) in all_text)
    return {
        "case_id": case["id"], "passed": not missing and not failed,
        "missing_terms": missing, "failed_rules": failed,
        "summary": {"target_level": normalized.get("job_profile", {}).get("target_level"), "requirement_count": len(requirements), "review_requirement_count": len(normalized.get("review_requirements", [])), "conflicting_target_level": conflict},
        "actual": {
            "requirements": [
                {
                    "criterion": item.get("criterion"), "priority": item.get("priority"),
                    "name": item.get("canonical_name") or item.get("name"),
                    "minimum_years": item.get("minimum_years"),
                    "experience_scope": item.get("experience_scope"),
                    "language": item.get("language"), "minimum_cefr": item.get("minimum_cefr"),
                    "score_type": item.get("score_type"), "minimum_score": item.get("minimum_score"),
                    "alternatives": item.get("alternatives"), "minimum_matches": item.get("minimum_matches"),
                }
                for item in requirements
            ],
            "review_requirements": [
                item.get("text") for item in normalized.get("review_requirements", []) if isinstance(item, dict)
            ],
            "uncertain_fields": normalized.get("uncertain_fields", []),
        },
    }


def main() -> int:
    args = argparse.ArgumentParser(description="Evaluate the configured JD parser using synthetic cases")
    args.add_argument("--live", action="store_true", help="Call the configured LLM parser and consume API quota")
    args.add_argument("--output", type=Path, required=True, help="Local-only JSON report path")
    options = args.parse_args()
    if not options.live:
        args.error("--live is required")
    results: list[dict[str, Any]] = []
    for case in CASES:
        try:
            results.append(compare(case, normalize_jd_text(case["text"], source_type="synthetic_benchmark")))
        except (JDParserBlocked, JDValidationError, OSError) as exc:
            results.append({"case_id": case["id"], "passed": False, "error": f"{type(exc).__name__}: {exc}"})
    passed = sum(bool(result.get("passed")) for result in results)
    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "suite": "synthetic-jd-parser-v1", "total_cases": len(results), "passed_cases": passed, "failed_cases": len(results) - passed, "results": results}
    options.output.parent.mkdir(parents=True, exist_ok=True)
    options.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("suite", "total_cases", "passed_cases", "failed_cases")}, ensure_ascii=False))
    return 0 if not report["failed_cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
