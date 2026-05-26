"""
AI Engine — Groq API (free tier) with smart keyword-injection fallback.
Get your FREE Groq key at: https://console.groq.com
No credit card required. 14,400 requests/day free.
"""
import os
import json
import re
from typing import Optional, Dict, List
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = "llama-3.3-70b-versatile"  # Fast, free, high quality


def _groq_client():
    if not GROQ_API_KEY:
        return None
    try:
        from groq import Groq
        return Groq(api_key=GROQ_API_KEY)
    except Exception:
        return None


def _call_groq(system: str, user: str, max_tokens: int = 2000) -> Optional[str]:
    client = _groq_client()
    if not client:
        return None
    try:
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            temperature=0.3,
        )
        return resp.choices[0].message.content
    except Exception as e:
        print(f"[AI] Groq error: {e}")
        return None


# ─── RESUME CUSTOMIZATION ────────────────────────────────────────────────────

def customize_resume(
    base_resume: str,
    job_description: str,
    missing_keywords: List[str],
    company: str = "",
    role: str = "",
) -> str:
    """
    Customize resume for a specific job.
    Uses Groq if available, falls back to keyword injection.
    """
    if not base_resume:
        return base_resume

    # If Groq available, use AI
    system = """You are an expert ATS resume optimizer and professional resume writer.
Your job is to tailor a resume for a specific job while:
1. Naturally incorporating missing keywords from the job description
2. Rewriting the summary to align with the role
3. Reordering bullet points to lead with most relevant experience
4. Ensuring ATS score will be 90+ by covering all key terms
5. NEVER adding false information — only reframe and reorder existing content
6. Keeping the same general structure and format
7. Making achievements more quantified where possible
Return ONLY the improved resume text, no commentary."""

    user = f"""Job: {role} at {company}

MISSING KEYWORDS TO INCORPORATE NATURALLY:
{', '.join(missing_keywords[:20])}

JOB DESCRIPTION (key requirements):
{job_description[:3000]}

CURRENT RESUME:
{base_resume}

Return the optimized resume text only."""

    ai_result = _call_groq(system, user, max_tokens=3000)
    if ai_result and len(ai_result) > 200:
        return ai_result.strip()

    # Fallback: smart keyword injection (no AI needed)
    from ats_engine import inject_keywords
    return inject_keywords(base_resume, missing_keywords, job_description)


# ─── COVER LETTER ────────────────────────────────────────────────────────────

def generate_cover_letter(
    resume_text: str,
    job_description: str,
    company: str,
    role: str,
    profile: Dict,
) -> str:
    """Generate a targeted cover letter. Uses AI if available."""
    name = profile.get("full_name", "")
    email = profile.get("email", "tirthshah422@gmail.com")

    if GROQ_API_KEY:
        system = """You are an expert cover letter writer. Write compelling, personalized cover letters that:
- Open with a strong hook specific to the company/role
- Highlight 2-3 most relevant achievements from the resume
- Show genuine enthusiasm for the company's mission
- End with a confident call-to-action
- Are concise (250-350 words), professional, and ATS-friendly
- Sound like a real person, not a template
Format: Just the letter body (no "Dear Hiring Manager" line, no date, just the body paragraphs)."""

        user = f"""Write a cover letter for:
Role: {role}
Company: {company}
Applicant: {name}

JOB DESCRIPTION:
{job_description[:2500]}

RESUME HIGHLIGHTS:
{resume_text[:2000]}"""

        result = _call_groq(system, user, max_tokens=600)
        if result:
            cover = f"Dear Hiring Manager,\n\n{result.strip()}\n\nSincerely,\n{name}\n{email}"
            return cover

    # Fallback template
    return _cover_letter_template(name, email, company, role, resume_text, job_description)


def _cover_letter_template(name, email, company, role, resume, jd) -> str:
    # Extract a few highlights from resume
    lines = [l.strip() for l in resume.split("\n") if l.strip() and l.strip().startswith("•")]
    highlight = lines[0] if lines else "delivering impactful results in my previous roles"
    return f"""Dear Hiring Manager,

I am excited to apply for the {role} position at {company}. With my background in {_extract_field(jd)}, I am confident I can make an immediate and meaningful contribution to your team.

In my previous experience, I have {highlight.lstrip('• ')}. I am particularly drawn to {company} because of its reputation for innovation and excellence, and I am eager to bring my skills in problem-solving and collaboration to support your goals.

I thrive in fast-paced environments and have consistently delivered results by combining technical expertise with strong communication and teamwork. I would welcome the opportunity to discuss how my experience aligns with your needs.

Thank you for considering my application. I look forward to speaking with you.

Sincerely,
{name}
{email}"""


