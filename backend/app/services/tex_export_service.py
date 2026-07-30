from pathlib import Path
from typing import Any
import re


BACKEND_DIR = Path(__file__).resolve().parents[2]
OUTPUT_RESUME_PATH = BACKEND_DIR / "output" / "tailored_resume.tex"


def _find_base_resume_path() -> Path:
    preferred_names = [
        "base_resume-2.tex",
        "base_resume.tex",
        "resume.tex",
    ]

    for name in preferred_names:
        candidate = BACKEND_DIR / name
        if candidate.exists():
            return candidate

    candidates = sorted(BACKEND_DIR.glob("*.tex"))
    if candidates:
        return candidates[0]

    raise FileNotFoundError(f"No .tex resume file found in backend directory: {BACKEND_DIR}")


BASE_RESUME_PATH = _find_base_resume_path()


def _escape_tex(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def _extract_summary(resume_data: dict, rewrite_output: dict) -> str:
    if isinstance(rewrite_output, dict):
        summary = rewrite_output.get("summary_rewrite")
        if isinstance(summary, str) and summary.strip():
            return summary.strip()

    summary = resume_data.get("summary")
    if isinstance(summary, str) and summary.strip():
        return summary.strip()

    return ""


def _extract_experience(rewrite_output: dict) -> list[dict]:
    items = rewrite_output.get("experience_rewrites", []) if isinstance(rewrite_output, dict) else []
    return items if isinstance(items, list) else []


def _extract_projects(rewrite_output: dict) -> list[dict]:
    items = rewrite_output.get("project_rewrites", []) if isinstance(rewrite_output, dict) else []
    return items if isinstance(items, list) else []


def _replace_summary(tex: str, new_summary: str) -> str:
    if not new_summary.strip():
        return tex

    pattern = re.compile(
        r"(%----------SUMMARY----------\s*)\\small\{.*?\}\s*\\vspace\{-2mm\}",
        flags=re.DOTALL,
    )
    replacement = r"\1<<SUMMARY_PLACEHOLDER>>\n\\vspace{-2mm}"
    tex = pattern.sub(replacement, tex, count=1)
    return tex.replace("<<SUMMARY_PLACEHOLDER>>", "\\small{" + _escape_tex(new_summary) + "}")


def _find_matching_subheading_anchor(tex: str, title: str, company: str) -> int:
    escaped_title = re.escape(title)
    escaped_company = re.escape(company)

    pattern = re.compile(
        r"\\resumeSubheading\s*"
        r"\{\s*\\textbf\{" + escaped_title + r"\}\s*\$\|\$\s*\{\\normalfont\s*" + escaped_company + r"\}\s*\}",
        flags=re.DOTALL,
    )
    match = pattern.search(tex)
    return match.start() if match else -1


def _find_matching_project_anchor(tex: str, project_name: str) -> int:
    escaped_name = re.escape(project_name)

    pattern = re.compile(
        r"\\resumeProjectHeading\s*"
        r"\{\s*\\textbf\{" + escaped_name + r"\}\s*\$\|\$",
        flags=re.DOTALL,
    )
    match = pattern.search(tex)
    return match.start() if match else -1


def _replace_items_after_anchor(tex: str, anchor_index: int, bullets: list[str]) -> str:
    if anchor_index < 0 or not bullets:
        return tex

    list_start = tex.find(r"\resumeItemListStart", anchor_index)
    if list_start == -1:
        return tex

    list_end = tex.find(r"\resumeItemListEnd", list_start)
    if list_end == -1:
        return tex

    start_content = list_start + len(r"\resumeItemListStart")
    original_block = tex[start_content:list_end]

    leading_ws_match = re.match(r"(\s*)", original_block, flags=re.DOTALL)
    leading_ws = leading_ws_match.group(1) if leading_ws_match else "\n"

    new_items = []
    for bullet in bullets:
        cleaned = str(bullet).strip()
        if cleaned:
            new_items.append(r"\resumeItem{" + _escape_tex(cleaned) + "}")

    if not new_items:
        return tex

    new_block = leading_ws + "\n\n".join(new_items) + "\n"
    return tex[:start_content] + new_block + tex[list_end:]


def export_tailored_tex(
    resume_data: dict,
    jd_analysis: dict,
    rewrite_output: dict,
    filename_stem: str,
) -> str:
    tex = BASE_RESUME_PATH.read_text(encoding="utf-8")

    summary = _extract_summary(resume_data, rewrite_output)
    experience_rewrites = _extract_experience(rewrite_output)
    project_rewrites = _extract_projects(rewrite_output)

    tex = _replace_summary(tex, summary)

    for item in experience_rewrites:
        title = str(item.get("title", "")).strip()
        company = str(item.get("company", "")).strip()
        bullets = item.get("bullets", [])

        if not title or not company or not isinstance(bullets, list):
            continue

        anchor_index = _find_matching_subheading_anchor(tex, title, company)
        tex = _replace_items_after_anchor(tex, anchor_index, bullets)

    for item in project_rewrites:
        name = str(item.get("name", "")).strip()
        bullets = item.get("bullets", [])

        if not name or not isinstance(bullets, list):
            continue

        anchor_index = _find_matching_project_anchor(tex, name)
        tex = _replace_items_after_anchor(tex, anchor_index, bullets)

    OUTPUT_RESUME_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_RESUME_PATH.write_text(tex, encoding="utf-8")
    return str(OUTPUT_RESUME_PATH)