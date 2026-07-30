"""
validation_agent_service.py

Pure rule-based validation — no LLM calls, runs in milliseconds.

The LLM-based scoring pass has been removed because:
1. A local 8B model self-grading its own output is unreliable
2. It was the second-largest time sink (~90s per attempt)
3. Deterministic rules catch the actual quality problems (truncation, structure)

Rules checked:
- Summary not empty
- No generic filler phrases in summary
- Experience/project structure preserved (count + names + bullet count)
- No bullet too short (< 8 words) or too long (> 55 words)
- No banned generic phrases in bullets
- No trailing fragment words (prepositions/conjunctions at end)
- No concatenated sentences ("Period + ActionVerb" mid-bullet)
- Keyword coverage: at least 40% of must_have_skills appear in output
"""
import re
from typing import Any

from app.services.bullet_postprocessor import _FRAGMENT_END_WORDS, _ACTION_VERBS


TARGET_BULLET_HARD_MIN = 8
TARGET_BULLET_HARD_MAX = 55

BANNED_GENERIC_PHRASES = [
    "results driven", "highly motivated", "dynamic professional",
    "proven track record", "leveraged technologies", "optimized solutions",
    "responsible for", "seamless integration",
]


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def _safe_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _word_count(text: str) -> int:
    return len([w for w in _clean_text(text).split() if w])


def _ends_with_fragment(text: str) -> bool:
    text = text.strip()
    if not text:
        return False
    last_word = re.sub(r"[.,;:!?\"']+$", "", text.split()[-1]).lower()
    return last_word in _FRAGMENT_END_WORDS


def _has_concatenation(text: str) -> bool:
    """Detect two merged sentences: period followed by a capital action verb."""
    for match in re.finditer(r"\.\s+([A-Z][a-z]*)\b", text):
        word = match.group(1).lower()
        pos = match.start()
        if pos > 20 and word in _ACTION_VERBS:
            return True
    return False


def _collect_all_bullets(rewrite_output: dict) -> list[str]:
    bullets = []
    for item in _safe_list(rewrite_output.get("experience_rewrites", [])):
        bullets.extend(_safe_list(item.get("bullets", [])))
    for item in _safe_list(rewrite_output.get("project_rewrites", [])):
        bullets.extend(_safe_list(item.get("bullets", [])))
    return [_clean_text(b) for b in bullets if _clean_text(b)]


def _structure_checks(resume_data: dict, rewrite_output: dict) -> list[str]:
    issues = []

    orig_exp = _safe_list(resume_data.get("experience", []))
    rew_exp = _safe_list(rewrite_output.get("experience_rewrites", []))
    if len(orig_exp) != len(rew_exp):
        issues.append(f"Experience count changed: {len(orig_exp)} → {len(rew_exp)}")

    for i, (orig, rew) in enumerate(zip(orig_exp, rew_exp)):
        if _clean_text(orig.get("title")) != _clean_text(rew.get("title")):
            issues.append(f"Experience title changed at index {i}")
        if _clean_text(orig.get("company")) != _clean_text(rew.get("company")):
            issues.append(f"Experience company changed at index {i}")
        o_bullets = len(_safe_list(orig.get("bullets", [])))
        r_bullets = len(_safe_list(rew.get("bullets", [])))
        if o_bullets != r_bullets:
            issues.append(f"Bullet count changed for {orig.get('title', '')}: {o_bullets} → {r_bullets}")

    orig_proj = _safe_list(resume_data.get("projects", []))
    rew_proj = _safe_list(rewrite_output.get("project_rewrites", []))
    if len(orig_proj) != len(rew_proj):
        issues.append(f"Project count changed: {len(orig_proj)} → {len(rew_proj)}")

    for i, (orig, rew) in enumerate(zip(orig_proj, rew_proj)):
        if _clean_text(orig.get("name")) != _clean_text(rew.get("name")):
            issues.append(f"Project name changed at index {i}")
        o_bullets = len(_safe_list(orig.get("bullets", [])))
        r_bullets = len(_safe_list(rew.get("bullets", [])))
        if o_bullets != r_bullets:
            issues.append(f"Bullet count changed for project {orig.get('name', '')}: {o_bullets} → {r_bullets}")

    return issues


