"""
Database models and initialization using SQLModel + SQLite.
"""
import json
from datetime import datetime
from typing import Optional, List
from sqlmodel import SQLModel, Field, Session, create_engine, select
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "jobautopilot.db"
DB_PATH.parent.mkdir(exist_ok=True)

engine = create_engine(f"sqlite:///{DB_PATH}", echo=False)


# ─── MODELS ──────────────────────────────────────────────────────────────────

class Profile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    # Personal
    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    # Work auth
    work_authorization: str = "US Citizen"
    requires_sponsorship: bool = False
    # Preferences
    desired_salary: str = ""
    salary_min: int = 0
    notice_period: str = "2 weeks"
    # Education JSON
    education_json: str = "[]"
    # Experience JSON
    experience_json: str = "[]"
    # Skills (comma separated)
    skills: str = ""
    # Common Q&A JSON
    qa_json: str = "[]"
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class Resume(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = "Base Resume"
    content: str = ""          # Plain text
    docx_path: str = ""        # Path to generated DOCX
    is_base: bool = True
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class Job(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    url: str
    company: str = ""
    title: str = ""
    location: str = ""
    job_description: str = ""
    platform: str = "unknown"   # greenhouse, lever, indeed, workday, generic
    ats_score: int = 0
    match_percent: int = 0
    status: str = "queued"      # queued, ready, applying, applied, failed
    resume_id: Optional[int] = None
    tailored_resume: str = ""
    cover_letter: str = ""
    missing_keywords: str = "[]"
    notes: str = ""
    added_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class Application(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int
    company: str = ""
    title: str = ""
    url: str = ""
    platform: str = ""
    status: str = "applied"     # applied, reviewing, phone_screen, interview, offer, rejected
    ats_score: int = 0
    applied_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    last_update: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    confirmation_email: bool = False
    interview_date: str = ""
    notes: str = ""
    follow_up_sent: bool = False


# ─── HELPERS ─────────────────────────────────────────────────────────────────

def get_session():
    with Session(engine) as session:
        yield session


def init_db():
    SQLModel.metadata.create_all(engine)
    # Create default profile if none exists
    with Session(engine) as session:
        profile = session.exec(select(Profile)).first()
        if not profile:
            default_qa = [
                {"q": "Are you authorized to work in the US?", "a": "Yes, I am authorized to work in the United States."},
                {"q": "Do you require sponsorship?", "a": "No, I do not require sponsorship."},
                {"q": "When can you start?", "a": "I can start within 2 weeks of receiving an offer."},
            ]
            session.add(Profile(
                email="tirthshah422@gmail.com",
                qa_json=json.dumps(default_qa)
            ))
            session.commit()
