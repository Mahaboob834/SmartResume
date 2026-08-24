"""
LLM-powered resume <-> job-description matching.

Design:
  - `build_prompt()` constructs the exact prompt sent to the LLM. This is
    intentionally kept as a single, readable, well-documented function so
    it can be copy-pasted into the README ("LLM prompts" deliverable) and
    tuned independently of the rest of the app.
  - `score_with_llm()` calls Anthropic's Messages API, asking the model to
    return strict JSON: {"score": <1-10>, "justification": "...",
    "matched_skills": [...], "missing_skills": [...]}.
  - `score_heuristic()` is a deterministic, dependency-free fallback used
    when no ANTHROPIC_API_KEY is configured, so the project remains fully
    runnable/demoable out of the box. It's also useful as a sanity check
    / cost-free unit-test path.
  - `score_resume_against_job()` is the single public entry point used by
    the API layer; it transparently picks LLM vs heuristic.
"""
import json
import re
from typing import Dict, Any, List

from . import config

try:
    import anthropic
except ImportError:  # pragma: no cover
    anthropic = None


PROMPT_TEMPLATE = """You are an expert technical recruiter. Compare the following resume \
with the job description and rate the candidate's fit on a scale of 1-10 \
(10 = perfect fit), with a clear justification.

Job Description:
\"\"\"
{job_description}
\"\"\"

Candidate Resume:
\"\"\"
{resume_text}
\"\"\"

Extracted candidate skills (for reference): {candidate_skills}
Extracted candidate experience (years): {experience_years}

Respond with ONLY valid JSON, no markdown fences, no extra commentary, in \
exactly this shape:
{{
  "score": <integer 1-10>,
  "justification": "<2-4 sentence explanation citing specific evidence from the resume>",
  "matched_skills": [<skills from the resume that satisfy the job requirements>],
  "missing_skills": [<important skills the job requires that the resume lacks>]
}}
"""


def build_prompt(job_description: str, resume_text: str, candidate_skills: List[str],
                  experience_years: float) -> str:
    return PROMPT_TEMPLATE.format(
        job_description=job_description.strip(),
        resume_text=resume_text.strip()[:6000],  # guard against oversized resumes
        candidate_skills=", ".join(candidate_skills) or "none detected",
        experience_years=experience_years,
    )


def _extract_json(text: str) -> Dict[str, Any]:
    """LLMs occasionally wrap JSON in prose/fences despite instructions;
    this pulls out the first {...} block defensively."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("No JSON object found in LLM response")
    return json.loads(match.group(0))


def score_with_llm(job_description: str, resume_text: str, candidate_skills: List[str],
                    experience_years: float) -> Dict[str, Any]:
    if anthropic is None:
        raise RuntimeError("anthropic package not installed")

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    prompt = build_prompt(job_description, resume_text, candidate_skills, experience_years)

    response = client.messages.create(
        model=config.LLM_MODEL,
        max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )
    raw_text = "".join(block.text for block in response.content if block.type == "text")
    parsed = _extract_json(raw_text)

    return {
        "score": float(parsed.get("score", 0)),
        "justification": parsed.get("justification", "").strip(),
        "matched_skills": list(parsed.get("matched_skills", [])),
        "missing_skills": list(parsed.get("missing_skills", [])),
        "method": "llm",
    }


def score_heuristic(job_required_skills: List[str], candidate_skills: List[str],
                     experience_years: float) -> Dict[str, Any]:
    """
    Deterministic fallback scorer (no external API calls):
      - 70% weight: fraction of required skills the candidate has.
      - 30% weight: experience years, capped/normalized at 8 years.
    """
    required = set(s.lower() for s in job_required_skills)
    have = set(s.lower() for s in candidate_skills)

    matched = sorted(required & have)
    missing = sorted(required - have)

    skill_coverage = (len(matched) / len(required)) if required else 0.5
    experience_component = min(experience_years / 8.0, 1.0)

    raw = 0.7 * skill_coverage + 0.3 * experience_component
    score = round(1 + raw * 9, 1)  # scale 0..1 -> 1..10

    justification = (
        f"Heuristic score: candidate matches {len(matched)}/{len(required) or 'n/a'} "
        f"required skills ({', '.join(matched) if matched else 'none'}) and has "
        f"~{experience_years} years of experience. "
        f"Missing: {', '.join(missing) if missing else 'no major gaps detected'}."
    )

    return {
        "score": score,
        "justification": justification,
        "matched_skills": matched,
        "missing_skills": missing,
        "method": "heuristic",
    }


def score_resume_against_job(job_description: str, job_required_skills: List[str],
                              resume_text: str, candidate_skills: List[str],
                              experience_years: float) -> Dict[str, Any]:
    """Public entry point: tries the LLM if configured, else falls back."""
    if config.LLM_ENABLED:
        try:
            return score_with_llm(job_description, resume_text, candidate_skills, experience_years)
        except Exception as exc:  # noqa: BLE001 - fall back gracefully, but don't hide the error
            fallback = score_heuristic(job_required_skills, candidate_skills, experience_years)
            fallback["justification"] = (
                f"[LLM call failed: {exc}; used heuristic fallback] " + fallback["justification"]
            )
            return fallback
    return score_heuristic(job_required_skills, candidate_skills, experience_years)
