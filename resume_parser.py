"""Parse a plain-text resume into a structured profile used for job matching.

Skills, titles, and industries are extracted dynamically from the resume
text — nothing is hardcoded to a specific person's resume.
"""

import re
from dataclasses import dataclass, field


@dataclass
class ResumeProfile:
    name: str = ""
    location: str = ""
    email: str = ""
    phone: str = ""
    titles: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    sub_skills: list[str] = field(default_factory=list)  # parenthetical items (matching only)
    industries: list[str] = field(default_factory=list)
    years_experience: int = 0
    summary: str = ""

    @property
    def search_queries(self) -> list[str]:
        """Generate job-search queries ranked by relevance."""
        queries: list[str] = []

        # 1) Title-based queries (top titles x top industries)
        top_titles = self.titles[:3]
        industry_tags = self.industries[:2] if self.industries else [""]
        for title in top_titles:
            for tag in industry_tags:
                q = f"{title} {tag}".strip()
                if q and q not in queries:
                    queries.append(q)

        # 2) Skill-based queries — concrete technology names make good searches
        for skill in self.skills:
            if not _is_searchable_skill(skill):
                continue
            q = f"{skill} developer"
            if q not in queries:
                queries.append(q)
            if len(queries) >= 20:
                break

        return queries[:20]


# Very common terms that aren't useful as standalone job-search keywords
_GENERIC_TERMS = {
    "api", "apis", "rest", "rest apis", "data", "sql", "t-sql",
    "html", "css", "git", "functions", "ios",
}


def _is_searchable_skill(skill: str) -> bool:
    """Decide if a skill is concrete enough to make a good job-search query.

    Technology/product names (React, C#, OpenAI, .NET Core) are good.
    Practice descriptions (retrieval optimization, hallucination mitigation) are not.

    Heuristics:
      - Special characters (.NET, C#, CI/CD) -> tech name
      - Single word, capitalized, no descriptive suffix -> tech name (Angular, Swift)
      - Two words, both capitalized proper nouns -> product name (SQL Server, Microsoft Azure)
      - Two words, first word is an acronym -> tech term (LLM integrations, RAG pipelines)
      - Everything else -> skip
    """
    if skill.lower() in _GENERIC_TERMS:
        return False
    # Special chars are a strong signal for tech names
    if re.search(r"[.#/+]", skill):
        return True
    words = skill.split()
    if len(words) > 2:
        return False

    _DESC_SUFFIXES = ("tion", "ment", "ness", "ity", "ure", "ing", "ies", "ous", "ive")

    if len(words) == 1:
        w = words[0]
        if not w[0].isupper():
            return False
        # Acronyms (LLM, AI) or camelCase brands (DevOps, TypeScript)
        if w.isupper() or any(c.isupper() for c in w[1:]):
            return True
        # Capitalized proper noun without descriptive suffix (Angular, Swift, React)
        return not w.lower().endswith(_DESC_SUFFIXES)

    # Two words
    w1, w2 = words
    # First word is an acronym -> good (LLM, RAG, AI, SQL)
    if w1.isupper() and len(w1) >= 2:
        return True
    # Both words are capitalized proper nouns (Microsoft Azure, SQL Server)
    if w1[0].isupper() and w2[0].isupper():
        return not (w1.lower().endswith(_DESC_SUFFIXES) or w2.lower().endswith(_DESC_SUFFIXES))
    return False


def parse_resume(file_path: str) -> ResumeProfile:
    """Read a plain-text resume and return a structured ResumeProfile."""
    with open(file_path, "r", encoding="utf-8-sig") as f:
        text = f.read()

    profile = ResumeProfile()
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]

    # --- Name (first non-empty line) ---
    if lines:
        profile.name = lines[0]

    # --- Contact info (second line usually) ---
    if len(lines) > 1:
        info = lines[1]
        loc = re.search(r"([A-Za-z\s]+,\s*[A-Z]{2})", info)
        if loc:
            profile.location = loc.group(1).strip()
        email = re.search(r"[\w.+-]+@[\w.-]+\.\w+", info)
        if email:
            profile.email = email.group()
        phone = re.search(r"\d{3}[\-.\s]?\d{3}[\-.\s]?\d{4}", info)
        if phone:
            profile.phone = phone.group()

    # --- Headline / summary ---
    headline_match = re.search(
        r"(PRINCIPAL|SENIOR|LEAD|STAFF|DIRECTOR|VP|HEAD)[^\n_]+", text, re.IGNORECASE
    )
    if headline_match:
        profile.summary = headline_match.group().strip()

    # --- Years of experience ---
    yrs = re.search(r"(\d{1,2})\+?\s*years", text, re.IGNORECASE)
    if yrs:
        profile.years_experience = int(yrs.group(1))

    # --- Job titles from experience sections ---
    title_pattern = re.compile(
        r"^((?:Principal|Senior|Lead|Staff|Chief|Director|VP|Head|"
        r"Development Manager|Software Engineer|Software Architect|"
        r"Engineering Manager|CTO|Team Lead)[^\n]*?)$",
        re.IGNORECASE | re.MULTILINE,
    )
    seen_titles: set[str] = set()
    for m in title_pattern.finditer(text):
        title = m.group(1).strip().rstrip("_").strip()
        if len(title) > 60 or title.isupper():
            continue
        normalized = title.lower()
        if normalized not in seen_titles:
            seen_titles.add(normalized)
            profile.titles.append(title)

    # Add headline titles (pipe-separated) at the front
    if profile.summary:
        headline_titles = [t.strip() for t in profile.summary.split("|") if t.strip()]
        existing = {t.lower() for t in profile.titles}
        for ht in reversed(headline_titles):
            if ht.lower() not in existing:
                profile.titles.insert(0, ht)
                existing.add(ht.lower())

    # Clean up compound titles (split on | or /) and fix ALL-CAPS
    cleaned: list[str] = []
    for t in profile.titles:
        parts = re.split(r"\s*[|/]\s*", t)
        for p in parts:
            p = p.strip()
            if p.isupper():
                p = p.title()
            if p and p.lower() not in {c.lower() for c in cleaned}:
                cleaned.append(p)
    profile.titles = cleaned

    # --- Skills (dynamically extracted from resume sections) ---
    profile.skills, profile.sub_skills = _extract_skills(text)

    # --- Industries ---
    profile.industries = _extract_industries(text)

    return profile


