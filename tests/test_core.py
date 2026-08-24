"""
Lightweight unit tests (no server, no network calls) covering the two
deterministic pieces of the pipeline: resume parsing and the heuristic
fallback scorer. Run with:  pytest tests/test_core.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app import resume_parser, llm_matcher  # noqa: E402

SAMPLE_RESUME = """
Priya Sharma
priya.sharma@email.com | +91 98765 43210

Summary
Backend engineer with 4 years of experience.

Skills
Python, FastAPI, PostgreSQL, Docker, AWS

Experience
Backend Engineer - Fintra Labs (2022 - present)
Software Engineer - Quanta Systems (2020 - 2022)

Education
B.Tech in Computer Science, IIIT (2016 - 2020)
"""

SAMPLE_JOB = """
We need a Backend Engineer with Python, FastAPI, PostgreSQL, Docker and AWS experience.
3+ years of experience required.
"""


def test_extract_skills_finds_known_skills():
    skills = resume_parser.extract_skills(SAMPLE_RESUME)
    for expected in ["python", "fastapi", "postgresql", "docker", "aws"]:
        assert expected in skills


def test_extract_email_and_phone():
    parsed = resume_parser.parse_resume("resume.txt", SAMPLE_RESUME.encode())
    assert "priya.sharma@email.com" in parsed["emails"]
    assert len(parsed["phones"]) >= 1


def test_experience_estimation_from_date_ranges():
    years = resume_parser.estimate_experience_years(SAMPLE_RESUME)
    assert years > 0


def test_candidate_name_guess():
    parsed = resume_parser.parse_resume("resume.txt", SAMPLE_RESUME.encode())
    assert parsed["candidate_name"] == "Priya Sharma"


def test_heuristic_scorer_scales_1_to_10():
    job_skills = resume_parser.parse_job_description(SAMPLE_JOB)
    candidate_skills = resume_parser.extract_skills(SAMPLE_RESUME)
    result = llm_matcher.score_heuristic(job_skills, candidate_skills, experience_years=4)
    assert 1 <= result["score"] <= 10
    assert result["method"] == "heuristic"
    assert "python" in result["matched_skills"]


def test_heuristic_scorer_flags_missing_skills_for_weak_resume():
    job_skills = resume_parser.parse_job_description(SAMPLE_JOB)
    weak_resume_skills = ["excel", "tableau"]
    result = llm_matcher.score_heuristic(job_skills, weak_resume_skills, experience_years=0.5)
    assert result["score"] < 5
    assert len(result["missing_skills"]) > 0


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
