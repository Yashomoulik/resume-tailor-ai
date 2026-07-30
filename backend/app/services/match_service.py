import re


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _tokenize(text: str) -> set[str]:
    text = _normalize_text(text)
    return set(re.findall(r"[a-zA-Z][a-zA-Z0-9\+\#\./-]*", text))


def _contains_phrase(text: str, phrase: str) -> bool:
    return _normalize_text(phrase) in _normalize_text(text)


# ---------------------------------------------------------------------------
# Resume flattening helpers
#
# The resume_data schema produced by latex_service.parse_latex_resume is:
# {
#   "name": str,
#   "email": str,
#   "phone": str,
#   "location": str,
#   "linkedin": str,
#   "github": str,
#   "summary": str,
#   "experience": [{"title": str, "company": str, "dates": str, "bullets": [str]}],
#   "projects":   [{"name": str, "tech": str, "bullets": [str]}],
#   "skills":     [str],
#   "education":  [{"degree": str, "dates": str, "school": str, "details": str}],
# }
# ---------------------------------------------------------------------------

def flatten_resume_text(resume_data: dict) -> str:
    """Produce a single string of all resume content for phrase-level matching."""
    parts: list[str] = []

    summary = resume_data.get("summary", "")
    if summary:
        parts.append(summary)

    for skill in resume_data.get("skills", []):
        if skill:
            parts.append(str(skill))

    for exp in resume_data.get("experience", []):
        parts.append(exp.get("title", ""))
        parts.append(exp.get("company", ""))
        parts.append(exp.get("dates", ""))
        for bullet in exp.get("bullets", []):
            parts.append(bullet)

    for proj in resume_data.get("projects", []):
        parts.append(proj.get("name", ""))
        parts.append(proj.get("tech", ""))
        for bullet in proj.get("bullets", []):
            parts.append(bullet)

    for edu in resume_data.get("education", []):
        parts.append(edu.get("degree", ""))
        parts.append(edu.get("school", ""))

    return " ".join(p for p in parts if p)


def flatten_resume_keywords(resume_data: dict) -> list[str]:
    text = flatten_resume_text(resume_data)
    return sorted(_tokenize(text))


def _split_resume_sections(resume_data: dict) -> dict:
    """Split the resume into section-level strings for weighted matching."""
    summary = resume_data.get("summary", "") or ""

    skills_text = " ".join(str(s) for s in resume_data.get("skills", []) if s)

    experience_lines: list[str] = []
    for exp in resume_data.get("experience", []):
        experience_lines.append(exp.get("title", ""))
        experience_lines.append(exp.get("company", ""))
        experience_lines.extend(exp.get("bullets", []))

    project_lines: list[str] = []
    for proj in resume_data.get("projects", []):
        project_lines.append(proj.get("name", ""))
        project_lines.append(proj.get("tech", ""))
        project_lines.extend(proj.get("bullets", []))

    return {
        "summary": summary,
        "skills": skills_text,
        "experience": " ".join(l for l in experience_lines if l),
        "projects": " ".join(l for l in project_lines if l),
    }


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------

def _keyword_evidence_score(keyword: str, sections: dict) -> int:
    score = 0
    if _contains_phrase(sections["summary"], keyword):
        score += 1
    if _contains_phrase(sections["skills"], keyword):
        score += 2
    if _contains_phrase(sections["experience"], keyword):
        score += 2
    if _contains_phrase(sections["projects"], keyword):
        score += 1
    return score


def _partial_list_score(items: list[str], text: str, max_points: int) -> dict:
    if not items:
        return {"score": 0, "coverage": 0, "matched": [], "missing": []}

    matched = []
    missing = []
    text_tokens = _tokenize(text)

    for item in items:
        if _contains_phrase(text, item):
            matched.append(item)
            continue

        item_tokens = _tokenize(item)
        if not item_tokens:
            continue

        overlap = len(item_tokens & text_tokens)
        ratio = overlap / len(item_tokens)

        if ratio >= 0.6:
            matched.append(item)
        else:
            missing.append(item)

    coverage = round((len(matched) / len(items)) * 100)
    score = round(max_points * (len(matched) / len(items)))

    return {
        "score": score,
        "coverage": coverage,
        "matched": matched,
        "missing": missing,
    }


# ---------------------------------------------------------------------------
# Public match functions
# ---------------------------------------------------------------------------

