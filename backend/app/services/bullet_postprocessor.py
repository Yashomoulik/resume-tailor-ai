"""
bullet_postprocessor.py

Deterministic, zero-LLM post-processing pipeline for resume bullets.
Runs after the LLM rewrite and before validation.

Fixes:
  - Two merged sentences ("...analysis. Developed monitoring.")
  - Trailing fragment words ("...priorities before.")
  - Over-aggressive hyphen stripping (date ranges, compound adjectives)
  - Programmatic JD keyword injection
"""
import re
from typing import Optional


# Words that indicate mid-clause truncation when at end of a sentence
_FRAGMENT_END_WORDS = {
    "in", "on", "at", "for", "with", "by", "to", "of", "from", "into",
    "across", "through", "within", "under", "over", "between", "among",
    "during", "and", "or", "but", "so", "yet", "nor", "the", "a", "an",
    "that", "which", "who", "where", "when", "while", "as", "its", "their",
    "this", "these", "those", "such",
}

# Verbs that strongly signal the start of a new bullet (concatenation marker)
_ACTION_VERBS = {
    "architected", "built", "developed", "engineered", "designed", "implemented",
    "integrated", "refactored", "containerized", "created", "deployed", "automated",
    "optimized", "maintained", "managed", "led", "delivered", "launched",
    "established", "migrated", "configured", "streamlined", "collaborated",
    "contributed", "improved", "reduced", "increased", "transformed",
}

# ---------------------------------------------------------------------------
# Step 1: Detect and split concatenated sentences
# ---------------------------------------------------------------------------

def split_first_sentence(text: str) -> str:
    """
    If the bullet contains two merged sentences, return only the first.

    Detection heuristic: A period followed by a space and an action verb
    or a capital letter mid-string indicates two bullets were merged.
    """
    text = text.strip()

    # Pattern: ". ActionVerb" mid-string (two sentences merged)
    # e.g. "...root cause analysis. Developed monitoring workflows..."
    pattern = re.compile(
        r"\.\s+([A-Z][a-z]*)\b",
        flags=re.DOTALL,
    )

    # Find all matches and check if the word after the period is an action verb
    for match in pattern.finditer(text):
        word_after = match.group(1).lower()
        pos = match.start()

        # Skip if it's right at the start (< 20 chars in, probably not a merge)
        if pos < 20:
            continue

        if word_after in _ACTION_VERBS:
            # Take only the content up to and including this period
            first = text[: pos + 1].strip()
            return first

    return text


# ---------------------------------------------------------------------------
# Step 3: Trim trailing fragment words
# ---------------------------------------------------------------------------

def trim_trailing_fragment(text: str) -> str:
    """
    If the bullet ends on a fragment word (preposition, conjunction, article),
    walk backward to the last clean boundary.
    """
    text = text.rstrip()
    if not text:
        return text

    # Remove trailing period/punctuation to inspect last word
    core = text.rstrip(".,;:!?\"'")
    words = core.split()

    if not words:
        return text

    last_word = words[-1].lower()
    if last_word not in _FRAGMENT_END_WORDS:
        # Looks fine — ensure it ends with a period
        if not text.endswith("."):
            text += "."
        return text

    # Walk backward to find a non-fragment word
    trimmed_words = words[:-1]
    while trimmed_words:
        last = trimmed_words[-1].lower().rstrip(".,;:")
        if last not in _FRAGMENT_END_WORDS:
            break
        trimmed_words = trimmed_words[:-1]

    if not trimmed_words:
        return text  # Can't trim further — return original

    result = " ".join(trimmed_words).rstrip(".,;:") + "."
    return result


# ---------------------------------------------------------------------------
# Step 4: Ensure terminal punctuation
# ---------------------------------------------------------------------------

def ensure_terminal_period(text: str) -> str:
    text = text.strip()
    if text and not text.endswith((".","!","?")):
        text += "."
    return text


# ---------------------------------------------------------------------------
# Step 5: Programmatic keyword injection
# ---------------------------------------------------------------------------