# ---------------------------------------------------------------------------
# Section splitting
# ---------------------------------------------------------------------------

def _split_sections(text: str) -> dict[str, str]:
    """Split resume text into named sections using separator lines (e.g. ___)."""
    parts = re.split(r"\n\s*_{3,}\s*\n", text)
    sections: dict[str, str] = {}
    for part in parts:
        part_lines = [l.strip() for l in part.strip().split("\n") if l.strip()]
        if not part_lines:
            continue
        header = part_lines[0]
        content = "\n".join(part_lines[1:]) if len(part_lines) > 1 else ""
        sections[header.upper()] = content
    return sections


# ---------------------------------------------------------------------------
# Skill extraction
# ---------------------------------------------------------------------------

_SKILL_SECTION_KEYWORDS = [
    "EXPERTISE", "SKILLS", "COMPETENCIES", "TECHNOLOGIES",
    "TECH STACK", "PROFICIENCIES", "QUALIFICATIONS",
]


def _extract_skills(text: str) -> tuple[list[str], list[str]]:
    """Dynamically extract skills from structured resume sections.

    Returns (skills, sub_skills):
      - skills: top-level items (used for search queries AND matching)
      - sub_skills: parenthetical sub-items (used for matching only)
    """
    sections = _split_sections(text)

    # Find which sections contain skills
    skill_section_content: list[str] = []
    for header, content in sections.items():
        if any(kw in header for kw in _SKILL_SECTION_KEYWORDS):
            skill_section_content.append(content)

    # Parse skill items from those sections
    main_items: list[tuple[str, bool]] = []  # (item, is_sub_item)
    for content in skill_section_content:
        main_items.extend(_parse_skill_items(content))

    # Clean, deduplicate, split into two lists
    skills: list[str] = []
    sub_skills: list[str] = []
    seen: set[str] = set()
    for item, is_sub in main_items:
        item = item.strip().rstrip(".,;")
        if len(item) < 2 or len(item) > 45:
            continue
        key = item.lower()
        if key not in seen:
            seen.add(key)
            if is_sub:
                sub_skills.append(item)
            else:
                skills.append(item)

    # Infer closely related skills (e.g. .NET implies C#)
    _infer_related(skills)

    return skills, sub_skills


def _parse_skill_items(section_content: str) -> list[tuple[str, bool]]:
    """Parse individual skills from a section's bullet-point content.

    Returns list of (skill_text, is_sub_item) tuples.
    Sub-items come from parenthetical content like "Azure (Functions, Service Bus)".

    Handles formats like:
      * LLM integrations (OpenAI, Claude), prompt engineering, structured outputs
      * Microsoft Azure (Functions, Service Bus, WebJobs, Blob Storage)
      * .NET / .NET Core, ASP.NET, REST APIs
    """
    items: list[tuple[str, bool]] = []

    for line in section_content.split("\n"):
        line = line.strip()

        # Only process bullet-point lines (skip sub-headers like "AI / LLM Systems")
        if not line.startswith("*"):
            continue
        line = line[1:].strip()

        # Split by commas, but not inside parentheses
        segments = re.split(r",\s*(?![^(]*\))", line)

        for seg in segments:
            seg = seg.strip()
            if not seg:
                continue

            # Handle "Main Term (Sub1, Sub2, Sub3)"
            paren_match = re.match(r"^(.+?)\s*\(([^)]+)\)$", seg)
            if paren_match:
                main_term = paren_match.group(1).strip()
                items.append((main_term, False))
                for sub in paren_match.group(2).split(","):
                    sub = sub.strip()
                    if sub:
                        items.append((sub, True))  # mark as sub-item
            else:
                # Handle "A / B" splits (e.g. ".NET / .NET Core")
                if " / " in seg:
                    for part in seg.split(" / "):
                        part = part.strip()
                        if part:
                            items.append((part, False))
                else:
                    items.append((seg, False))

    return items


def _infer_related(skills: list[str]) -> None:
    """Add implied skills (mutates list in place)."""
    inferences = {
        ".NET": ["C#"],
        ".NET Core": ["C#"],
        "ASP.NET": ["C#"],
        "Angular": ["TypeScript"],
        "React": ["JavaScript"],
    }
    existing = {s.lower() for s in skills}
    for trigger, extras in inferences.items():
        if trigger.lower() in existing:
            for extra in extras:
                if extra.lower() not in existing:
                    skills.append(extra)
                    existing.add(extra.lower())


# ---------------------------------------------------------------------------
# Industry extraction
# ---------------------------------------------------------------------------

_INDUSTRY_TERMS = [
    "Healthcare", "Clinical", "Medical", "Health IT", "HealthTech",
    "Biotech", "Pharmaceutical", "Insurance",
    "SaaS", "FinTech", "E-Commerce", "Education", "Telecom",
    "Government", "Defense", "Logistics", "Real Estate",
]


def _extract_industries(text: str) -> list[str]:
    """Scan the full resume text for industry-related terms."""
    found: list[str] = []
    for term in _INDUSTRY_TERMS:
        if re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE):
            found.append(term)
    return found
