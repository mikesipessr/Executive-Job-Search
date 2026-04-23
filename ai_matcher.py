"""AI-powered job matching using the Claude API with prompt caching."""

import json
import logging

import anthropic

from job_searcher import Job

logger = logging.getLogger(__name__)

MODEL = "claude-haiku-4-5-20251001"
MAX_TOKENS = 4096
MAX_DESC_CHARS = 800


def ai_score_jobs(jobs: list[Job], resume_text: str, api_key: str) -> None:
    """Score jobs against a resume using Claude. Mutates Job objects in place.

    Sends a single batched API call with the resume cached in the system
    message. On failure, leaves ai_* fields at their defaults (0 / empty)
    so the caller can fall back to keyword scores.
    """
    if not jobs:
        return

    client = anthropic.Anthropic(api_key=api_key)

    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=_build_system(resume_text),
        messages=_build_messages(jobs),
    )

    raw_text = response.content[0].text
    _parse_response(raw_text, jobs)

    if hasattr(response, "usage"):
        u = response.usage
        logger.info(
            "AI matcher — input: %d, output: %d, cache_read: %s, cache_create: %s",
            u.input_tokens,
            u.output_tokens,
            getattr(u, "cache_read_input_tokens", "n/a"),
            getattr(u, "cache_creation_input_tokens", "n/a"),
        )


def _build_system(resume_text: str) -> list[dict]:
    """System message: scoring instructions + cached resume text."""
    return [
        {
            "type": "text",
            "text": (
                "You are a job-matching analyst. You will receive a candidate's "
                "resume and a list of job postings. For each job, evaluate how "
                "well the candidate matches and return a JSON array.\n\n"
                "For each job, provide:\n"
                '- "index": the job\'s 0-based index from the input list\n'
                '- "score": integer 0-100 representing match quality. Calibrate:\n'
                "  90-100: near-perfect (title, skills, industry, seniority all align)\n"
                "  70-89: strong match (most key requirements met, minor gaps)\n"
                "  50-69: moderate (relevant skills but gaps in seniority/domain)\n"
                "  30-49: weak (some transferable skills, major misalignment)\n"
                "  0-29: poor (fundamentally different role/industry)\n"
                '- "strengths": list of 2-3 brief strings explaining why the candidate fits\n'
                '- "gaps": list of 0-2 brief strings noting missing qualifications\n'
                '- "summary": one sentence synthesis of the match\n\n'
                "Return ONLY a JSON array. No markdown fences, no explanation."
            ),
        },
        {
            "type": "text",
            "text": f"CANDIDATE RESUME:\n\n{resume_text}",
            "cache_control": {"type": "ephemeral"},
        },
    ]


def _build_messages(jobs: list[Job]) -> list[dict]:
    """User message: all jobs formatted for scoring."""
    entries = []
    for i, job in enumerate(jobs):
        desc = job.description[:MAX_DESC_CHARS]
        entries.append(
            f"[Job {i}]\n"
            f"Title: {job.title}\n"
            f"Company: {job.company}\n"
            f"Location: {job.location or 'Not specified'}\n"
            f"Salary: {job.salary or 'Not listed'}\n"
            f"Description: {desc}"
        )

    user_text = (
        "Score each job below against the candidate resume.\n"
        "Return a JSON array with one object per job.\n\n"
        + "\n\n---\n\n".join(entries)
    )
    return [{"role": "user", "content": user_text}]


def _parse_response(raw_text: str, jobs: list[Job]) -> None:
    """Parse Claude's JSON response and populate ai_* fields on each Job."""
    text = raw_text.strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    results = json.loads(text)
    if not isinstance(results, list):
        logger.warning("AI response is not a JSON array, skipping")
        return

    for item in results:
        idx = item.get("index")
        if idx is None or not isinstance(idx, int) or idx < 0 or idx >= len(jobs):
            continue
        job = jobs[idx]
        job.ai_score = max(0.0, min(100.0, float(item.get("score", 0))))
        job.ai_strengths = list(item.get("strengths", []))[:3]
        job.ai_gaps = list(item.get("gaps", []))[:3]
        job.ai_summary = str(item.get("summary", ""))[:300]
