"""Search for jobs using free APIs and generate direct job-board URLs."""

import re
from dataclasses import dataclass, field
from urllib.parse import quote_plus

import requests

from resume_parser import ResumeProfile


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Job:
    title: str
    company: str
    location: str
    description: str
    url: str
    salary: str = ""
    source: str = ""
    match_score: float = 0.0
    matched_skills: list[str] = field(default_factory=list)
    # AI matching fields (populated when Anthropic API key is configured)
    ai_score: float = 0.0
    ai_strengths: list[str] = field(default_factory=list)
    ai_gaps: list[str] = field(default_factory=list)
    ai_summary: str = ""


# ---------------------------------------------------------------------------
# Match scoring
# ---------------------------------------------------------------------------

def score_job(job: Job, profile: ResumeProfile) -> Job:
    """Score how well a job matches the resume profile (0-100)."""
    text = f"{job.title} {job.description}".lower()
    score = 0.0
    matched = []

    # Skill overlap (up to 50 pts) — check both skills and sub_skills
    all_skills = profile.skills + profile.sub_skills
    if all_skills:
        for skill in all_skills:
            if skill.lower() in text:
                matched.append(skill)
        skill_ratio = len(matched) / max(len(all_skills), 1)
        score += skill_ratio * 50

    # Title similarity (up to 30 pts)
    title_lower = job.title.lower()
    for t in profile.titles:
        words = t.lower().split()
        hits = sum(1 for w in words if w in title_lower)
        ratio = hits / max(len(words), 1)
        score = max(score, score + ratio * 30)
        if ratio > 0:
            break  # count best match only

    # Industry match (up to 20 pts)
    for ind in profile.industries:
        if ind.lower() in text:
            score += 10
            break

    # Seniority alignment
    seniority_words = ["principal", "senior", "lead", "staff", "architect", "director"]
    if any(w in title_lower for w in seniority_words):
        score += 10

    job.match_score = min(round(score, 1), 100)
    job.matched_skills = matched
    return job


# ---------------------------------------------------------------------------
# Adzuna API
# ---------------------------------------------------------------------------

ADZUNA_BASE = "https://api.adzuna.com/v1/api/jobs"


def search_adzuna(
    query: str,
    location: str,
    app_id: str,
    app_key: str,
    remote: bool = False,
    results_per_page: int = 20,
    page: int = 1,
    country: str = "us",
) -> list[Job]:
    """Search Adzuna job listings. Returns [] on failure."""
    if not app_id or not app_key:
        return []
    search_query = f"{query} remote" if remote else query
    url = f"{ADZUNA_BASE}/{country}/search/{page}"
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "what": search_query,
        "results_per_page": results_per_page,
        "content-type": "application/json",
    }
    if location and not remote:
        params["where"] = location
    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return []

    jobs = []
    for item in data.get("results", []):
        salary_min = item.get("salary_min")
        salary_max = item.get("salary_max")
        salary = ""
        if salary_min and salary_max:
            salary = f"${salary_min:,.0f} – ${salary_max:,.0f}"
        elif salary_min:
            salary = f"From ${salary_min:,.0f}"

        jobs.append(
            Job(
                title=item.get("title", ""),
                company=item.get("company", {}).get("display_name", "Unknown"),
                location=item.get("location", {}).get("display_name", ""),
                description=_clean_html(item.get("description", "")),
                url=item.get("redirect_url", ""),
                salary=salary,
                source="Adzuna",
            )
        )
    return jobs


# ---------------------------------------------------------------------------
# JSearch (RapidAPI)
# ---------------------------------------------------------------------------

JSEARCH_URL = "https://jsearch.p.rapidapi.com/search"


