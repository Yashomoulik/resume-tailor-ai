"""
rewrite_agent_service.py

Architecture: ONE batch LLM call rewrites all bullets simultaneously.
              A deterministic post-processor then fixes mechanical issues.

Old: 14 individual LLM calls (~8 minutes)
New: 1 batch LLM call + deterministic post-processing (~60-90 seconds)
"""
import json
import re
from typing import Any

from app.services.ollama_service import chat_json
from app.services.bullet_postprocessor import (
    process_all_bullets,
    process_bullet,
    ensure_terminal_period,
)


BANNED_GENERIC_PHRASES = [
    "results driven", "highly motivated", "dynamic professional",
    "proven track record", "leveraged technologies", "optimized solutions",
    "worked on various", "responsible for", "seamless integration",
    "existing infrastructure", "cross functional teams",
]


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def _safe_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _word_count(text: str) -> int:
    return len([w for w in _clean_text(text).split() if w])


def _sanitize_summary(text: str, fallback: str) -> str:
    """Clean a summary: trim to ≤55 words, reject generic phrases."""
    text = _clean_text(text)
    fallback = _clean_text(fallback)

    if not text:
        return ensure_terminal_period(fallback)

    words = text.split()
    if len(words) > 55:
        text = " ".join(words[:55]).rstrip(",;:. ") + "."

    lowered = text.lower()
    if any(p in lowered for p in ["results driven", "highly motivated", "dynamic", "proven track record"]):
        return ensure_terminal_period(fallback)

    return ensure_terminal_period(text)

    return ensure_terminal_period(text)


def _extract_resume_skills(resume_data: dict) -> list[str]:
    return [_clean_text(s) for s in resume_data.get("skills", []) if _clean_text(s)]


def _gaps_text(strategic_gaps: dict | None) -> str:
    if not strategic_gaps:
        return "No gap analysis."
    parts = []
    missing = strategic_gaps.get("critical_missing", [])
    if missing:
        parts.append(f"Critical JD requirements absent from resume: {', '.join(missing[:6])}")
    for hint in strategic_gaps.get("pivot_hints", []):
        parts.append(f"Pivot: {hint}")
    emphasis = strategic_gaps.get("emphasis_upgrade", [])
    if emphasis:
        parts.append(f"Emphasize: {', '.join(emphasis[:4])}")
    return "\n".join(parts) or "No significant gaps."


# ---------------------------------------------------------------------------
# Batch rewrite prompt — sends ALL bullets in ONE call
# ---------------------------------------------------------------------------

