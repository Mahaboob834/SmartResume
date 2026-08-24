import os
from typing import List

from fastapi import FastAPI, Depends, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from . import models, schemas, resume_parser, llm_matcher, config
from .database import engine, get_db, Base

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Smart Resume Screener API",
    description="Parses resumes, extracts structured data, and uses an LLM "
                 "to score candidate fit against a job description.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "llm_enabled": config.LLM_ENABLED, "llm_model": config.LLM_MODEL}


# ---------------------------------------------------------------- Jobs ----
@app.post("/jobs", response_model=schemas.JobOut)
def create_job(payload: schemas.JobCreate, db: Session = Depends(get_db)):
    skills = resume_parser.parse_job_description(payload.raw_text)
    job = models.JobDescription(title=payload.title, raw_text=payload.raw_text, required_skills=skills)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@app.get("/jobs", response_model=List[schemas.JobOut])
def list_jobs(db: Session = Depends(get_db)):
    return db.query(models.JobDescription).order_by(models.JobDescription.created_at.desc()).all()


@app.get("/jobs/{job_id}", response_model=schemas.JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(models.JobDescription, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


# ------------------------------------------------------------- Resumes ----
@app.post("/resumes/upload", response_model=List[schemas.ResumeOut])
async def upload_resumes(files: List[UploadFile] = File(...), db: Session = Depends(get_db)):
    created = []
    for f in files:
        content = await f.read()
        parsed = resume_parser.parse_resume(f.filename, content)

        # persist the raw file for reviewer traceability
        save_path = os.path.join(config.UPLOAD_DIR, f.filename)
        with open(save_path, "wb") as out:
            out.write(content)

        resume = models.Resume(
            candidate_name=parsed["candidate_name"],
            filename=parsed["filename"],
            raw_text=parsed["raw_text"],
            skills=parsed["skills"],
            education=parsed["education"],
            experience_years=parsed["experience_years"],
            experience_entries=parsed["experience_entries"],
            emails=parsed["emails"],
            phones=parsed["phones"],
        )
        db.add(resume)
        db.commit()
        db.refresh(resume)
        created.append(resume)
    return created


@app.get("/resumes", response_model=List[schemas.ResumeOut])
def list_resumes(db: Session = Depends(get_db)):
    return db.query(models.Resume).order_by(models.Resume.created_at.desc()).all()


@app.get("/resumes/{resume_id}", response_model=schemas.ResumeOut)
def get_resume(resume_id: int, db: Session = Depends(get_db)):
    resume = db.get(models.Resume, resume_id)
    if not resume:
        raise HTTPException(404, "Resume not found")
    return resume


# -------------------------------------------------------------- Matching --
@app.post("/match/{job_id}", response_model=List[schemas.CandidateResult])
def match_all_resumes_to_job(job_id: int, db: Session = Depends(get_db)):
    """Score every uploaded resume against the given job description."""
    job = db.get(models.JobDescription, job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    resumes = db.query(models.Resume).all()
    if not resumes:
        raise HTTPException(400, "No resumes uploaded yet")

    results = []
    for resume in resumes:
        outcome = llm_matcher.score_resume_against_job(
            job_description=job.raw_text,
            job_required_skills=job.required_skills or [],
            resume_text=resume.raw_text,
            candidate_skills=resume.skills or [],
            experience_years=resume.experience_years or 0.0,
        )

        match = models.MatchResult(
            job_id=job.id,
            resume_id=resume.id,
            score=outcome["score"],
            justification=outcome["justification"],
            matched_skills=outcome["matched_skills"],
            missing_skills=outcome["missing_skills"],
            method=outcome["method"],
        )
        db.add(match)
        db.commit()
        db.refresh(match)

        results.append(schemas.CandidateResult(
            resume_id=resume.id,
            candidate_name=resume.candidate_name,
            filename=resume.filename,
            score=match.score,
            justification=match.justification,
            matched_skills=match.matched_skills,
            missing_skills=match.missing_skills,
            method=match.method,
        ))

    results.sort(key=lambda r: r.score, reverse=True)
    return results


@app.get("/candidates/{job_id}", response_model=List[schemas.CandidateResult])
def shortlisted_candidates(job_id: int, min_score: float = 0.0, db: Session = Depends(get_db)):
    """Return the most recent match result per resume for this job,
    sorted by score, optionally filtered by a minimum score threshold."""
    job = db.get(models.JobDescription, job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    matches = (
        db.query(models.MatchResult)
        .filter(models.MatchResult.job_id == job_id)
        .order_by(models.MatchResult.resume_id, models.MatchResult.created_at.desc())
        .all()
    )

    latest_by_resume = {}
    for m in matches:
        if m.resume_id not in latest_by_resume:
            latest_by_resume[m.resume_id] = m

    results = []
    for m in latest_by_resume.values():
        if m.score < min_score:
            continue
        resume = db.get(models.Resume, m.resume_id)
        results.append(schemas.CandidateResult(
            resume_id=resume.id,
            candidate_name=resume.candidate_name,
            filename=resume.filename,
            score=m.score,
            justification=m.justification,
            matched_skills=m.matched_skills,
            missing_skills=m.missing_skills,
            method=m.method,
        ))

    results.sort(key=lambda r: r.score, reverse=True)
    return results


# Serve the static dashboard (optional frontend) at "/"
frontend_dir = os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
if os.path.isdir(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