def inject_keywords(
    bullet: str,
    jd_keywords: list[str],
    resume_skills: list[str],
    parent_name: str = "",
) -> str:
    """
    Insert a JD keyword into the bullet if:
    1. The keyword appears in the resume's skills list (so it's factually grounded)
    2. The keyword is NOT already in the bullet
    3. A tech-mention anchor exists in the bullet where it fits naturally

    We insert at most 1 keyword per bullet to avoid stuffing.
    """
    bullet_lower = bullet.lower()
    resume_skills_lower = {s.lower() for s in resume_skills}

    # Only inject skills the candidate actually has
    injectable = [
        kw for kw in jd_keywords
        if kw.lower() not in bullet_lower
        and kw.lower() in resume_skills_lower
    ]

    if not injectable:
        return bullet

    keyword = injectable[0]  # inject highest-priority missing keyword

    # Find a natural insertion point: after a tech word already in the bullet
    # Strategy: append to a list of technologies already mentioned
    # Pattern: "using X, Y" → "using X, Y, and Keyword"
    tech_list_match = re.search(
        r"(using\s+[A-Z][A-Za-z0-9\+#\.\s,]+?)(\s+(?:and|to|for|with|\.))",
        bullet,
        flags=re.IGNORECASE,
    )
    if tech_list_match:
        insert_at = tech_list_match.start(2)
        keyword_cased = _match_case(keyword, bullet)
        bullet = bullet[:insert_at] + f", {keyword_cased}" + bullet[insert_at:]
        return bullet

    return bullet


def _match_case(keyword: str, reference_text: str) -> str:
    """Return keyword in title case if reference contains title-cased tech terms."""
    # Check if the reference text contains any title-cased tech terms
    if re.search(r"\b[A-Z][a-z]+\b", reference_text):
        return keyword.title() if len(keyword.split()) == 1 else keyword
    return keyword


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def process_bullet(
    bullet: str,
    original: str,
    jd_keywords: Optional[list[str]] = None,
    resume_skills: Optional[list[str]] = None,
    parent_name: str = "",
) -> str:
    """
    Run the full deterministic post-processing pipeline on a single bullet.

    Steps:
    1. Apply targeted hyphen policy (no blanket stripping)
    2. Split concatenated sentences — take only the first
    3. Trim trailing fragment words
    4. Inject a JD keyword if one fits naturally
    5. Ensure terminal period

    If post-processing produces something shorter than 8 words, fall back
    to the original bullet (also processed).
    """
    if not bullet or not bullet.strip():
        return _process_original(original)

    result = split_first_sentence(bullet)
    result = split_first_sentence(result)
    result = trim_trailing_fragment(result)

    if jd_keywords and resume_skills:
        result = inject_keywords(result, jd_keywords, resume_skills, parent_name)

    result = ensure_terminal_period(result)

    # Sanity check: if result is now too short, use original
    word_count = len(result.split())
    if word_count < 8:
        return _process_original(original)

    return result


def _process_original(original: str) -> str:
    """Apply minimal cleaning to the original bullet as a fallback."""
    result = split_first_sentence(original.strip())
    result = split_first_sentence(result)
    result = trim_trailing_fragment(result)
    result = ensure_terminal_period(result)
    return result


def process_all_bullets(
    rewrite_output: dict,
    original_resume: dict,
    jd_keywords: Optional[list[str]] = None,
    resume_skills: Optional[list[str]] = None,
) -> dict:
    """
    Apply post-processing to every bullet in a rewrite_output dict.
    Returns a new dict with all bullets cleaned.
    """
    orig_experience = {
        i: entry for i, entry in enumerate(original_resume.get("experience", []))
    }
    orig_projects = {
        i: entry for i, entry in enumerate(original_resume.get("projects", []))
    }

    cleaned_experience = []
    for i, entry in enumerate(rewrite_output.get("experience_rewrites", [])):
        orig_entry = orig_experience.get(i, {})
        orig_bullets = orig_entry.get("bullets", [])
        parent = f"{entry.get('title', '')} at {entry.get('company', '')}"

        cleaned_bullets = []
        for j, bullet in enumerate(entry.get("bullets", [])):
            orig_bullet = orig_bullets[j] if j < len(orig_bullets) else bullet
            cleaned_bullets.append(
                process_bullet(bullet, orig_bullet, jd_keywords, resume_skills, parent)
            )

        cleaned_experience.append({
            **entry,
            "bullets": cleaned_bullets,
        })

    cleaned_projects = []
    for i, entry in enumerate(rewrite_output.get("project_rewrites", [])):
        orig_entry = orig_projects.get(i, {})
        orig_bullets = orig_entry.get("bullets", [])
        parent = entry.get("name", "")

        cleaned_bullets = []
        for j, bullet in enumerate(entry.get("bullets", [])):
            orig_bullet = orig_bullets[j] if j < len(orig_bullets) else bullet
            cleaned_bullets.append(
                process_bullet(bullet, orig_bullet, jd_keywords, resume_skills, parent)
            )

        cleaned_projects.append({
            **entry,
            "bullets": cleaned_bullets,
        })

    return {
        **rewrite_output,
        "experience_rewrites": cleaned_experience,
        "project_rewrites": cleaned_projects,
    }
