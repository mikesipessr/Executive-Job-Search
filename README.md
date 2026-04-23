# Executive Job Search

A Flask web app that parses a resume and matches it against open job listings. Built around an executive-level healthcare / AI resume, but works with any plain-text resume.

## What it does

- Parses a resume (`Resume/Mike Sipes Resume.txt` by default) into a structured profile: name, location, titles, skills, and suggested search queries.
- Searches jobs via two free APIs — **Adzuna** and **JSearch** (RapidAPI) — when keys are configured.
- Scores each result against the resume using keyword/skill overlap, and optionally uses **Anthropic Claude** for deeper match analysis (strengths, gaps, and a written summary).
- Always generates direct search URLs for major job boards (LinkedIn, Indeed, etc.) so the tool is useful even with no API keys configured.
- Provides a `/settings` page to save API keys into a local `.env` file — no config file editing required.

## Project layout

| File | Purpose |
|------|---------|
| `Healthcare_Job_Search.py` | Flask app and routes (`/`, `/search`, `/settings`) |
| `config.py` | Loads env vars via `python-dotenv` |
| `resume_parser.py` | Parses the resume text file into a `ResumeProfile` |
| `job_searcher.py` | Adzuna + JSearch API calls, scoring, board-URL generation |
| `ai_matcher.py` | Anthropic Claude match scoring |
| `templates/` | Jinja2 templates (`base`, `index`, `results`, `settings`) |
| `Resume/` | Source resume (plain text) |

## Setup

Requires Python 3.10+.

```bash
pip install -r requirements.txt
```

## Run

From the project directory:

```bash
python "Healthcare_Job_Search.py"
```

Then open <http://127.0.0.1:5000> in a browser. The app runs in Flask debug mode on port 5000.

On startup the console prints the parsed resume summary (name, skill count, title count, location).

## Configuring API keys

All keys are optional — the app falls back to direct board links when none are set. Add them in either place:

**Option A — `/settings` page** (easiest): open <http://127.0.0.1:5000/settings>, paste keys, save. They are written to `.env` and applied immediately.

**Option B — `.env` file** in the project root:

```
ADZUNA_APP_ID=
ADZUNA_APP_KEY=
JSEARCH_API_KEY=
ANTHROPIC_API_KEY=
```

Where to get keys:
- **Adzuna** — <https://developer.adzuna.com/> (free tier)
- **JSearch** — <https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch> (free tier)
- **Anthropic** — <https://console.anthropic.com/>

## Using a different resume

Set `RESUME_PATH` in `.env` to a path (relative to the project root) pointing at your own plain-text resume:

```
RESUME_PATH=Resume/my_resume.txt
```
