import re
from pathlib import Path


def _clean_tex(text: str) -> str:
    """Strip LaTeX comments and normalize line endings."""
    text = text.replace("\r", "\n")
    text = re.sub(r"%[^\n]*", "", text)
    return text


def _normalize_whitespace(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _strip_tex(text: str) -> str:
    """Strip common LaTeX formatting commands from a text fragment."""
    if not text:
        return ""

    # Unescape special chars first
    text = text.replace(r"\&", "&")
    text = text.replace(r"\_", "_")
    text = text.replace(r"\%", "%")
    text = text.replace(r"\$", "$")
    text = text.replace(r"\#", "#")

    # Remove specific formatting wrappers (innermost content kept)
    for pattern, repl in [
        (r"\\textbf\{(.*?)\}", r"\1"),
        (r"\\textit\{(.*?)\}", r"\1"),
        (r"\\emph\{(.*?)\}", r"\1"),
        (r"\\small\{(.*?)\}", r"\1"),
        (r"\{\\normalfont\s*(.*?)\}", r"\1"),
        (r"\\href\{[^{}]*\}\{(.*?)\}", r"\1"),
        (r"\\Huge\s*", ""),
        (r"\\scshape\s*", ""),
        (r"\\faIcon\{[^{}]*\}", ""),
        (r"\\vspace\{[^{}]*\}", ""),
        (r"\\hspace\{[^{}]*\}", ""),
        (r"\\section\{\\textbf\{(.*?)\}\}", r"\1"),
        (r"\\section\{(.*?)\}", r"\1"),
    ]:
        text = re.sub(pattern, repl, text, flags=re.DOTALL)

    # Remove remaining unknown LaTeX commands
    text = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})?", "", text)
    text = text.replace("{", "").replace("}", "")

    return _normalize_whitespace(text)


# ---------------------------------------------------------------------------
# Heading
# ---------------------------------------------------------------------------

def _extract_heading_info(tex: str) -> dict:
    """
    Parse the \\begin{center}...\\end{center} heading block.

    The actual resume uses this format (after comment stripping):
        \\textbf{\\Huge \\scshape Yasho Mouli Karpurapu} \\\\
        \\vspace{1.5mm}
        Dallas, TX $|$ (682) 240-0628 $|$ \\href{mailto:...}{email} $|$ \\href{url}{linkedin}
    """
    empty = {"name": "", "email": "", "phone": "", "location": "", "linkedin": "", "github": ""}

    heading_match = re.search(
        r"\\begin\{center\}(.*?)\\end\{center\}",
        tex,
        flags=re.DOTALL,
    )
    if not heading_match:
        return empty

    heading = heading_match.group(1)

    # Name: \textbf{\Huge \scshape Name Here}
    name = ""
    name_match = re.search(
        r"\\textbf\{\\Huge\s+\\scshape\s+(.*?)\}",
        heading,
        flags=re.DOTALL,
    )
    if name_match:
        name = _strip_tex(name_match.group(1))

    # Email: \href{mailto:email@domain.com}{Displayed Text}
    email = ""
    email_match = re.search(
        r"\\href\{mailto:([^}]+)\}\{([^}]+)\}",
        heading,
    )
    if email_match:
        # prefer the href target (the actual address)
        email = email_match.group(1).strip()

    # Phone: (NNN) NNN-NNNN
    phone = ""
    phone_match = re.search(r"\((\d{3})\)\s*(\d{3})-(\d{4})", heading)
    if phone_match:
        phone = phone_match.group(0).strip()

    # LinkedIn: href pointing to linkedin.com/...
    linkedin = ""
    linkedin_match = re.search(
        r"\\href\{https?://(linkedin\.com/in/[^}]+)\}",
        heading,
    )
    if not linkedin_match:
        linkedin_match = re.search(r"\{(linkedin\.com/in/[^}]+)\}", heading)
    if linkedin_match:
        linkedin = linkedin_match.group(1).strip()

    # GitHub: href pointing to github.com/...
    github = ""
    github_match = re.search(
        r"\\href\{https?://(github\.com/[^}]+)\}",
        heading,
    )
    if not github_match:
        github_match = re.search(r"\{(github\.com/[^}]+)\}", heading)
    if github_match:
        github = github_match.group(1).strip()

    # Location: text before the first $|$ on the contact line (not inside an \href)
    # The contact line looks like:  Dallas, TX $|$ phone $|$ ...
    location = ""
    # Find the line containing $|$ but not inside a \href
    contact_line_match = re.search(
        r"\\vspace\{1\.5mm\}\s*\n\s*(.*?)(?=\n|$)",
        heading,
        flags=re.DOTALL,
    )
    if contact_line_match:
        contact_line = contact_line_match.group(1)
        # location is the part before the first $|$
        parts = re.split(r"\s*\$\|\$\s*", contact_line)
        if parts:
            raw_location = parts[0].strip()
            location = _strip_tex(raw_location)

    return {
        "name": name,
        "email": email,
        "phone": phone,
        "location": location,
        "linkedin": linkedin,
        "github": github,
    }


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