def _keyword_coverage(rewrite_output: dict, jd_analysis: dict) -> tuple[int, list[str]]:
    """Return (coverage_pct, missing_must_haves)."""
    must_have = _safe_list(jd_analysis.get("must_have_skills", []))
    if not must_have:
        return 100, []

    all_text = " ".join(_collect_all_bullets(rewrite_output)).lower()
    summary_text = _clean_text(rewrite_output.get("summary_rewrite", "")).lower()
    full_text = all_text + " " + summary_text

    missing = [kw for kw in must_have if kw.lower() not in full_text]
    covered = len(must_have) - len(missing)
    coverage = round(100 * covered / len(must_have))
    return coverage, missing


def _rule_based_checks(
    resume_data: dict,
    rewrite_output: dict,
    jd_analysis: dict | None = None,
) -> list[str]:
    issues = []

    # Summary
    summary = _clean_text(rewrite_output.get("summary_rewrite", ""))
    if not summary:
        issues.append("Summary rewrite is empty.")
    else:
        if any(p in summary.lower() for p in ["highly motivated", "results driven"]):
            issues.append("Summary contains generic filler language.")

    # Structure
    issues.extend(_structure_checks(resume_data, rewrite_output))

    # Bullets
    for bullet in _collect_all_bullets(rewrite_output):
        wc = _word_count(bullet)
        if wc < TARGET_BULLET_HARD_MIN:
            issues.append(f"Bullet too short ({wc} words): {bullet[:60]}")
        elif wc > TARGET_BULLET_HARD_MAX:
            issues.append(f"Bullet too long ({wc} words): {bullet[:60]}")

        if any(p in bullet.lower() for p in BANNED_GENERIC_PHRASES):
            issues.append(f"Bullet has banned phrasing: {bullet[:60]}")

        if _ends_with_fragment(bullet):
            issues.append(f"Bullet ends with fragment word: {bullet[:60]}")

        if _has_concatenation(bullet):
            issues.append(f"Bullet appears to have two merged sentences: {bullet[:80]}")

    # Keyword coverage
    if jd_analysis:
        coverage, missing = _keyword_coverage(rewrite_output, jd_analysis)
        if coverage < 40:
            issues.append(f"Low must-have keyword coverage ({coverage}%). Missing: {', '.join(missing[:5])}")

    return issues


def run_validation_agent(
    resume_data: dict,
    jd_analysis: dict,
    rewrite_output: dict,
) -> dict:
    """
    Run pure rule-based validation. No LLM call.
    Returns a validation_output dict compatible with the agents route.
    """
    issues = _rule_based_checks(resume_data, rewrite_output, jd_analysis)

    # Compute a simple quality score based on rule violations
    total_bullets = len(_collect_all_bullets(rewrite_output))
    critical_issues = [i for i in issues if any(
        flag in i for flag in ["fragment", "merged", "too short", "empty", "banned"]
    )]
    structural_issues = [i for i in issues if "changed" in i]
    coverage_issues = [i for i in issues if "coverage" in i]

    # Score: start at 100, deduct per violation
    ats_score = max(0, 100 - len(critical_issues) * 15 - len(coverage_issues) * 10)
    hm_score = max(0, 100 - len(critical_issues) * 10 - len(structural_issues) * 20)
    tone_score = max(0, 100 - len([i for i in issues if "banned" in i or "generic" in i]) * 15)

    approved = len(critical_issues) == 0 and len(structural_issues) == 0

    keyword_coverage, missing = _keyword_coverage(rewrite_output, jd_analysis)

    return {
        "ats_evaluation": {
            "score": ats_score,
            "reasoning": f"{len(issues)} rule violations detected.",
            "strengths": ["Rule-based check completed."],
            "gaps": critical_issues[:5],
        },
        "hiring_manager_evaluation": {
            "score": hm_score,
            "reasoning": "Based on structural preservation and content completeness.",
            "verdict": "strong fit" if hm_score >= 75 else "moderate fit" if hm_score >= 50 else "weak fit",
            "strengths": [],
            "concerns": structural_issues[:5],
        },
        "human_tone_evaluation": {
            "score": tone_score,
            "reasoning": "Based on absence of banned generic phrases.",
            "sounds_natural": tone_score >= 70,
            "issues": [i for i in issues if "banned" in i or "generic" in i],
        },
        "final_decision": {
            "approved": approved,
            "summary": (
                "Rewrite passed all rule checks."
                if approved
                else f"Rewrite has {len(issues)} issues: " + "; ".join(issues[:3])
            ),
            "must_fix": issues[:8],
        },
        "rule_issues": issues,
        "keyword_coverage": keyword_coverage,
        "missing_keywords": missing,
    }