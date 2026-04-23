import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "healthcare-job-search-dev-key")
    RESUME_PATH = os.getenv(
        "RESUME_PATH", os.path.join("Resume", "Mike Sipes Resume.txt")
    )

    # Adzuna API — free tier at https://developer.adzuna.com/
    ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID", "")
    ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY", "")

    # JSearch via RapidAPI — free tier at https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch
    JSEARCH_API_KEY = os.getenv("JSEARCH_API_KEY", "")

    # Anthropic (Claude AI matching) — https://console.anthropic.com/
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