def _extract_summary(tex: str) -> str:
    """
    Extract the summary paragraph from \\small{...}\\vspace{-2mm}.

    The actual file structure is:
        \\end{center}
        \\small{Summary text...}
        \\vspace{-2mm}
        \\section{...Experience...}

    We scope the search to between \\end{center} and the first \\section so
    we don't accidentally match \\small{} blocks inside preamble definitions.
    """
    # Determine the search window: after \end{center}, before first \section
    window_start = tex.find(r"\end{center}")
    window_end = tex.find(r"\section{", window_start if window_start != -1 else 0)

    if window_start == -1:
        window_start = 0
    if window_end == -1:
        window_end = len(tex)

    window = tex[window_start:window_end]

    # Primary pattern: \small{...}\vspace{-2mm} (handles newline between them)
    match = re.search(
        r"\\small\{(.*?)\}\s*\\vspace\{-2mm\}",
        window,
        flags=re.DOTALL,
    )
    if match:
        return _strip_tex(match.group(1))

    # Fallback: any \small{...} in the window that looks like a summary
    matches = list(re.finditer(r"\\small\{(.*?)\}", window, flags=re.DOTALL))
    if matches:
        longest = max(matches, key=lambda m: len(m.group(1)))
        candidate = _strip_tex(longest.group(1))
        if len(candidate.split()) > 10:
            return candidate

    return ""


# ---------------------------------------------------------------------------
# Section helpers
# ---------------------------------------------------------------------------

def _extract_section(tex: str, start_label: str, end_label: str | None = None) -> str:
    """Extract the raw TeX between two section markers."""
    start = tex.find(start_label)
    if start == -1:
        return ""
    start += len(start_label)

    if end_label:
        end = tex.find(end_label, start)
        end = end if end != -1 else len(tex)
    else:
        end = len(tex)

    return tex[start:end]


# ---------------------------------------------------------------------------
# Experience
# ---------------------------------------------------------------------------

def _extract_experience(tex: str) -> list[dict]:
    """
    Parse experience entries.

    The actual .tex uses this compact format (one subheading call spread over
    two logical lines but treated as one TeX command):

        \\resumeSubheading
        {\\textbf{Title} $|$ {\\normalfont Company}}{\\textbf{Dates}}{}{}

    We split on \\resumeSubheading and parse each block individually.
    """
    section = _extract_section(
        tex,
        r"\section{\textbf{Experience}}",
        r"\section{\textbf{Projects}}",
    )
    if not section:
        return []

    # Split on \resumeSubheading (include the token as a separator)
    blocks = re.split(r"(?=\\resumeSubheading)", section)
    items = []

    for block in blocks:
        if "\\resumeSubheading" not in block:
            continue

        # The subheading line looks like:
        # \resumeSubheading
        # {\textbf{Title} $|$ {\normalfont Company}}{\textbf{Dates}}{}{}
        # OR on the same line.
        # We use a flexible pattern that handles both.
        header_match = re.search(
            r"\\resumeSubheading\s*"
            r"\{\\textbf\{(.*?)\}\s*\$\|\$\s*\{\\normalfont\s*(.*?)\}\s*\}"
            r"\s*\{\\textbf\{(.*?)\}\s*\}\s*\{\}\s*\{\}",
            block,
            flags=re.DOTALL,
        )
        if not header_match:
            # Fallback: try without \textbf on dates
            header_match = re.search(
                r"\\resumeSubheading\s*"
                r"\{\\textbf\{(.*?)\}\s*\$\|\$\s*\{\\normalfont\s*(.*?)\}\s*\}"
                r"\s*\{(.*?)\}\s*\{\}\s*\{\}",
                block,
                flags=re.DOTALL,
            )

        if not header_match:
            continue

        title = _strip_tex(header_match.group(1))
        company = _strip_tex(header_match.group(2))
        dates = _strip_tex(header_match.group(3))

        # Extract resume bullets
        bullets = re.findall(r"\\resumeItem\{(.*?)\}", block, flags=re.DOTALL)
        bullets = [_strip_tex(b) for b in bullets if _strip_tex(b)]

        if title or company or bullets:
            items.append({
                "title": title,
                "company": company,
                "dates": dates,
                "bullets": bullets,
            })

    return items


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

