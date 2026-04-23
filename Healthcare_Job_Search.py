"""Executive Job Search — Flask web app that matches your resume to open positions."""

import os
from flask import Flask, render_template, request, session, redirect, url_for

from config import Config
from resume_parser import parse_resume
from job_searcher import search_all, generate_board_urls

app = Flask(__name__)
app.config.from_object(Config)

# ---------------------------------------------------------------------------
# Load resume once at startup
# ---------------------------------------------------------------------------

_resume_path = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), Config.RESUME_PATH
)
profile = parse_resume(_resume_path)

with open(_resume_path, "r", encoding="utf-8-sig") as _f:
    resume_text = _f.read()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Home page: resume summary + search form."""
    suggested_queries = profile.search_queries
    return render_template(
        "index.html",
        profile=profile,
        suggested_queries=suggested_queries,
    )


@app.route("/search")
def search():
    """Run a job search and display results."""
    query = request.args.get("q", "").strip()
    location = request.args.get("location", "").strip()
    remote = request.args.get("remote", "1") == "1"
    if not query:
        return redirect(url_for("index"))

    # API searches (if keys configured)
    jobs = search_all(
        query=query,
        location=location,
        profile=profile,
        resume_text=resume_text,
        remote=remote,
        adzuna_id=Config.ADZUNA_APP_ID,
        adzuna_key=Config.ADZUNA_APP_KEY,
        jsearch_key=Config.JSEARCH_API_KEY,
        anthropic_key=Config.ANTHROPIC_API_KEY,
    )

    # Always generate direct board links
    board_links = generate_board_urls(query, location, remote=remote)

    has_api_keys = bool(Config.ADZUNA_APP_ID or Config.JSEARCH_API_KEY)
    has_ai = bool(Config.ANTHROPIC_API_KEY)

    return render_template(
        "results.html",
        profile=profile,
        jobs=jobs,
        board_links=board_links,
        query=query,
        location=location,
        remote=remote,
        has_api_keys=has_api_keys,
        has_ai=has_ai,
    )


@app.route("/settings", methods=["GET", "POST"])
def settings():
    """View / update API key configuration."""
    saved = False
    if request.method == "POST":
        adzuna_id = request.form.get("adzuna_id", "").strip()
        adzuna_key = request.form.get("adzuna_key", "").strip()
        jsearch_key = request.form.get("jsearch_key", "").strip()
        anthropic_key = request.form.get("anthropic_key", "").strip()

        # Write keys to .env file (persists across restarts)
        env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
        lines = [
            f"ADZUNA_APP_ID={adzuna_id}",
            f"ADZUNA_APP_KEY={adzuna_key}",
            f"JSEARCH_API_KEY={jsearch_key}",
            f"ANTHROPIC_API_KEY={anthropic_key}",
        ]
        with open(env_path, "w") as f:
            f.write("\n".join(lines) + "\n")

        # Update live config so keys take effect immediately
        Config.ADZUNA_APP_ID = adzuna_id
        Config.ADZUNA_APP_KEY = adzuna_key
        Config.JSEARCH_API_KEY = jsearch_key
        Config.ANTHROPIC_API_KEY = anthropic_key
        saved = True

    return render_template(
        "settings.html",
        config=Config,
        saved=saved,
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print(f"\n  Resume loaded: {profile.name}")
    print(f"  Skills found:  {len(profile.skills)}")
    print(f"  Titles found:  {len(profile.titles)}")
    print(f"  Location:      {profile.location}")
    print(f"\n  Open http://127.0.0.1:5000 in your browser\n")
    app.run(debug=True, port=5000)
