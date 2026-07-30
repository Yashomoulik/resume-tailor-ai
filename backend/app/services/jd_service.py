import re
from collections import Counter


SKILL_PATTERNS = [
    # Languages
    "python", "java", "javascript", "typescript", "c++", "c#", "sql",
    "kotlin", "swift", "rust", "go", "scala", "ruby", "php", "r",

    # Mobile
    "android", "android sdk", "ios", "react native", "flutter", "xamarin",

    # Databases
    "postgresql", "mysql", "mongodb", "redis", "cassandra", "dynamodb",
    "sql server", "sqlite", "elasticsearch",

    # Frameworks / Backend
    "spring boot", "spring", "django", "flask", "fastapi", "node.js",
    "nodejs", "react", "angular", "vue", "express", "rails", "grpc",

    # Cloud / Infra
    "docker", "kubernetes", "aws", "azure", "gcp", "terraform", "linux",
    "bash", "jenkins", "github actions", "ci/cd", "git",

    # Data / AI
    "langchain", "faiss", "openai", "machine learning", "deep learning",
    "tensorflow", "pytorch", "scikit-learn", "rag", "vector database",
    "data pipelines", "airflow", "spark", "hadoop", "kafka", "rabbitmq",
    "etl", "data modeling",

    # API / Architecture
    "rest api", "rest apis", "graphql", "microservices", "distributed systems",
    "api development", "backend development", "websockets", "message queue",

    # Practices
    "testing", "unit testing", "debugging", "code reviews", "code evaluation",
    "agile", "oop", "design patterns", "cloud", "monitoring", "observability",
    "prometheus", "grafana", "celery", "technical writing", "documentation",
]


ROLE_HINT_WORDS = [
    "engineer", "developer", "consultant", "architect", "analyst", "programmer"
]

SECTION_MARKERS = {
    "requirements": [
        "requirements",
        "required",
        "basic qualifications",
        "minimum qualifications",
        "qualifications",
        "what you need",
        "skills required"
    ],
    "preferred": [
        "preferred",
        "preferred qualifications",
        "nice to have",
        "good to have",
        "bonus"
    ],
    "responsibilities": [
        "responsibilities",
        "what you'll do",
        "what you will do",
        "job duties",
        "in this role",
        "you will"
    ]
}

RESPONSIBILITY_VERBS = (
    "design", "develop", "build", "implement", "maintain", "create",
    "collaborate", "ensure", "participate", "troubleshoot", "debug",
    "integrate", "support", "optimize", "improve", "write", "review",
    "test", "deliver", "manage", "lead", "own", "analyze", "deploy"
)

STOPWORDS = {
    "and", "the", "with", "for", "you", "will", "our", "that", "this",
    "are", "have", "using", "from", "your", "job", "role", "team",
    "into", "their", "they", "them", "while", "across", "ability",
    "strong", "experience", "working", "including"
}


def _normalize_text(text: str) -> str:
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _clean_line(line: str) -> str:
    return re.sub(r"^[\-\*\u2022\s]+", "", line).strip()


def _split_lines(text: str) -> list[str]:
    return [line for line in (_clean_line(x) for x in text.splitlines()) if line]


def _split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def _extract_target_role(lines: list[str]) -> str:
    for line in lines[:10]:
        compact = line.strip(" :,-")
        lower = compact.lower()

        if 2 <= len(compact.split()) <= 10 and any(word in lower for word in ROLE_HINT_WORDS):
            return compact

    joined = " ".join(lines[:10])
    match = re.search(
        r"\b([A-Z][A-Za-z/&\-\s]{0,40}(Engineer|Developer|Consultant|Architect|Analyst|Programmer))\b",
        joined,
        re.IGNORECASE,
    )
    if match:
        return match.group(1).strip()

    return ""


def _extract_skills(text: str) -> list[str]:
    text_lower = text.lower()
    found = []

    for skill in SKILL_PATTERNS:
        pattern = r"\b" + re.escape(skill) + r"\b"
        if re.search(pattern, text_lower):
            normalized = skill.lower()
            if normalized == "rest apis":
                normalized = "rest api"
            if normalized == "nodejs":
                normalized = "node.js"
            found.append(normalized)

    ordered = []
    seen = set()
    for skill in found:
        if skill not in seen:
            seen.add(skill)
            ordered.append(skill)

    return ordered


def _find_section_blocks(paragraphs: list[str]) -> dict[str, list[str]]:
    result = {
        "requirements": [],
        "preferred": [],
        "responsibilities": [],
    }

    for paragraph in paragraphs:
        lower = paragraph.lower()
        for section_name, markers in SECTION_MARKERS.items():
            if any(marker in lower for marker in markers):
                result[section_name].append(paragraph)

    return result


