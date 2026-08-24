# Smart Resume Screener

Parses resumes (PDF/text), extracts structured candidate data, and uses an
LLM to score how well each candidate matches a job description — with a
justification, matched skills, and gaps — then surfaces a ranked shortlist.

## Live demo flow

1. Paste a job description → it's saved and skills are auto-extracted.
2. Drag & drop resumes (PDF or `.txt`) → each is parsed into structured
   data (skills, education, experience, contact info).
3. Click **"Score all candidates"** → every resume is scored 1–10 against
   the job description via the LLM (or the heuristic fallback if no API
   key is configured).
4. The shortlist panel shows candidates ranked by score, with a written
   justification and a visual diff of matched vs. missing skills.

---

## Architecture

```
smart-resume-screener/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app & all routes
│   │   ├── models.py          # SQLAlchemy ORM models (Job, Resume, MatchResult)
│   │   ├── schemas.py         # Pydantic request/response schemas
│   │   ├── database.py        # SQLite engine/session setup
│   │   ├── resume_parser.py   # PDF/text extraction + structured-data extraction
│   │   ├── llm_matcher.py     # LLM prompt + heuristic fallback scorer
│   │   └── config.py          # env-driven configuration
│   └── requirements.txt
├── frontend/
│   └── index.html             # single-file dashboard (vanilla JS, no build step)
├── sample_data/                # sample job description + 3 sample resumes
├── tests/
│   └── test_core.py           # unit tests for parsing + heuristic scoring
├── .env.example
└── README.md
```

### Data flow

```
Resume file (PDF/txt)
      │
      ▼
resume_parser.parse_resume()
  ├─ extract_text()            (pypdf for PDF, raw decode for txt)
  ├─ extract_skills()          (regex match against a curated skill taxonomy)
  ├─ extract_education()       (keyword-matched lines: B.Tech, M.Sc, MBA, ...)
  ├─ estimate_experience_years()(explicit "X years" phrase, else sums date ranges)
  └─ guess_candidate_name()    (first non-contact line heuristic)
      │
      ▼
Persisted as a `Resume` row (SQLite)

Job description text
      │
      ▼
resume_parser.parse_job_description() → required_skills[]
      │
      ▼
Persisted as a `JobDescription` row

POST /match/{job_id}
      │
      ▼
llm_matcher.score_resume_against_job()
  ├─ if ANTHROPIC_API_KEY set → score_with_llm()  (semantic scoring)
  └─ else                     → score_heuristic() (skill-overlap + experience)
      │
      ▼
Persisted as a `MatchResult` row → returned to the dashboard, sorted by score
```

**Why split deterministic extraction from LLM scoring?**
Field extraction (skills, dates, emails) is done with regex/taxonomy matching
rather than the LLM, because it's cheap, deterministic, fast, and trivially
testable. The LLM is reserved for the part that actually needs judgment:
*semantic* fit — reading the resume's narrative and the JD's intent and
reasoning about whether the candidate is a good hire, not just a keyword
match. This also keeps LLM prompts small (only the free-text sections are
sent), which keeps latency and cost down.

---

## LLM usage

**Where it's called:** `backend/app/llm_matcher.py` → `score_with_llm()`,
using the Anthropic Messages API (`claude-sonnet-4-5` by default, configurable
via `LLM_MODEL`).

**Exact prompt template** (see `PROMPT_TEMPLATE` in `llm_matcher.py`):

```
You are an expert technical recruiter. Compare the following resume with the
job description and rate the candidate's fit on a scale of 1-10 (10 = perfect
fit), with a clear justification.

Job Description:
"""
{job_description}
"""

Candidate Resume:
"""
{resume_text}
"""

Extracted candidate skills (for reference): {candidate_skills}
Extracted candidate experience (years): {experience_years}

Respond with ONLY valid JSON, no markdown fences, no extra commentary, in
exactly this shape:
{
  "score": <integer 1-10>,
  "justification": "<2-4 sentence explanation citing specific evidence from the resume>",
  "matched_skills": [<skills from the resume that satisfy the job requirements>],
  "missing_skills": [<important skills the job requires that the resume lacks>]
}
```

The response is parsed as strict JSON (with a defensive regex fallback in
case the model wraps it in prose/fences) and persisted alongside the resume
and job.

