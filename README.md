# 🚀 JobAutopilot

**AI-Powered Job Application Bot** — Paste a job URL and let the bot apply for you.

Built by [Tirth Shah](https://github.com/tirthshah1-DA)

---

## What It Does

1. **Paste any job URL** (Greenhouse, Lever, Ashby, Indeed, ZipRecruiter, or any company career page)
2. **Bot scrapes the job description** and detects the platform
3. **AI customizes your resume** to hit 90+ ATS score (adds missing keywords, tailors summary)
4. **AI generates a cover letter** specific to the role and company
5. **Browser bot fills the application form** automatically (profile data + AI answers custom questions)
6. **You review** the filled form in the browser, then click Submit
7. **Gmail integration** auto-detects confirmation emails and interview invites → updates application status

---

## Supported Platforms

| Platform | Form Filling | Notes |
|----------|-------------|-------|
| Greenhouse | ✅ Full | Most common ATS — works great |
| Lever | ✅ Full | Common ATS — works great |
| Ashby | ✅ Full | Growing platform |
| Indeed Easy Apply | ✅ Full | Multi-step form handled |
| ZipRecruiter | ✅ Full | One-click apply |
| Workday / iCIMS / Taleo | ⚠️ Partial | Complex forms — fills what it can |
| Any company career page | ✅ Smart | Generic heuristic form detection |

---

## Setup (Windows)

### Step 1: Prerequisites

- Python 3.11+ ([python.org](https://python.org))
- Git ([git-scm.com](https://git-scm.com))

### Step 2: Clone & Install

```batch
cd C:\Users\MOTI\Desktop\Project\JobAutopilot
setup.bat
```

### Step 3: Get Free Groq API Key (Required for AI features)

1. Go to **https://console.groq.com**
2. Sign up — no credit card required
3. Create API key → copy it
4. Edit `.env`:
   ```
   GROQ_API_KEY=gsk_your_key_here
   ```

> **Free tier:** 14,400 requests/day, 30 req/min — more than enough for daily job applications.
> Uses **Llama 3.3 70B** — high quality resume customization and cover letters.

### Step 4: Run

```batch
start.bat
```

Opens browser at **http://localhost:8000**

---

## Gmail Setup (Optional but Recommended)

Gmail integration auto-reads your inbox to detect:
- Application confirmation emails → marks as "Applied"
- Interview requests → marks as "Interview"  
- Rejection emails → marks as "Rejected"

### Setup Steps:

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a new project (name it "JobAutopilot")
3. Enable the **Gmail API**:
   - APIs & Services → Enable APIs → search "Gmail API" → Enable
4. Create OAuth 2.0 credentials:
   - APIs & Services → Credentials → Create Credentials → OAuth 2.0 Client ID
   - Application type: **Desktop app**
   - Name: JobAutopilot
5. Download the credentials JSON file
6. Rename it to `credentials.json` and place it in the project root folder
7. In the app, click **"Connect Gmail"** in the sidebar
8. Sign in with `tirthshah422@gmail.com` and grant access

> Your Gmail password is never stored. Uses Google OAuth 2.0 (same as "Sign in with Google").

---

## Usage Guide

### First Time Setup:

1. **My Profile tab** → Fill in your name, email, phone, LinkedIn, education, experience, skills
2. **My Resume tab** → Paste your resume text (or upload PDF/DOCX)
3. **Connect Gmail** (sidebar) → Optional, for auto status updates

### Daily Use:

1. Find a job opening
2. Copy the job URL
3. Click **+ Add Job URL** → paste URL → click Add
4. Wait ~30 seconds for the bot to scrape and customize (watch the queue)
5. Click **Apply Now** → a browser window opens and fills the form
6. Review the filled form → click Submit in the browser
7. Click **Mark Submitted** in the app → application is tracked

### ATS Score Target: 90+

The bot automatically:
- Analyzes your resume vs the job description
- Injects missing keywords naturally
- Rewrites the summary to match the role
- Re-scores until target is met (or as close as possible)

---

## Project Structure

```
JobAutopilot/
├── backend/
│   ├── main.py              # FastAPI API server
│   ├── database.py          # SQLite models
│   ├── ats_engine.py        # ATS scoring algorithm
│   ├── ai_engine.py         # Groq AI integration
│   ├── job_scraper.py       # Playwright job scraper
│   ├── resume_engine.py     # Resume generation
│   ├── gmail_client.py      # Gmail API
│   └── automation/
│       ├── base.py          # Base browser bot
│       ├── greenhouse.py    # Greenhouse handler
│       ├── lever.py         # Lever handler
│       ├── indeed.py        # Indeed/ZipRecruiter
│       └── generic.py       # Generic + Ashby
├── frontend/
│   └── index.html           # Dashboard UI
├── data/                    # SQLite DB + resume files (gitignored)
├── .env                     # API keys (gitignored)
├── credentials.json         # Gmail OAuth (gitignored)
├── setup.bat                # One-time setup
├── start.bat                # Launch the app
└── requirements.txt
```

---

## Tech Stack

- **Backend:** Python 3.11, FastAPI, SQLite
- **Browser Bot:** Playwright (Chromium, visible mode)
- **AI:** Groq API — Llama 3.3 70B (free tier)
- **Email:** Gmail API (OAuth 2.0)
- **Frontend:** Vanilla HTML/CSS/JS (no build step)

---

## Privacy & Safety

- **Your data stays local** — SQLite database on your PC, never uploaded
- **No password storage** — Gmail uses OAuth 2.0 tokens
- **Review before submit** — Bot stops before final submit, you approve
- **Browser runs visibly** — You can see exactly what the bot is doing
- **Credentials are gitignored** — `.env` and `credentials.json` never commit

---

## License

MIT — free to use, modify, and distribute.