def _build_batch_prompt(
    resume_data: dict,
    jd_analysis: dict,
    strategic_gaps: dict | None = None,
) -> str:
    summary = _clean_text(resume_data.get("summary", ""))

    exp_items = []
    for i, entry in enumerate(resume_data.get("experience", [])):
        title = _clean_text(entry.get("title", ""))
        company = _clean_text(entry.get("company", ""))
        for j, bullet in enumerate(entry.get("bullets", [])):
            exp_items.append({
                "id": f"exp_{i}_{j}",
                "entry": f"{title} at {company}",
                "original": _clean_text(bullet),
            })

    proj_items = []
    for i, entry in enumerate(resume_data.get("projects", [])):
        name = _clean_text(entry.get("name", ""))
        for j, bullet in enumerate(entry.get("bullets", [])):
            proj_items.append({
                "id": f"proj_{i}_{j}",
                "entry": name,
                "original": _clean_text(bullet),
            })

    bullets_json = json.dumps(
        {"experience": exp_items, "projects": proj_items},
        indent=2,
    )

    return f"""
Role: You are a brutal, highly technical Engineering Hiring Manager and ATS Optimization Expert. Your task is to write strictly formatted, grammatically perfect resume bullet points that perfectly balance deep technical execution with clear business impact.

Task: Generate resume sections tailored to the provided Job Description (JD).

Strict Constraints:
- Complete Sentences Only: Never truncate a sentence. Every bullet point must end with a period. Aim for 1 to 2 lines per bullet, but prioritize complete, coherent thoughts over strict word counts.
- Perfect Grammar: Use standard English grammar. You MUST use hyphens for compound adjectives (e.g., "Python-based," "real-time," "cloud-native").
- No Slashed Tech: Do not use slashes for distinct technologies (e.g., use "C and C++" instead of "C/C++").
- Keyword Integration: Do not hide the JD keywords. Seamlessly and naturally integrate the exact keywords from the JD into the technical narrative.
- No Exaggeration: Do not invent metrics. Use realistic, human-scale impact (e.g., "reduced triage cycles," "ensured reliable capture").

Point Structure:
Every bullet point must strictly follow this formula:
[Strong Action Verb] + [The Product/Feature Built] + [Technical Method/Tools Used with deep expertise] + [Specific Business Impact/Context]

Example: Engineered responsive React.js interfaces for a centralized franchise operations portal, optimizing nested list virtualization via Redux Toolkit and memoized selectors to achieve 30% reduced memory usage for managing 5,000+ SKU variations.

Execution Context:
- Role 1 (GRA - UTA Pantry): Frame the work around building an end-to-end operational platform. Focus on the transition from database schemas to LangChain retrieval flows, emphasizing the business facets of inventory management, student eligibility, and automated restocking pipelines.
- Role 2 (Capgemini - Project GoPro): Frame the work around hardware firmware validation and diagnostics pipelines. Focus on how the tech stack supported defect structuring, CI/CD regression testing, and root-cause analysis for embedded teams without explicitly naming "GoPro".
- Education: Ensure graduation dates reflect a completed Master of Science in Computer Science (May 2026).

Input:
JOB DESCRIPTION ANALYSIS:
{json.dumps(jd_analysis, indent=2)}

STRATEGIC GAPS TO BRIDGE:
{_gaps_text(strategic_gaps)}

BULLETS TO REWRITE:
{bullets_json}

OUTPUT:
Return valid JSON only, with this exact structure:
{{
  "summary_rewrite": "...",
  "experience": [
    {{"id": "exp_0_0", "rewrite": "..."}},
    {{"id": "exp_0_1", "rewrite": "..."}}
  ],
  "projects": [
    {{"id": "proj_0_0", "rewrite": "..."}}
  ]
}}

Include one entry for every id listed in the input. Do not skip any.
""".strip()


# ---------------------------------------------------------------------------
# Parse the batch LLM response back into experience_rewrites / project_rewrites
# ---------------------------------------------------------------------------

def _parse_batch_response(
    batch_output: dict,
    resume_data: dict,
) -> dict:
    """Map batch LLM output (indexed by id) back to the per-entry structure."""
    exp_rewrites_map: dict[str, str] = {}
    for item in _safe_list(batch_output.get("experience", [])):
        exp_rewrites_map[item.get("id", "")] = _clean_text(item.get("rewrite", ""))

    proj_rewrites_map: dict[str, str] = {}
    for item in _safe_list(batch_output.get("projects", [])):
        proj_rewrites_map[item.get("id", "")] = _clean_text(item.get("rewrite", ""))

    experience_rewrites = []
    for i, entry in enumerate(resume_data.get("experience", [])):
        title = _clean_text(entry.get("title", ""))
        company = _clean_text(entry.get("company", ""))
        dates = _clean_text(entry.get("dates", ""))
        bullets = _safe_list(entry.get("bullets", []))

        rewritten_bullets = []
        for j, orig in enumerate(bullets):
            key = f"exp_{i}_{j}"
            rewrite = exp_rewrites_map.get(key, "")
            rewritten_bullets.append(rewrite if rewrite else _clean_text(orig))

        experience_rewrites.append({
            "title": title,
            "company": company,
            "dates": dates,
            "bullets": rewritten_bullets,
        })

    project_rewrites = []
    for i, entry in enumerate(resume_data.get("projects", [])):
        name = _clean_text(entry.get("name", ""))
        tech = _clean_text(entry.get("tech", ""))
        bullets = _safe_list(entry.get("bullets", []))

        rewritten_bullets = []
        for j, orig in enumerate(bullets):
            key = f"proj_{i}_{j}"
            rewrite = proj_rewrites_map.get(key, "")
            rewritten_bullets.append(rewrite if rewrite else _clean_text(orig))

        project_rewrites.append({
            "name": name,
            "tech": tech,
            "bullets": rewritten_bullets,
        })

    return {
        "summary_rewrite": _clean_text(batch_output.get("summary_rewrite", "")),
        "experience_rewrites": experience_rewrites,
        "project_rewrites": project_rewrites,
    }


