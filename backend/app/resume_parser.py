"""
Resume parsing utilities.

Responsibilities:
  1. Extract raw text from PDF or plain-text resume files.
  2. Extract structured data from that text: skills, education,
     years of experience, contact info.

The skill extraction uses a curated skill taxonomy + regex matching so
results are deterministic and explainable (useful to show in the demo
and to keep the LLM call focused only on *semantic matching*, not on
raw entity extraction).
"""
import re
from io import BytesIO
from typing import List, Dict, Any

from pypdf import PdfReader

# --- A reasonably broad, extensible skill taxonomy -----------------------
SKILL_TAXONOMY = [
    # Languages
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "golang",
    "rust", "ruby", "php", "swift", "kotlin", "scala", "r", "matlab", "sql",
    # Web / backend
    "node.js", "nodejs", "express", "django", "flask", "fastapi", "spring",
    "spring boot", "react", "angular", "vue", "next.js", "graphql", "rest api",
    "microservices", "html", "css", "tailwind",
    # Data / ML
    "machine learning", "deep learning", "nlp", "computer vision",
    "pandas", "numpy", "scikit-learn", "sklearn", "tensorflow", "pytorch",
    "keras", "llm", "large language models", "prompt engineering",
    "data analysis", "data engineering", "data science", "spark", "hadoop",
    "airflow", "etl",
    # Databases
    "mysql", "postgresql", "postgres", "mongodb", "redis", "elasticsearch",
    "sqlite", "cassandra", "dynamodb", "oracle",
    # Cloud / DevOps
    "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ci/cd",
    "jenkins", "github actions", "linux", "git", "github",
    # Soft / project
    "agile", "scrum", "leadership", "project management", "communication",
    "team management", "problem solving",
]

EDUCATION_KEYWORDS = [
    "b.tech", "btech", "bachelor", "b.sc", "bsc", "b.e", "be ",
    "m.tech", "mtech", "master", "m.sc", "msc", "mba", "phd", "ph.d",
    "diploma", "associate degree", "university", "college", "institute of technology",
]

EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3,4}\)?[-.\s]?)?\d{3}[-.\s]?\d{3,4}")
YEARS_EXP_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years|yrs)\s*(?:of)?\s*(?:experience|exp)?",
    re.IGNORECASE,
)
DATE_RANGE_RE = re.compile(
    r"(20\d{2}|19\d{2})\s*(?:-|to|–|—)\s*(20\d{2}|19\d{2}|present|current)",
    re.IGNORECASE,
)


def extract_text_from_pdf(file_bytes: bytes) -> str:
    reader = PdfReader(BytesIO(file_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages)


def extract_text(filename: str, file_bytes: bytes) -> str:
    """Dispatch based on file extension."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return extract_text_from_pdf(file_bytes)
    # Treat everything else (.txt, .md) as plain text
    return file_bytes.decode("utf-8", errors="ignore")


def guess_candidate_name(text: str, filename: str) -> str:
    """
    Heuristic: the candidate's name is very often the first non-empty
    line of the resume (before contact details). Falls back to filename.
    """
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if EMAIL_RE.search(line) or PHONE_RE.search(line):
            continue
        if len(line.split()) <= 5 and len(line) < 60:
            return line
        break
    return filename.rsplit(".", 1)[0].replace("_", " ").title()


def extract_skills(text: str) -> List[str]:
    lower = text.lower()
    found = set()
    for skill in SKILL_TAXONOMY:
        pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
        if re.search(pattern, lower):
            found.add(skill)
    return sorted(found)


def extract_education(text: str) -> List[str]:
    lines = text.splitlines()
    hits = []
    lower_text = text.lower()
    for kw in EDUCATION_KEYWORDS:
        if kw in lower_text:
            # try to grab the containing line for more context
            for line in lines:
                if kw in line.lower():
                    cleaned = line.strip()
                    if cleaned and cleaned not in hits:
                        hits.append(cleaned)
                    break
    return hits[:6]


def estimate_experience_years(text: str) -> float:
    """
    Two strategies, combined:
      1. Look for an explicit "X years of experience" phrase.
      2. Otherwise, sum date ranges found under work-history-like lines.
    """
    explicit = YEARS_EXP_RE.findall(text)
    if explicit:
        try:
            return max(float(x) for x in explicit)
        except ValueError:
            pass

    total_months = 0
    for start, end in DATE_RANGE_RE.findall(text):
        start_year = int(start)
        end_year = 2026 if end.lower() in ("present", "current") else int(end)
        if end_year >= start_year:
            total_months += (end_year - start_year) * 12
    return round(total_months / 12, 1)


def extract_experience_entries(text: str) -> List[str]:
    """Grab lines that look like job-history entries (contain a date range)."""
    entries = []
    for line in text.splitlines():
        if DATE_RANGE_RE.search(line):
            cleaned = line.strip()
            if cleaned and cleaned not in entries:
                entries.append(cleaned)
    return entries[:8]


def parse_resume(filename: str, file_bytes: bytes) -> Dict[str, Any]:
    """Main entry point: returns a structured dict ready to persist."""
    text = extract_text(filename, file_bytes)
    return {
        "filename": filename,
        "raw_text": text,
        "candidate_name": guess_candidate_name(text, filename),
        "skills": extract_skills(text),
        "education": extract_education(text),
        "experience_years": estimate_experience_years(text),
        "experience_entries": extract_experience_entries(text),
        "emails": sorted(set(EMAIL_RE.findall(text))),
        "phones": sorted(set(m.strip() for m in PHONE_RE.findall(text) if len(m.strip()) >= 7)),
    }


def parse_job_description(raw_text: str) -> List[str]:
    """Extract the required-skills list from a job description using the
    same taxonomy, so it can be diffed against candidate skills."""
    return extract_skills(raw_text)