def search_jsearch(
    query: str,
    location: str,
    api_key: str,
    remote: bool = False,
    num_pages: int = 1,
    page: int = 1,
) -> list[Job]:
    """Search JSearch (aggregates LinkedIn, Indeed, Glassdoor, etc.)."""
    if not api_key:
        return []
    if remote:
        full_query = f"{query} remote"
    elif location:
        full_query = f"{query} in {location}"
    else:
        full_query = query
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }
    params = {
        "query": full_query,
        "page": str(page),
        "num_pages": str(num_pages),
        "remote_jobs_only": "true" if remote else "false",
    }
    try:
        resp = requests.get(JSEARCH_URL, headers=headers, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return []

    jobs = []
    for item in data.get("data", []):
        salary_parts = []
        if item.get("job_min_salary"):
            salary_parts.append(f"${item['job_min_salary']:,.0f}")
        if item.get("job_max_salary"):
            salary_parts.append(f"${item['job_max_salary']:,.0f}")
        salary = " – ".join(salary_parts)

        jobs.append(
            Job(
                title=item.get("job_title", ""),
                company=item.get("employer_name", "Unknown"),
                location=f"{item.get('job_city', '')} {item.get('job_state', '')}".strip(),
                description=item.get("job_description", "")[:500],
                url=item.get("job_apply_link", "") or item.get("job_google_link", ""),
                salary=salary,
                source=item.get("job_publisher", "JSearch"),
            )
        )
    return jobs


# ---------------------------------------------------------------------------
# Direct job-board URL generators (always available, no API key needed)
# ---------------------------------------------------------------------------

def generate_board_urls(query: str, location: str, remote: bool = False) -> list[dict]:
    """Return direct search URLs for major job boards."""
    q = quote_plus(query)
    loc = quote_plus(location) if location and not remote else ""
    remote_q = quote_plus(f"{query} remote")

    if remote:
        boards = [
            {
                "name": "Indeed",
                "url": f"https://www.indeed.com/jobs?q={q}&l=remote&sc=0kf%3Aattr%28DSQF7%29%3B",
                "icon": "briefcase",
            },
            {
                "name": "LinkedIn",
                "url": f"https://www.linkedin.com/jobs/search/?keywords={q}&f_WT=2",
                "icon": "linkedin",
            },
            {
                "name": "Glassdoor",
                "url": f"https://www.glassdoor.com/Job/jobs.htm?sc.keyword={q}&remoteWorkType=1",
                "icon": "star",
            },
            {
                "name": "ZipRecruiter",
                "url": f"https://www.ziprecruiter.com/jobs-search?search={q}&location=Remote",
                "icon": "zap",
            },
            {
                "name": "Google Jobs",
                "url": f"https://www.google.com/search?q={remote_q}&ibp=htl;jobs",
                "icon": "search",
            },
            {
                "name": "Dice",
                "url": f"https://www.dice.com/jobs?q={q}&filters.isRemote=true",
                "icon": "cpu",
            },
        ]
    else:
        boards = [
            {
                "name": "Indeed",
                "url": f"https://www.indeed.com/jobs?q={q}&l={loc}",
                "icon": "briefcase",
            },
            {
                "name": "LinkedIn",
                "url": f"https://www.linkedin.com/jobs/search/?keywords={q}&location={loc}",
                "icon": "linkedin",
            },
            {
                "name": "Glassdoor",
                "url": f"https://www.glassdoor.com/Job/jobs.htm?sc.keyword={q}&locT=C&locKeyword={loc}",
                "icon": "star",
            },
            {
                "name": "ZipRecruiter",
                "url": f"https://www.ziprecruiter.com/jobs-search?search={q}&location={loc}",
                "icon": "zap",
            },
            {
                "name": "Google Jobs",
                "url": f"https://www.google.com/search?q={q}+jobs+{loc}&ibp=htl;jobs",
                "icon": "search",
            },
            {
                "name": "Dice",
                "url": f"https://www.dice.com/jobs?q={q}&location={loc}",
                "icon": "cpu",
            },
        ]
    return boards


# ---------------------------------------------------------------------------
# Unified search
# ---------------------------------------------------------------------------

def search_all(
    query: str,
    location: str,
    profile: ResumeProfile,
    resume_text: str = "",
    remote: bool = False,
    adzuna_id: str = "",
    adzuna_key: str = "",
    jsearch_key: str = "",
    anthropic_key: str = "",
) -> list[Job]:
    """Run all configured API searches, score results, return sorted."""
    all_jobs: list[Job] = []

    all_jobs.extend(search_adzuna(query, location, adzuna_id, adzuna_key, remote=remote))
    all_jobs.extend(search_jsearch(query, location, jsearch_key, remote=remote))

    # Deduplicate by URL
    seen_urls: set[str] = set()
    unique: list[Job] = []
    for job in all_jobs:
        if job.url and job.url not in seen_urls:
            seen_urls.add(job.url)
            score_job(job, profile)
            unique.append(job)

    # AI matching (when configured and there are jobs to score)
    if anthropic_key and unique and resume_text:
        try:
            from ai_matcher import ai_score_jobs
            ai_score_jobs(unique, resume_text, anthropic_key)
        except Exception:
            pass  # silent fallback to keyword scores

    # Sort: AI score primary (when available), keyword score secondary
    unique.sort(key=lambda j: (j.ai_score, j.match_score), reverse=True)
    return unique


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clean_html(text: str) -> str:
    """Strip HTML tags from a string."""
    return re.sub(r"<[^>]+>", "", text).strip()