def compute_keyword_match(jd_keywords: list[str], resume_data: dict) -> dict:
    if not jd_keywords:
        return {
            "score": 0,
            "coverage": 0,
            "matched_keywords": [],
            "missing_keywords": [],
        }

    sections = _split_resume_sections(resume_data)
    matched = []
    missing = []

    for keyword in jd_keywords:
        evidence = _keyword_evidence_score(keyword, sections)
        if evidence >= 2:
            matched.append(keyword)
        else:
            missing.append(keyword)

    coverage = round((len(matched) / len(jd_keywords)) * 100)
    score = round(25 * (len(matched) / len(jd_keywords)))

    return {
        "score": score,
        "coverage": coverage,
        "matched_keywords": matched,
        "missing_keywords": missing,
    }


def compute_must_have_match(must_have_skills: list[str], resume_text: str) -> dict:
    result = _partial_list_score(must_have_skills, resume_text, 35)
    return {
        "score": result["score"],
        "coverage": result["coverage"],
        "matched_must_haves": result["matched"],
        "missing_must_haves": result["missing"],
    }


def compute_responsibility_match(responsibilities: list[str], resume_text: str) -> dict:
    if not responsibilities:
        return {
            "responsibility_score": 0,
            "matched_responsibilities": [],
            "missing_responsibilities": [],
            "total_responsibilities": 0,
            "coverage": 0,
        }

    matched = []
    missing = []
    resume_tokens = _tokenize(resume_text)

    for line in responsibilities:
        line_tokens = _tokenize(line)
        if not line_tokens:
            continue

        overlap = len(line_tokens & resume_tokens)
        ratio = overlap / len(line_tokens)

        if ratio >= 0.45:
            matched.append(line)
        else:
            missing.append(line)

    score = round((len(matched) / len(responsibilities)) * 30)

    return {
        "responsibility_score": score,
        "matched_responsibilities": matched,
        "missing_responsibilities": missing,
        "total_responsibilities": len(responsibilities),
        "coverage": round((len(matched) / len(responsibilities)) * 100),
    }


def compute_seniority_alignment(jd_seniority: str, resume_data: dict, resume_text: str) -> dict:
    jd_seniority = (jd_seniority or "unknown").lower()
    # Use the flat "experience" list directly
    experience_entries = resume_data.get("experience", [])
    total_roles = len(experience_entries)

    inferred_resume_level = "unknown"
    years = 0
    match = re.search(r"(\d+)\+?\s+years", _normalize_text(resume_text))
    if match:
        years = int(match.group(1))

    if years >= 5 or total_roles >= 5:
        inferred_resume_level = "senior"
    elif years >= 2 or total_roles >= 3:
        inferred_resume_level = "mid-level"
    elif total_roles >= 1:
        inferred_resume_level = "junior"

    if jd_seniority == "unknown":
        score = 6
        aligned = True
    elif jd_seniority in ["junior", "entry-level", "entry level", "graduate", "new grad"]:
        score = 10 if inferred_resume_level in ["junior", "mid-level"] else 7
        aligned = inferred_resume_level in ["junior", "mid-level"]
    elif jd_seniority in ["mid", "mid-level", "intermediate"]:
        score = 10 if inferred_resume_level == "mid-level" else 6
        aligned = inferred_resume_level == "mid-level"
    elif jd_seniority in ["senior", "staff", "lead", "principal"]:
        score = 10 if inferred_resume_level == "senior" else 4
        aligned = inferred_resume_level == "senior"
    else:
        score = 6
        aligned = True

    return {
        "jd_seniority": jd_seniority,
        "resume_inferred_seniority": inferred_resume_level,
        "aligned": aligned,
        "score": score,
    }


def generate_recommendations(
    keyword_result: dict,
    must_have_result: dict,
    responsibility_result: dict,
    seniority_result: dict,
) -> list[str]:
    recs = []

    if keyword_result["coverage"] >= 80:
        recs.append("Strong keyword alignment with the JD.")
    elif keyword_result["coverage"] >= 60:
        recs.append("Moderate keyword alignment. Add missing JD keywords where truthful.")
    else:
        recs.append("Low keyword alignment. Resume needs targeted rewriting for this role.")

    if must_have_result["missing_must_haves"]:
        recs.append(
            "Missing important required skills or phrases: "
            + ", ".join(must_have_result["missing_must_haves"][:8])
        )

    if responsibility_result["coverage"] < 60:
        recs.append("Your resume bullets do not reflect enough of the job responsibilities yet.")

    if keyword_result["missing_keywords"]:
        recs.append(
            "Consider incorporating these missing keywords where truthful: "
            + ", ".join(keyword_result["missing_keywords"][:10])
        )

    if not seniority_result["aligned"]:
        recs.append("Resume experience level may not clearly align with the JD seniority.")

    return recs


# ---------------------------------------------------------------------------
# Strategic gap analysis
# ---------------------------------------------------------------------------

