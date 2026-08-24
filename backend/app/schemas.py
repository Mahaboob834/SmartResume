from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class JobCreate(BaseModel):
    title: str
    raw_text: str


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    raw_text: str
    required_skills: List[str] = []
    created_at: datetime


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    candidate_name: str
    filename: str
    skills: List[str] = []
    education: List[str] = []
    experience_years: float
    experience_entries: List[str] = []
    emails: List[str] = []
    phones: List[str] = []
    created_at: datetime


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    job_id: int
    resume_id: int
    score: float
    justification: str
    matched_skills: List[str] = []
    missing_skills: List[str] = []
    method: str
    created_at: datetime


class CandidateResult(BaseModel):
    resume_id: int
    candidate_name: str
    filename: str
    score: float
    justification: str
    matched_skills: List[str]
    missing_skills: List[str]
    method: str