def _extract_field(jd: str) -> str:
    jd_l = jd.lower()
    if "data" in jd_l and "engineer" in jd_l:
        return "data engineering and analytics"
    if "software" in jd_l or "developer" in jd_l:
        return "software development"
    if "product" in jd_l and "manager" in jd_l:
        return "product management"
    if "marketing" in jd_l:
        return "marketing and growth"
    if "data science" in jd_l or "machine learning" in jd_l:
        return "data science and machine learning"
    return "my field"


# ─── FORM QUESTION ANSWERING ─────────────────────────────────────────────────

def answer_form_question(
    question: str,
    field_type: str,
    profile: Dict,
    job_description: str = "",
) -> str:
    """
    Answer a custom form question using profile data + AI.
    """
    q_lower = question.lower()

    # Handle common questions with profile data directly (no AI needed)
    DIRECT_ANSWERS = {
        ("authorized", "work"): profile.get("work_authorization", "Yes"),
        ("sponsorship", "visa"): "No" if not profile.get("requires_sponsorship") else "Yes",
        ("salary", "compensation", "expected"): profile.get("desired_salary", "Negotiable based on full package"),
        ("start", "available", "when"): profile.get("notice_period", "2 weeks"),
        ("linkedin",): profile.get("linkedin_url", ""),
        ("github",): profile.get("github_url", "https://github.com/tirthshah1-DA"),
        ("website", "portfolio"): profile.get("portfolio_url", ""),
        ("phone", "number"): profile.get("phone", ""),
        ("first name",): profile.get("full_name", "").split()[0] if profile.get("full_name") else "",
        ("last name",): profile.get("full_name", "").split()[-1] if profile.get("full_name") else "",
        ("full name", "your name"): profile.get("full_name", ""),
        ("email",): profile.get("email", "tirthshah422@gmail.com"),
        ("location", "city", "address"): profile.get("location", ""),
        ("years of experience",): _years_exp(profile),
        ("remote", "hybrid", "onsite"): "Yes, I am open to this work arrangement.",
        ("referred", "referral"): "No",
        ("veteran",): "No",
        ("disability",): "I prefer not to disclose",
        ("gender", "pronoun"): "I prefer not to disclose",
        ("race", "ethnicity"): "I prefer not to disclose",
    }

    for keywords, answer in DIRECT_ANSWERS.items():
        if any(kw in q_lower for kw in keywords):
            return str(answer)

    # For custom questions, use AI
    if GROQ_API_KEY and len(question) > 20:
        system = """You are answering job application form questions on behalf of a candidate.
Give concise, professional answers (1-3 sentences max).
Be honest, positive, and confident. Match the tone to the field type (short for dropdowns, fuller for text areas).
Return ONLY the answer text, nothing else."""

        qa_data = json.loads(profile.get("qa_json", "[]"))
        qa_context = "\n".join([f"Q: {qa['q']}\nA: {qa['a']}" for qa in qa_data])
        exp_data = json.loads(profile.get("experience_json", "[]"))
        exp_summary = "; ".join([f"{e.get('title','?')} at {e.get('company','?')} ({e.get('years','?')} yrs)" for e in exp_data[:3]])

        user = f"""Candidate Profile:
Name: {profile.get('full_name', '')}
Experience: {exp_summary}
Skills: {profile.get('skills', '')[:300]}

Known Q&A:
{qa_context}

Job Description (for context):
{job_description[:800]}

Question to answer: {question}
Field type: {field_type}"""

        result = _call_groq(system, user, max_tokens=200)
        if result:
            return result.strip()

    # Final fallback
    return ""


def _years_exp(profile: Dict) -> str:
    try:
        exp = json.loads(profile.get("experience_json", "[]"))
        total = sum(float(e.get("years", 0)) for e in exp)
        return str(int(total)) if total else "3+"
    except Exception:
        return "3+"
