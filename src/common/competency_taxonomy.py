"""Shared, explicit technology/concept taxonomy for newly normalized CVs and JDs."""
from copy import deepcopy


_TOOLS = (
    "JavaScript", "TypeScript", "Python", "Java", "C", "C++", "C#", "Go", "Rust", "Kotlin",
    "Swift", "PHP", "Ruby", "Dart", "R", "Scala", "HTML", "CSS", "SQL", "Node.js", "Deno",
    "React", "Vue.js", "Angular", "Next.js", "NestJS", "Express.js", "Spring", "Spring Boot",
    ".NET", "ASP.NET", "Django", "Flask", "FastAPI", "Fiber", "sqlx", "Flutter", "Laravel",
    "PostgreSQL", "MySQL", "MariaDB", "SQL Server", "SQLite", "Oracle", "MongoDB", "Redis",
    "Cassandra", "Neo4j", "Elasticsearch", "Docker", "Kubernetes", "Linux", "Git", "GitHub",
    "GitLab", "Jenkins", "GitHub Actions", "GitLab CI", "CircleCI", "Drone CI", "Azure DevOps",
    "AWS", "Azure", "Google Cloud Platform", "Terraform", "Ansible", "Prometheus", "Grafana",
    "Kafka", "RabbitMQ", "Postman", "Insomnia", "Swagger", "Jira", "Trello", "Linear",
    "Confluence", "Figma", "Selenium", "Playwright", "Cypress", "JUnit", "TestNG", "pytest",
    "ChatGPT", "Gemini", "Claude", "Cursor", "GitHub Copilot", "Microsoft Excel", "Microsoft Word",
    "MS Office", "CI/CD Tool", "Cloud Platform", "Relational Database", "Backend Framework",
    "Frontend Framework", "Programming Assistant", "AI Coding Tools", "AI Tools",
)
_SKILLS = (
    "System Design", "Test Design", "Test Case Design", "Requirement Analysis", "OOP", "SOLID",
    "Performance Optimization", "SQL Querying", "Query Optimization", "Microservices", "Clean Architecture",
    "Clean Code", "RESTful API", "API Testing", "Functional Testing", "Integration Testing",
    "Regression Testing", "Software Testing", "Test Planning", "Test Automation", "Agile", "Scrum",
    "Software Testing Life Cycle", "Software Development Life Cycle", "CI/CD", "Web Security",
)
_ALIASES = {
    "js": "JavaScript", "ts": "TypeScript", "golang": "Go", "reactjs": "React", "react.js": "React",
    "nodejs": "Node.js", "node": "Node.js", "vue": "Vue.js", "vuejs": "Vue.js", "nextjs": "Next.js",
    "express": "Express.js", "nestjs": "NestJS", "postgres": "PostgreSQL", "mssql": "SQL Server",
    "microsoft sql server": "SQL Server", "k8s": "Kubernetes", "gcp": "Google Cloud Platform",
    "amazon web services": "AWS", "excel": "Microsoft Excel", "word": "Microsoft Word",
    "cicd": "CI/CD", "ci cd": "CI/CD", "ci cd tool": "CI/CD Tool",
    "rest api": "RESTful API", "rest apis": "RESTful API", "restful apis": "RESTful API",
}
_TERMS = {name.casefold(): (name, "tools") for name in _TOOLS}
_TERMS.update({name.casefold(): (name, "skills") for name in _SKILLS})


def competency(name: object) -> tuple[str, str | None]:
    """Return an exact known classification; never infer a product from a sentence."""
    text = " ".join(str(name or "").strip().split())
    canonical = _ALIASES.get(text.casefold(), text)
    return _TERMS.get(canonical.casefold(), (canonical, None))


def technology_spellings() -> dict[str, str]:
    result = {name: name for name in _TOOLS if len(name) > 1}
    result.update({alias: target for alias, target in _ALIASES.items() if competency(target)[1] == "tools" and len(alias) > 1})
    return result


def normalize_cv_competencies(skills: dict) -> tuple[list[dict], list[dict]]:
    groups: dict[str, list[dict]] = {"skills": [], "tools": []}
    seen: dict[tuple[str, str], dict] = {}
    for key, default in (("technical_skills", "skills"), ("tools", "tools")):
        for raw in skills.get(key) or []:
            item = deepcopy(raw)
            name, kind = competency(item.get("canonical_name") or item.get("name"))
            kind = kind or default
            item["canonical_name"] = name
            signature = (kind, name.casefold())
            if signature in seen:
                previous = seen[signature]
                previous["evidence_ids"] = sorted(set(previous.get("evidence_ids") or []) | set(item.get("evidence_ids") or []))
            else:
                groups[kind].append(item)
                seen[signature] = item
    return groups["skills"], groups["tools"]
