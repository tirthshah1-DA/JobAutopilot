"""
JobAutopilot — FastAPI Backend
Run with: uvicorn main:app --reload --port 8000
"""
import asyncio
import json
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from sqlmodel import Session, select
from pydantic import BaseModel
from dotenv import load_dotenv

# Add backend dir to path
sys.path.insert(0, str(Path(__file__).parent))

from database import engine, init_db, Profile, Resume, Job, Application
from ats_engine import score_resume, extract_keywords
from ai_engine import customize_resume, generate_cover_letter, answer_form_question
from job_scraper import scrape_job, detect_platform
from resume_engine import (
    save_resume_docx, save_resume_text, load_resume_text,
    parse_pdf_resume, parse_docx_resume, save_tailored_resume
)

load_dotenv()

# ─── APP INIT ────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="JobAutopilot API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# Active bot sessions (job_id -> asyncio.Task)
active_bots: Dict[int, Any] = {}
bot_status: Dict[int, str] = {}


# ─── PYDANTIC MODELS ─────────────────────────────────────────────────────────

class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    work_authorization: Optional[str] = None
    requires_sponsorship: Optional[bool] = None
    desired_salary: Optional[str] = None
    notice_period: Optional[str] = None
    education_json: Optional[str] = None
    experience_json: Optional[str] = None
    skills: Optional[str] = None
    qa_json: Optional[str] = None


class JobAdd(BaseModel):
    url: str
    notes: Optional[str] = ""


class ApplicationUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    interview_date: Optional[str] = None
    follow_up_sent: Optional[bool] = None


class ResumeText(BaseModel):
    content: str
    name: Optional[str] = "Base Resume"


# ─── HELPERS ─────────────────────────────────────────────────────────────────

def get_profile() -> Profile:
    with Session(engine) as session:
        profile = session.exec(select(Profile)).first()
        if not profile:
            profile = Profile(email="tirthshah422@gmail.com")
            session.add(profile)
            session.commit()
            session.refresh(profile)
        return profile


def profile_to_dict(p: Profile) -> dict:
    return {
        "id": p.id, "full_name": p.full_name, "email": p.email,
        "phone": p.phone, "location": p.location, "linkedin_url": p.linkedin_url,
        "github_url": p.github_url, "portfolio_url": p.portfolio_url,
        "work_authorization": p.work_authorization,
        "requires_sponsorship": p.requires_sponsorship,
        "desired_salary": p.desired_salary, "notice_period": p.notice_period,
        "education_json": p.education_json, "experience_json": p.experience_json,
        "skills": p.skills, "qa_json": p.qa_json,
    }


# ─── ROUTES: ROOT ────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    index = FRONTEND_DIR / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {"message": "JobAutopilot API running", "docs": "/docs"}


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


# ─── ROUTES: PROFILE ─────────────────────────────────────────────────────────

@app.get("/api/profile")
async def get_profile_route():
    return profile_to_dict(get_profile())


@app.put("/api/profile")
async def update_profile(data: ProfileUpdate):
    with Session(engine) as session:
        profile = session.exec(select(Profile)).first()
        if not profile:
            profile = Profile()
            session.add(profile)

        for field, value in data.model_dump(exclude_none=True).items():
            setattr(profile, field, value)
        profile.updated_at = datetime.utcnow().isoformat()
        session.commit()
        session.refresh(profile)
        return profile_to_dict(profile)


# ─── ROUTES: RESUME ──────────────────────────────────────────────────────────

@app.get("/api/resume")
async def get_resume():
    with Session(engine) as session:
        resume = session.exec(select(Resume).where(Resume.is_base == True)).first()
        if not resume:
            return {"content": "", "name": "Base Resume"}
        return {"content": resume.content, "name": resume.name, "id": resume.id}


@app.post("/api/resume")
async def save_resume_route(data: ResumeText):
    with Session(engine) as session:
        resume = session.exec(select(Resume).where(Resume.is_base == True)).first()
        if not resume:
            resume = Resume()
            session.add(resume)
        resume.content = data.content
        resume.name = data.name or "Base Resume"
        resume.is_base = True

        # Generate DOCX
        docx_path = save_resume_docx(data.content, "resume.docx")
        resume.docx_path = docx_path

        session.commit()
        session.refresh(resume)
        return {"success": True, "id": resume.id, "docx_path": docx_path}