# Domain pivot mappings: when a critical JD skill is missing, suggest how to
# reframe existing experience rather than fabricating new skills.
_PIVOT_HINTS: list[tuple[set[str], str]] = [
    (
        {"android", "kotlin", "mobile", "ios", "swift"},
        "Reframe Java OOP, object-oriented design, and application-layer experience "
        "to emphasize patterns that translate directly to mobile development.",
    ),
    (
        {"machine learning", "tensorflow", "pytorch", "deep learning", "neural"},
        "Highlight LangChain, RAG pipelines, model evaluation, and AI system design "
        "as applied ML engineering experience.",
    ),
    (
        {"kubernetes", "k8s", "helm", "container orchestration"},
        "Reframe Docker and CI/CD pipeline work to emphasize container lifecycle "
        "management and deployment reliability principles.",
    ),
    (
        {"graphql"},
        "Reframe REST API design experience to highlight API contract design, "
        "schema management, and client-driven querying concepts.",
    ),
    (
        {"code review", "code evaluation", "code quality", "writing clarity"},
        "Emphasize existing code review, validation tooling, and technical writing "
        "experience as direct evidence of code evaluation skills.",
    ),
]


def compute_strategic_gaps(resume_data: dict, jd_analysis: dict) -> dict:
    """
    Compare JD requirements against the resume to identify:
    - Skills the JD requires that are completely absent from the resume
    - Pivot advice for adjacent skills that can be reframed
    - Emphasis terms from the JD that should be woven into rewrites
    """
    resume_text_lower = flatten_resume_text(resume_data).lower()
    resume_skills_lower = {s.lower() for s in resume_data.get("skills", [])}

    # Combine keywords and must-have skills as the priority signal set
    all_jd_requirements = list(dict.fromkeys(
        jd_analysis.get("must_have_skills", []) + jd_analysis.get("keywords", [])
    ))

    critical_missing: list[str] = []
    for req in all_jd_requirements:
        req_lower = req.lower()
        # A requirement is "missing" if it appears in neither the skills list
        # nor anywhere in the full resume text
        if req_lower not in resume_skills_lower and req_lower not in resume_text_lower:
            critical_missing.append(req)

    # Generate pivot hints for domain gaps
    pivot_hints: list[str] = []
    missing_set = {m.lower() for m in critical_missing}
    for domain_terms, hint in _PIVOT_HINTS:
        if domain_terms & missing_set:  # any overlap
            pivot_hints.append(hint)

    # JD emphasis terms the rewrite should weave in
    emphasis_upgrade = jd_analysis.get("emphasis_terms", [])[:6]

    return {
        "critical_missing": critical_missing[:8],
        "pivot_hints": pivot_hints,
        "emphasis_upgrade": emphasis_upgrade,
    }


def match_resume_to_jd(resume_data: dict, jd_analysis: dict) -> dict:
    resume_text = flatten_resume_text(resume_data)

    keyword_result = compute_keyword_match(
        jd_analysis.get("keywords", []),
        resume_data,
    )

    must_have_result = compute_must_have_match(
        jd_analysis.get("must_have_skills", []),
        resume_text,
    )

    responsibility_result = compute_responsibility_match(
        jd_analysis.get("responsibilities", []),
        resume_text,
    )

    seniority_result = compute_seniority_alignment(
        jd_analysis.get("seniority", "unknown"),
        resume_data,
        resume_text,
    )

    overall_score = (
        keyword_result["score"]
        + must_have_result["score"]
        + responsibility_result["responsibility_score"]
        + seniority_result["score"]
    )

    if must_have_result["missing_must_haves"]:
        overall_score -= min(10, len(must_have_result["missing_must_haves"]) * 2)

    overall_score = max(0, min(100, round(overall_score)))

    recommendations = generate_recommendations(
        keyword_result,
        must_have_result,
        responsibility_result,
        seniority_result,
    )

    strategic_gaps = compute_strategic_gaps(resume_data, jd_analysis)

    return {
        "score": overall_score,
        "overall_score": overall_score,
        "keyword_coverage": keyword_result["coverage"],
        "must_have_score": must_have_result["coverage"],
        "responsibility_score": responsibility_result["coverage"],
        "seniority_score": seniority_result["score"] * 10,
        "matched_keywords": keyword_result["matched_keywords"],
        "missing_keywords": keyword_result["missing_keywords"],
        "matched_must_haves": must_have_result["matched_must_haves"],
        "missing_must_haves": must_have_result["missing_must_haves"],
        "matched_responsibilities": len(responsibility_result["matched_responsibilities"]),
        "total_responsibilities": responsibility_result["total_responsibilities"],
        "jd_seniority": seniority_result["jd_seniority"],
        "resume_inferred_seniority": seniority_result["resume_inferred_seniority"],
        "recommendations": recommendations,
        "strategic_gaps": strategic_gaps,
    }