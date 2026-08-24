from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, Float, JSON
from sqlalchemy.orm import relationship
from .database import Base


class JobDescription(Base):
    __tablename__ = "job_descriptions"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    raw_text = Column(Text, nullable=False)
    required_skills = Column(JSON, default=list)  # extracted/normalized skills
    created_at = Column(DateTime, default=datetime.utcnow)

    matches = relationship("MatchResult", back_populates="job", cascade="all, delete-orphan")


class Resume(Base):
    __tablename__ = "resumes"

    id = Column(Integer, primary_key=True, index=True)
    candidate_name = Column(String(255), default="Unknown Candidate")
    filename = Column(String(255), nullable=False)
    raw_text = Column(Text, nullable=False)

    skills = Column(JSON, default=list)
    education = Column(JSON, default=list)
    experience_years = Column(Float, default=0.0)
    experience_entries = Column(JSON, default=list)
    emails = Column(JSON, default=list)
    phones = Column(JSON, default=list)

    created_at = Column(DateTime, default=datetime.utcnow)

    matches = relationship("MatchResult", back_populates="resume", cascade="all, delete-orphan")


class MatchResult(Base):
    __tablename__ = "match_results"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("job_descriptions.id"))
    resume_id = Column(Integer, ForeignKey("resumes.id"))

    score = Column(Float, nullable=False)          # 1-10
    justification = Column(Text, nullable=False)
    matched_skills = Column(JSON, default=list)
    missing_skills = Column(JSON, default=list)
    method = Column(String(20), default="llm")      # "llm" or "heuristic"
    created_at = Column(DateTime, default=datetime.utcnow)

    job = relationship("JobDescription", back_populates="matches")
    resume = relationship("Resume", back_populates="matches")