def _normalize_skills_output(resume_data: dict, jd_analysis: dict) -> dict:
    available_skills = _extract_resume_skills(resume_data)
    available_lower = {s.lower(): s for s in available_skills}

    emphasize = []
    for kw in _safe_list(jd_analysis.get("must_have_skills", [])):
        key = _clean_text(kw).lower()
        if key in available_lower and available_lower[key] not in emphasize:
            emphasize.append(available_lower[key])

    return {
        "keep": [s for s in available_skills if s not in emphasize],
        "emphasize": emphasize,
        "do_not_add": [],
    }


# ---------------------------------------------------------------------------
# Public entry point — ONE batch call
# ---------------------------------------------------------------------------

def run_rewrite_agent(
    resume_data: dict,
    jd_analysis: dict,
    validation_feedback: dict | None = None,
    strategic_gaps: dict | None = None,
) -> dict:
    """
    Rewrite all resume content in a single batch LLM call (replaces 14+ calls).
    Post-processes results deterministically for grammar, truncation, and keywords.
    Falls back to cleaned originals if the LLM call fails.
    """
    original_summary = _clean_text(resume_data.get("summary", ""))
    jd_keywords = jd_analysis.get("keywords", []) + jd_analysis.get("must_have_skills", [])
    resume_skills = _extract_resume_skills(resume_data)

    prompt = _build_batch_prompt(resume_data, jd_analysis, strategic_gaps)

    try:
        # Single batch call — num_predict sized for full batch output
        # 14 bullets × 35 words × 1.4 tokens/word ≈ 686 tokens + JSON overhead → 1500
        batch_output = chat_json(
            user_prompt=prompt,
            num_predict=1500,
            timeout=240.0,
        )
        parsed = _parse_batch_response(batch_output, resume_data)
        summary_raw = parsed.get("summary_rewrite", "")

    except Exception as exc:
        print(f"⚠️  Batch rewrite LLM call failed ({exc}). Falling back to original bullets.")
        # Fallback: use originals, still apply post-processing
        parsed = _build_fallback_output(resume_data)
        summary_raw = ""

    # Post-process every bullet deterministically
    cleaned = process_all_bullets(
        rewrite_output=parsed,
        original_resume=resume_data,
        jd_keywords=jd_keywords,
        resume_skills=resume_skills,
    )

    summary_rewrite = _sanitize_summary(summary_raw, original_summary)
    skills_recommendation = _normalize_skills_output(resume_data, jd_analysis)

    return {
        "summary_rewrite": summary_rewrite,
        "experience_rewrites": cleaned["experience_rewrites"],
        "project_rewrites": cleaned["project_rewrites"],
        "skills_recommendation": skills_recommendation,
    }


def _build_fallback_output(resume_data: dict) -> dict:
    """Build a structured output using original bullets (for LLM failure fallback)."""
    experience_rewrites = []
    for entry in resume_data.get("experience", []):
        experience_rewrites.append({
            "title": _clean_text(entry.get("title", "")),
            "company": _clean_text(entry.get("company", "")),
            "dates": _clean_text(entry.get("dates", "")),
            "bullets": [_clean_text(b) for b in entry.get("bullets", [])],
        })

    project_rewrites = []
    for entry in resume_data.get("projects", []):
        project_rewrites.append({
            "name": _clean_text(entry.get("name", "")),
            "tech": _clean_text(entry.get("tech", "")),
            "bullets": [_clean_text(b) for b in entry.get("bullets", [])],
        })

    return {
        "summary_rewrite": "",
        "experience_rewrites": experience_rewrites,
        "project_rewrites": project_rewrites,
    }