def _extract_projects(tex: str) -> list[dict]:
    """
    Parse project entries.

    Format:
        \\resumeProjectHeading
        {\\textbf{Name} $|$ \\emph{Tech Stack}} {}
    """
    section = _extract_section(
        tex,
        r"\section{\textbf{Projects}}",
        r"\section{\textbf{Technical Skills}}",
    )
    if not section:
        return []

    blocks = re.split(r"(?=\\resumeProjectHeading)", section)
    items = []

    for block in blocks:
        if "\\resumeProjectHeading" not in block:
            continue

        header_match = re.search(
            r"\\resumeProjectHeading\s*"
            r"\{\\textbf\{(.*?)\}\s*\$\|\$\s*\\emph\{(.*?)\}\s*\}\s*\{\}",
            block,
            flags=re.DOTALL,
        )
        if not header_match:
            continue

        name = _strip_tex(header_match.group(1))
        tech = _strip_tex(header_match.group(2))

        bullets = re.findall(r"\\resumeItem\{(.*?)\}", block, flags=re.DOTALL)
        bullets = [_strip_tex(b) for b in bullets if _strip_tex(b)]

        if name or bullets:
            items.append({"name": name, "tech": tech, "bullets": bullets})

    return items


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------

def _extract_skills(tex: str) -> list[str]:
    """
    Parse Technical Skills section.

    Format:
        \\textbf{Category:} Skill1, Skill2, Skill3 \\\\
    """
    section = _extract_section(
        tex,
        r"\section{\textbf{Technical Skills}}",
        r"\section{\textbf{Education}}",
    )
    if not section:
        return []

    # Match "\textbf{Category:} values \\"
    skill_lines = re.findall(
        r"\\textbf\{[^{}]+:\}\s*(.*?)(?:\\\\|$)",
        section,
        flags=re.DOTALL,
    )

    skills: list[str] = []
    for values in skill_lines:
        cleaned = _strip_tex(values)
        parts = [p.strip() for p in re.split(r",\s*", cleaned) if p.strip()]
        skills.extend(parts)

    # Deduplicate preserving order
    seen: set[str] = set()
    deduped: list[str] = []
    for skill in skills:
        key = skill.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(skill)

    return deduped


# ---------------------------------------------------------------------------
# Education
# ---------------------------------------------------------------------------

def _extract_education(tex: str) -> list[dict]:
    """
    Parse education entries.

    Format:
        \\resumeSubheading
          {Degree Name}{\\textbf{Dates}}
          {Institution}{GPA or empty}
    """
    section = _extract_section(
        tex,
        r"\section{\textbf{Education}}",
        r"\end{document}",
    )
    if not section:
        return []

    # Each education subheading has 4 arguments
    pattern = re.compile(
        r"\\resumeSubheading\s*"
        r"\{(.*?)\}\s*"
        r"\{(.*?)\}\s*"
        r"\{(.*?)\}\s*"
        r"\{(.*?)\}",
        flags=re.DOTALL,
    )

    items = []
    for match in pattern.finditer(section):
        degree = _strip_tex(match.group(1))
        dates = _strip_tex(match.group(2))
        school = _strip_tex(match.group(3))
        details = _strip_tex(match.group(4))

        items.append({
            "degree": degree,
            "dates": dates,
            "school": school,
            "details": details,
        })

    return items


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def parse_latex_resume(file_path: str) -> dict:
    tex = Path(file_path).read_text(encoding="utf-8", errors="ignore")
    tex = _clean_tex(tex)

    heading = _extract_heading_info(tex)

    return {
        "name": heading["name"],
        "email": heading["email"],
        "phone": heading["phone"],
        "location": heading["location"],
        "linkedin": heading["linkedin"],
        "github": heading["github"],
        "summary": _extract_summary(tex),
        "experience": _extract_experience(tex),
        "projects": _extract_projects(tex),
        "skills": _extract_skills(tex),
        "education": _extract_education(tex),
    }