@app.post("/api/resume/upload")
async def upload_resume(file: UploadFile = File(...)):
    """Upload PDF or DOCX resume — extract text automatically."""
    content = await file.read()
    tmp_path = Path("data") / "tmp_upload" / file.filename
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path.write_bytes(content)

    if file.filename.endswith(".pdf"):
        text = parse_pdf_resume(str(tmp_path))
    elif file.filename.endswith(".docx"):
        text = parse_docx_resume(str(tmp_path))
    else:
        text = content.decode("utf-8", errors="ignore")

    tmp_path.unlink(missing_ok=True)
    return {"text": text, "filename": file.filename}


@app.get("/api/resume/score")
async def quick_score(job_id: int):
    """Score base resume against a specific job."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        resume = session.exec(select(Resume).where(Resume.is_base == True)).first()
        if not job or not resume:
            raise HTTPException(404, "Job or resume not found")
        result = score_resume(resume.content, job.job_description)
        return result


# ─── ROUTES: JOBS ────────────────────────────────────────────────────────────

@app.post("/api/jobs")
async def add_job(data: JobAdd, background_tasks: BackgroundTasks):
    """Add a job URL — auto-scrapes JD and scores against resume."""
    with Session(engine) as session:
        job = Job(url=data.url, notes=data.notes or "")
        session.add(job)
        session.commit()
        session.refresh(job)
        job_id = job.id

    # Scrape in background
    background_tasks.add_task(_scrape_and_score_job, job_id, data.url)
    return {"id": job_id, "status": "scraping", "message": "Job added — scraping JD..."}


async def _scrape_and_score_job(job_id: int, url: str):
    """Background task: scrape JD, score, customize resume."""
    try:
        scraped = await scrape_job(url)
        with Session(engine) as session:
            job = session.get(Job, job_id)
            if not job:
                return
            job.title = scraped.get("title", "")
            job.company = scraped.get("company", "")
            job.location = scraped.get("location", "")
            job.job_description = scraped.get("job_description", "")
            job.platform = scraped.get("platform", "generic")

            # Score against base resume
            resume = session.exec(select(Resume).where(Resume.is_base == True)).first()
            if resume and resume.content and job.job_description:
                score = score_resume(resume.content, job.job_description)
                job.ats_score = score["total"]
                job.match_percent = score["match_percent"]
                job.missing_keywords = json.dumps(score["missing_keywords"])

                # Auto-customize if score < 90
                if score["total"] < 90:
                    missing = score["missing_keywords"]
                    tailored = customize_resume(
                        resume.content, job.job_description, missing,
                        job.company, job.title
                    )
                    job.tailored_resume = tailored
                    # Re-score tailored
                    new_score = score_resume(tailored, job.job_description)
                    job.ats_score = new_score["total"]
                else:
                    job.tailored_resume = resume.content

                # Generate cover letter
                profile = session.exec(select(Profile)).first()
                if profile:
                    p_dict = profile_to_dict(profile)
                    cover = generate_cover_letter(
                        job.tailored_resume, job.job_description,
                        job.company, job.title, p_dict
                    )
                    job.cover_letter = cover

            job.status = "ready"
            session.commit()
    except Exception as e:
        with Session(engine) as session:
            job = session.get(Job, job_id)
            if job:
                job.status = "error"
                session.commit()
        print(f"[Scraper] Error for job {job_id}: {e}")


@app.get("/api/jobs")
async def list_jobs(status: Optional[str] = None):
    with Session(engine) as session:
        q = select(Job)
        if status:
            q = q.where(Job.status == status)
        jobs = session.exec(q.order_by(Job.id.desc())).all()
        return [_job_to_dict(j) for j in jobs]


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: int):
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        return _job_to_dict(job)


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: int):
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if job:
            session.delete(job)
            session.commit()
    return {"success": True}


@app.post("/api/jobs/{job_id}/rescore")
async def rescore_job(job_id: int):
    """Re-score and re-customize resume for a job."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        resume = session.exec(select(Resume).where(Resume.is_base == True)).first()
        if not job or not resume:
            raise HTTPException(404, "Not found")
        if not job.job_description:
            raise HTTPException(400, "No job description — rescrape first")

        score = score_resume(resume.content, job.job_description)
        missing = score["missing_keywords"]

        tailored = customize_resume(
            resume.content, job.job_description, missing, job.company, job.title
        )
        job.tailored_resume = tailored
        new_score = score_resume(tailored, job.job_description)
        job.ats_score = new_score["total"]
        job.match_percent = new_score["match_percent"]
        job.missing_keywords = json.dumps(missing)

        session.commit()
        return {"ats_score": job.ats_score, "match_percent": job.match_percent, "score_data": new_score}


