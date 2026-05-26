"""
ATS Scoring Engine — keyword-based scoring matching real ATS systems.
No API key required. Works fully offline.
"""
import re
from typing import List, Dict, Tuple

# ─── WORD LISTS ──────────────────────────────────────────────────────────────

STOP_WORDS = set("""a an the and or but in on at to for of with by from as is are was were
be been being have has had do does did will would could should may might can this that
these those it its we our you your they their i my me us he she him her which who what
when where how all each every both few more most other some such no not only same so than
too very just about above after also before between during including into like through
under until up upon while per via etc ie eg""".split())

TECH_SKILLS = set("""python javascript typescript java c++ c# golang go rust ruby php swift
kotlin scala sql html css react angular vue svelte nodejs node express django flask fastapi
spring rails laravel nextjs next nuxt graphql rest api git docker kubernetes k8s aws azure
gcp terraform ansible jenkins ci/cd cicd github gitlab postgresql mysql mongodb redis
elasticsearch kafka spark hadoop tableau powerbi tensorflow pytorch pandas numpy scikit
machine learning deep learning nlp devops mlops microservices serverless linux bash
powershell agile scrum kanban jira confluence salesforce sap oracle excel powerpoint
word figma sketch photoshop illustrator selenium cypress jest pytest unittest
junit mocha chai webpack vite rollup prisma sequelize mongoose flask sqlalchemy
langchain openai anthropic llm generative ai data science data engineering etl
airflow dbt snowflake databricks pyspark r matlab julia hadoop hive pig hbase
cassandra dynamodb firebase supabase vercel netlify heroku digitalocean
stripe twilio sendgrid auth0 oauth jwt saml ldap active directory
microservice event driven architecture design patterns solid clean code
tdd bdd agile kanban scrum xp lean six sigma pmp pmi aws certified
azure certified gcp certified kubernetes certified cka ckad
security penetration testing soc2 gdpr hipaa iso27001 owasp""".split())

SOFT_SKILLS = set("""leadership communication collaboration teamwork analytical critical
creative innovation adaptability flexibility organization strategic mentoring coaching
presentation negotiation interpersonal cross-functional stakeholder detail-oriented
self-motivated results-driven data-driven problem-solving customer-focused empathy
decision-making conflict-resolution time-management prioritization""".split())

ACTION_VERBS = """led managed developed built designed implemented created improved increased
decreased reduced optimized delivered launched drove spearheaded collaborated coordinated
analyzed streamlined automated achieved exceeded generated established transformed
architected engineered deployed scaled mentored coached negotiated secured facilitated
evangelized championed standardized modernized consolidated orchestrated""".split()

# Weights for scoring
WEIGHTS = {
    "keyword_match": 0.35,
    "tech_skills": 0.25,
    "structure": 0.15,
    "impact": 0.15,
    "format": 0.10,
}

SECTION_MARKERS = ["experience", "education", "skills", "summary", "objective",
                   "employment", "projects", "certifications", "achievements",
                   "work history", "professional experience", "technical skills"]


# ─── TOKENIZATION ────────────────────────────────────────────────────────────

def tokenize(text: str) -> List[str]:
    tokens = re.sub(r"[^a-z0-9\s\-+#/]", " ", text.lower()).split()
    return [t for t in tokens if len(t) > 2 and t not in STOP_WORDS]


def extract_bigrams(text: str) -> List[str]:
    """Extract two-word technical phrases."""
    lower = text.lower()
    words = lower.split()
    bigrams = []
    for i in range(len(words) - 1):
        bg = words[i] + " " + words[i + 1]
        if bg in TECH_SKILLS or bg in SOFT_SKILLS:
            bigrams.append(bg)
    return bigrams


def extract_keywords(text: str) -> List[str]:
    tokens = tokenize(text)
    freq: Dict[str, int] = {}
    for t in tokens:
        freq[t] = freq.get(t, 0) + 1
    bigrams = extract_bigrams(text)
    keywords = set(bigrams)
    for t, f in freq.items():
        if f >= 2 or t in TECH_SKILLS or t in SOFT_SKILLS:
            keywords.add(t)
    return list(keywords)


# ─── SCORING ─────────────────────────────────────────────────────────────────