**Fallback behavior:** if `ANTHROPIC_API_KEY` isn't set, or the LLM call
fails for any reason, `score_resume_against_job()` transparently falls back
to `score_heuristic()` — a deterministic scorer (70% skill-overlap weight,
30% experience weight) — so the app is always runnable and the reviewer
never hits a dead end. The response tells you which method was used
(`"method": "llm"` or `"method": "heuristic"`), and the dashboard shows a
`heuristic` / `claude-sonnet-4-5` tag on every card.

---

## Setup

### 1. Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Optional — enables real LLM scoring instead of the heuristic fallback
cp ../.env.example .env
# edit .env and set ANTHROPIC_API_KEY=sk-ant-...

uvicorn app.main:app --reload --port 8000
```

The API is now at `http://localhost:8000` and the dashboard is served at
the same address (`/`), since FastAPI mounts `frontend/` as static files.
Interactive API docs: `http://localhost:8000/docs`.

### 2. Try it with the sample data

```bash
# from the repo root, with the server running
curl -X POST http://localhost:8000/jobs \
  -H "Content-Type: application/json" \
  -d "{\"title\": \"Backend Engineer\", \"raw_text\": \"$(cat sample_data/job_description.txt | sed 's/"/\\"/g' | tr '\n' ' ')\"}"

curl -X POST http://localhost:8000/resumes/upload \
  -F "files=@sample_data/resume_priya_sharma.txt" \
  -F "files=@sample_data/resume_arjun_mehta.txt" \
  -F "files=@sample_data/resume_kavya_iyer.txt"

curl -X POST http://localhost:8000/match/1
```

Or just open `http://localhost:8000` and use the dashboard — paste the job
description, drag in the sample resumes, and click **Score**.

### 3. Run tests

```bash
pip install pytest
pytest tests/test_core.py -v
```

---

## API reference

| Method | Endpoint                | Description                                            |
|--------|--------------------------|----------------------------------------------------------|
| GET    | `/health`                | Backend + LLM status                                    |
| POST   | `/jobs`                  | Create a job description (auto-extracts required skills) |
| GET    | `/jobs`                  | List saved job descriptions                              |
| GET    | `/jobs/{id}`             | Get one job description                                  |
| POST   | `/resumes/upload`        | Upload one or more resume files (PDF/txt), parses & stores |
| GET    | `/resumes`               | List parsed resumes                                       |
| GET    | `/resumes/{id}`          | Get one parsed resume                                     |
| POST   | `/match/{job_id}`        | Score every uploaded resume against a job (LLM or heuristic) |
| GET    | `/candidates/{job_id}`   | Ranked shortlist for a job, optional `?min_score=` filter |

Full interactive docs (Swagger UI) at `/docs` once the server is running.

---

## Design decisions & trade-offs

- **SQLite by default** — zero setup for review/demo; `DATABASE_URL` can be
  pointed at Postgres/MySQL for production via SQLAlchemy without code changes.
- **Skill taxonomy over NLP/NER model** — a curated, extensible keyword list
  (`SKILL_TAXONOMY` in `resume_parser.py`) keeps extraction fast, dependency-light,
  and fully explainable. Trade-off: skills outside the taxonomy won't be
  detected by the *structured* extraction (though the LLM still sees the full
  resume text, so it can reason about skills the taxonomy misses).
- **Heuristic fallback is a first-class feature, not a stub** — it makes the
  project runnable/demoable with zero API cost or key setup, and gives a
  cheap regression check for the scoring pipeline in `tests/test_core.py`.
- **Known limitation:** experience-year estimation from date ranges is a
  heuristic (sums year gaps found near "YYYY–YYYY" patterns) and can be
  thrown off by unrelated date ranges (e.g., education years) in a resume
  without clear section headers. An explicit "X years of experience" phrase,
  when present, takes priority and avoids this.

## Recording the demo video

Suggested 2–3 min walkthrough:
1. Show the empty dashboard, explain the 3 panels.
2. Paste `sample_data/job_description.txt`, save it.
3. Drag in the 3 sample resumes from `sample_data/`, upload.
4. Click "Score all candidates" — narrate the ranked shortlist and point out
   the matched/missing skill chips and justification text.
5. Briefly show `backend/app/llm_matcher.py` — the prompt template and the
   heuristic fallback — to explain the LLM integration and code structure.