@app.post("/api/jobs/{job_id}/apply")
async def start_apply(job_id: int, background_tasks: BackgroundTasks):
    """Launch the browser bot to fill the application form."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        if job.status not in ("ready", "failed"):
            raise HTTPException(400, f"Job not ready (status: {job.status})")

        profile = session.exec(select(Profile)).first()
        if not profile:
            raise HTTPException(400, "Please complete your profile first")

        job.status = "applying"
        session.commit()
        p_dict = profile_to_dict(profile)
        resume_text = job.tailored_resume or ""
        cover_letter = job.cover_letter or ""
        platform = job.platform or "generic"
        url = job.url
        jd = job.job_description

    bot_status[job_id] = "launching"
    background_tasks.add_task(_run_bot, job_id, url, platform, p_dict, resume_text, cover_letter, jd)
    return {"status": "launching", "message": "Browser bot launching — check your screen!"}


async def _run_bot(job_id, url, platform, profile, resume_text, cover_letter, jd):
    """Run the appropriate automation bot."""
    from automation.greenhouse import GreenhouseAutomation
    from automation.lever import LeverAutomation
    from automation.indeed import IndeedAutomation, ZipRecruiterAutomation
    from automation.generic import GenericAutomation, AshbyAutomation

    def status_cb(msg):
        bot_status[job_id] = msg
        print(f"[BOT {job_id}] {msg}")

    # Save tailored resume as DOCX
    docx_path = save_tailored_resume(resume_text, job_id)

    try:
        if platform in ("greenhouse", "greenhouse_embedded"):
            bot = GreenhouseAutomation(profile, status_cb)
            result = await bot.apply(url, profile, docx_path, cover_letter, jd)
        elif platform in ("lever", "lever_embedded"):
            bot = LeverAutomation(profile, status_cb)
            result = await bot.apply(url, profile, docx_path, cover_letter, jd)
        elif platform == "indeed":
            bot = IndeedAutomation(profile, status_cb)
            result = await bot.apply(url, profile, docx_path, cover_letter, jd)
        elif platform == "ziprecruiter":
            bot = ZipRecruiterAutomation(profile, status_cb)
            result = await bot.apply(url, profile, docx_path, cover_letter, jd)
        elif platform == "ashby":
            bot = AshbyAutomation(profile, status_cb)
            result = await bot.apply(url, profile, docx_path, cover_letter, jd)
        else:
            bot = GenericAutomation(profile, status_cb)
            result = await bot.apply(url, profile, docx_path, cover_letter, jd, platform)

        with Session(engine) as session:
            job = session.get(Job, job_id)
            if job:
                job.status = "ready_for_review" if result.get("success") else "failed"
                session.commit()
        bot_status[job_id] = result.get("status", "done")

    except Exception as e:
        bot_status[job_id] = f"error: {e}"
        with Session(engine) as session:
            job = session.get(Job, job_id)
            if job:
                job.status = "failed"
                session.commit()


@app.post("/api/jobs/{job_id}/confirm-applied")
async def confirm_applied(job_id: int):
    """User confirms they submitted the application."""
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(404)
        profile = session.exec(select(Profile)).first()

        # Move to applications
        app = Application(
            job_id=job_id,
            company=job.company,
            title=job.title,
            url=job.url,
            platform=job.platform,
            status="applied",
            ats_score=job.ats_score,
            applied_at=datetime.utcnow().isoformat(),
            last_update=datetime.utcnow().isoformat(),
        )
        session.add(app)
        job.status = "applied"
        session.commit()
        return {"success": True, "application_id": app.id}


@app.get("/api/jobs/{job_id}/bot-status")
async def get_bot_status(job_id: int):
    return {"status": bot_status.get(job_id, "idle")}


def _job_to_dict(j: Job) -> dict:
    return {
        "id": j.id, "url": j.url, "company": j.company, "title": j.title,
        "location": j.location, "platform": j.platform, "status": j.status,
        "ats_score": j.ats_score, "match_percent": j.match_percent,
        "has_tailored_resume": bool(j.tailored_resume),
        "has_cover_letter": bool(j.cover_letter),
        "cover_letter": j.cover_letter,
        "tailored_resume": j.tailored_resume,
        "job_description": j.job_description[:500] if j.job_description else "",
        "missing_keywords": json.loads(j.missing_keywords) if j.missing_keywords else [],
        "notes": j.notes, "added_at": j.added_at,
    }


# ─── ROUTES: APPLICATIONS ────────────────────────────────────────────────────

@app.get("/api/applications")
async def list_applications(status: Optional[str] = None):
    with Session(engine) as session:
        q = select(Application)
        if status:
            q = q.where(Application.status == status)
        apps = session.exec(q.order_by(Application.applied_at.desc())).all()
        return [_app_to_dict(a) for a in apps]


@app.put("/api/applications/{app_id}")
async def update_application(app_id: int, data: ApplicationUpdate):
    with Session(engine) as session:
        app = session.get(Application, app_id)
        if not app:
            raise HTTPException(404)
        for field, value in data.model_dump(exclude_none=True).items():
            setattr(app, field, value)
        app.last_update = datetime.utcnow().isoformat()
        session.commit()
        return _app_to_dict(app)


@app.delete("/api/applications/{app_id}")
async def delete_application(app_id: int):
    with Session(engine) as session:
        app = session.get(Application, app_id)
        if app:
            session.delete(app)
            session.commit()
    return {"success": True}


def _app_to_dict(a: Application) -> dict:
    return {
        "id": a.id, "job_id": a.job_id, "company": a.company, "title": a.title,
        "url": a.url, "platform": a.platform, "status": a.status,
        "ats_score": a.ats_score, "applied_at": a.applied_at,
        "last_update": a.last_update, "confirmation_email": a.confirmation_email,
        "interview_date": a.interview_date, "notes": a.notes,
        "follow_up_sent": a.follow_up_sent,
    }


# ─── ROUTES: DASHBOARD ───────────────────────────────────────────────────────

@app.get("/api/dashboard")
async def dashboard():
    today = datetime.utcnow().strftime("%Y-%m-%d")
    with Session(engine) as session:
        all_apps = session.exec(select(Application)).all()
        jobs_queued = len(session.exec(select(Job).where(Job.status.in_(["queued", "ready"]))).all())
        jobs_ready = len(session.exec(select(Job).where(Job.status == "ready")).all())

        today_apps = [a for a in all_apps if a.applied_at.startswith(today)]
        interviews = [a for a in all_apps if a.status == "interview"]
        offers = [a for a in all_apps if a.status == "offer"]
        scored = [a for a in all_apps if a.ats_score]
        avg_ats = int(sum(a.ats_score for a in scored) / len(scored)) if scored else 0

        status_counts = {}
        for a in all_apps:
            status_counts[a.status] = status_counts.get(a.status, 0) + 1

        return {
            "today_applied": len(today_apps),
            "total_applied": len(all_apps),
            "jobs_queued": jobs_queued,
            "jobs_ready": jobs_ready,
            "interviews": len(interviews),
            "offers": len(offers),
            "avg_ats_score": avg_ats,
            "status_counts": status_counts,
            "recent_applications": [_app_to_dict(a) for a in sorted(all_apps, key=lambda x: x.applied_at, reverse=True)[:5]],
        }


# ─── ROUTES: GMAIL ───────────────────────────────────────────────────────────

@app.get("/api/gmail/status")
async def gmail_status():
    from gmail_client import is_connected
    return {"connected": is_connected()}


@app.post("/api/gmail/authorize")
async def gmail_authorize():
    from gmail_client import authorize
    try:
        success = authorize()
        return {"success": success}
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/api/gmail/scan")
async def gmail_scan():
    """Scan inbox for application updates."""
    from gmail_client import get_recent_emails, scan_for_updates
    with Session(engine) as session:
        apps = session.exec(select(Application).where(Application.status == "applied")).all()
        apps_list = [_app_to_dict(a) for a in apps]

    updates = scan_for_updates(apps_list)
    emails = get_recent_emails(days=7, max_results=30)
    job_emails = [e for e in emails if e.get("type") != "other"]

    # Apply updates
    applied = 0
    for update in updates:
        with Session(engine) as session:
            app = session.get(Application, update.get("application_id"))
            if app and update.get("new_status") != app.status:
                app.status = update["new_status"]
                app.last_update = datetime.utcnow().isoformat()
                if update["new_status"] == "interview":
                    app.confirmation_email = True
                session.commit()
                applied += 1

    return {
        "updates_applied": applied,
        "emails_found": len(job_emails),
        "emails": job_emails[:10],
    }


# ─── ROUTES: ATS ANALYZER ────────────────────────────────────────────────────

@app.post("/api/analyze")
async def analyze_resume(data: dict):
    resume_text = data.get("resume", "")
    job_description = data.get("job_description", "")
    if not resume_text or not job_description:
        raise HTTPException(400, "Resume and job_description required")
    result = score_resume(resume_text, job_description)
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