def score_resume(resume_text: str, job_description: str) -> Dict:
    """
    Full ATS score breakdown. Returns dict with total score and component scores.
    """
    if not resume_text or not job_description:
        return {"total": 0, "error": "Missing resume or job description"}

    rl = resume_text.lower()

    # 1. Keyword match
    jd_kw = extract_keywords(job_description)
    matched = [k for k in jd_kw if k in rl]
    missing = [k for k in jd_kw if k not in rl]
    kw_score = min(100, (len(matched) / max(len(jd_kw), 1)) * 100)

    # 2. Tech skills
    jd_tech = [s for s in TECH_SKILLS if s in job_description.lower()]
    matched_tech = [s for s in jd_tech if s in rl]
    missing_tech = [s for s in jd_tech if s not in rl]
    tech_score = (len(matched_tech) / max(len(jd_tech), 1)) * 100 if jd_tech else 75.0

    # 3. Section structure
    found_sections = [s for s in SECTION_MARKERS if s in rl]
    section_score = min(100, (len(found_sections) / 4) * 100)

    # 4. Quantified impact
    quant_matches = re.findall(r"\d+%|\$[\d,]+|\d+x|\b\d{2,}[\d,]*\b", resume_text)
    quant_score = min(100, len(quant_matches) * 10)

    # 5. Action verbs
    verb_hits = [v for v in ACTION_VERBS if v in rl]
    verb_score = min(100, len(verb_hits) * 8)

    # 6. Format
    lines = [l for l in resume_text.split("\n") if l.strip()]
    format_score = 85 if 15 <= len(lines) <= 90 else (40 if len(lines) < 8 else 65)

    impact_score = (quant_score + verb_score) / 2

    total = int(
        kw_score * WEIGHTS["keyword_match"] +
        tech_score * WEIGHTS["tech_skills"] +
        section_score * WEIGHTS["structure"] +
        impact_score * WEIGHTS["impact"] +
        format_score * WEIGHTS["format"]
    )
    total = min(97, max(18, total))

    # Prioritized suggestions
    suggestions = []
    if kw_score < 70:
        top_missing = missing[:8]
        suggestions.append({"priority": "high", "icon": "🔍",
            "text": f"Keyword match {int(kw_score)}% — add these terms: {', '.join(top_missing)}"})
    if missing_tech:
        suggestions.append({"priority": "high", "icon": "💻",
            "text": f"Missing required skills: {', '.join(missing_tech[:6])}"})
    if section_score < 80:
        missing_secs = [s for s in ["summary", "experience", "skills", "education"] if s not in rl]
        if missing_secs:
            suggestions.append({"priority": "medium", "icon": "📋",
                "text": f"Add missing resume sections: {', '.join(missing_secs)}"})
    if quant_score < 50:
        suggestions.append({"priority": "medium", "icon": "📊",
            "text": "Add quantified achievements: e.g. 'increased revenue by 35%', 'managed team of 8'"})
    if verb_score < 40:
        suggestions.append({"priority": "low", "icon": "⚡",
            "text": "Start bullet points with action verbs: led, developed, optimized, delivered"})
    if total >= 90:
        suggestions.append({"priority": "success", "icon": "🎯",
            "text": "Score 90+! You're in great shape. Consider adding 1-2 more missing keywords to the summary."})

    return {
        "total": total,
        "match_percent": int(kw_score),
        "breakdown": {
            "keyword_match": int(kw_score),
            "tech_skills": int(tech_score),
            "structure": int(section_score),
            "impact": int(impact_score),
            "format": int(format_score),
        },
        "matched_keywords": matched[:30],
        "missing_keywords": missing[:25],
        "matched_tech": matched_tech,
        "missing_tech": missing_tech[:10],
        "suggestions": suggestions,
        "quant_count": len(quant_matches),
        "verb_count": len(verb_hits),
    }


# ─── KEYWORD INJECTION (no-AI fallback) ──────────────────────────────────────

def inject_keywords(resume_text: str, missing_keywords: List[str], job_description: str) -> str:
    """
    Smart keyword injection without AI.
    Adds missing keywords to appropriate sections.
    """
    lines = resume_text.split("\n")
    result = list(lines)

    # Find skills section
    skills_idx = -1
    for i, line in enumerate(lines):
        if re.search(r"\b(skills|technologies|tools|competencies)\b", line.lower()):
            skills_idx = i
            break

    # Separate tech keywords from others
    tech_kw = [k for k in missing_keywords if k in TECH_SKILLS]
    other_kw = [k for k in missing_keywords if k not in TECH_SKILLS]

    # Add tech skills to skills section
    if skills_idx >= 0 and tech_kw:
        # Find end of skills section
        insert_at = skills_idx + 1
        while insert_at < len(result) and result[insert_at].strip():
            insert_at += 1
        skills_line = "• " + " | ".join(k.title() for k in tech_kw[:8])
        result.insert(insert_at, skills_line)

    # Update summary with top keywords
    summary_idx = -1
    for i, line in enumerate(lines):
        if re.search(r"\b(summary|objective|profile|about)\b", line.lower()):
            summary_idx = i
            break

    if summary_idx >= 0 and other_kw:
        # Find the first content line after summary header
        content_idx = summary_idx + 1
        while content_idx < len(result) and not result[content_idx].strip():
            content_idx += 1
        if content_idx < len(result):
            # Append keywords naturally
            top_kw = ", ".join(k for k in other_kw[:4])
            result[content_idx] = result[content_idx].rstrip() + f" Skilled in {top_kw}."

    return "\n".join(result)