def _extract_must_have_skills(skills: list[str], requirement_blocks: list[str], text: str) -> list[str]:
    source = "\n".join(requirement_blocks).lower().strip()
    if not source:
        source = text.lower()

    scored = []
    for skill in skills:
        score = 0
        if re.search(r"\b" + re.escape(skill) + r"\b", source):
            score += 2
        if re.search(r"(required|must have|minimum|qualification).{0,80}\b" + re.escape(skill) + r"\b", source):
            score += 3
        if re.search(r"\b" + re.escape(skill) + r"\b.{0,80}(required|must have|minimum|qualification)", source):
            score += 3
        if score > 0:
            scored.append((skill, score))

    scored.sort(key=lambda x: (-x[1], skills.index(x[0])))
    return [skill for skill, _ in scored[:10]]


def _extract_responsibilities(lines: list[str], paragraphs: list[str]) -> list[str]:
    candidates = []

    for line in lines:
        lower = line.lower()
        if lower.startswith(RESPONSIBILITY_VERBS):
            candidates.append(line)

    for paragraph in paragraphs:
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph.replace("\n", " ")):
            sentence = sentence.strip()
            if not sentence:
                continue
            lower = sentence.lower()
            if lower.startswith(RESPONSIBILITY_VERBS):
                candidates.append(sentence)

    cleaned = []
    seen = set()

    for item in candidates:
        item = re.sub(r"\s+", " ", item).strip()
        if len(item.split()) < 5:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)

    return cleaned[:6]


def _extract_emphasis_terms(text: str, skills: list[str]) -> list[str]:
    phrases = [
        "enterprise web applications",
        "application functionality",
        "application features",
        "clean scalable code",
        "code reviews",
        "continuous improvement",
        "performance",
        "quality",
        "testing",
        "debugging",
        "backend services",
        "api development",
        "cross-functional collaboration",
        "software upgrades"
    ]

    text_lower = text.lower()
    found = [phrase for phrase in phrases if phrase in text_lower]

    words = re.findall(r"[a-zA-Z][a-zA-Z\+\#\.]{2,}", text_lower)
    freq = Counter(words)

    extras = []
    for word, count in freq.most_common(40):
        if count >= 2 and word not in STOPWORDS and word not in skills:
            extras.append(word)

    merged = []
    seen = set()
    for item in found + extras:
        if item not in seen:
            seen.add(item)
            merged.append(item)

    return merged[:12]


def _extract_project_emphasis(keywords: list[str], responsibilities: list[str], emphasis_terms: list[str]) -> list[str]:
    signals = []

    project_priority_terms = [
        "backend development",
        "api development",
        "rest api",
        "spring boot",
        "python",
        "java",
        "sql",
        "testing",
        "debugging",
        "cloud",
        "microservices",
        "ci/cd",
        "docker",
        "distributed systems"
    ]

    for term in project_priority_terms:
        if term in keywords or term in emphasis_terms:
            signals.append(term)

    responsibility_text = " ".join(responsibilities).lower()
    if "code review" in responsibility_text:
        signals.append("code reviews")
    if "performance" in responsibility_text:
        signals.append("performance")
    if "quality" in responsibility_text:
        signals.append("quality")
    if "collaborate" in responsibility_text:
        signals.append("cross-functional collaboration")

    ordered = []
    seen = set()
    for item in signals:
        if item not in seen:
            seen.add(item)
            ordered.append(item)

    return ordered[:8]


def analyze_jd(jd_text: str) -> dict:
    if not jd_text or not jd_text.strip():
        return {
            "target_role": "",
            "keywords": [],
            "must_have_skills": [],
            "responsibilities": [],
            "emphasis_terms": [],
            "project_emphasis": [],
        }

    text = _normalize_text(jd_text)
    lines = _split_lines(text)
    paragraphs = _split_paragraphs(text)

    target_role = _extract_target_role(lines)
    keywords = _extract_skills(text)
    sections = _find_section_blocks(paragraphs)
    must_have_skills = _extract_must_have_skills(
        keywords,
        sections["requirements"],
        text,
    )
    responsibilities = _extract_responsibilities(lines, paragraphs)
    emphasis_terms = _extract_emphasis_terms(text, keywords)
    project_emphasis = _extract_project_emphasis(
        keywords,
        responsibilities,
        emphasis_terms,
    )

    return {
        "target_role": target_role,
        "keywords": keywords[:15],
        "must_have_skills": must_have_skills[:10],
        "responsibilities": responsibilities[:6],
        "emphasis_terms": emphasis_terms[:10],
        "project_emphasis": project_emphasis[:8],
    }