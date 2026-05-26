"""
Gmail integration — reads inbox for application confirmations and interview invites.
Uses OAuth 2.0 (no password storage, fully secure).

SETUP:
1. Go to https://console.cloud.google.com
2. Create project → Enable Gmail API → Create OAuth 2.0 Desktop credentials
3. Download credentials.json → place in project root
4. First run will open browser to authorize
"""
import os
import json
import re
import base64
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime, timedelta

CREDENTIALS_FILE = Path(__file__).parent.parent / "credentials.json"
TOKEN_FILE = Path(__file__).parent.parent / "data" / "gmail_token.json"

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]

# Keywords that indicate application status changes
CONFIRMATION_KEYWORDS = [
    "application received", "we received your application", "thank you for applying",
    "successfully applied", "application submitted", "application confirmation",
    "your application has been received", "application for", "we've received your application"
]

INTERVIEW_KEYWORDS = [
    "interview", "phone screen", "video call", "zoom call", "schedule",
    "availability", "recruiter call", "hiring manager", "next steps",
    "move forward", "advance your application"
]

REJECTION_KEYWORDS = [
    "unfortunately", "not moving forward", "not a match", "other candidates",
    "decided to pursue", "won't be moving", "not selected", "regret to inform",
    "position has been filled", "thank you for your interest"
]


def _get_service():
    """Initialize Gmail API service with OAuth."""
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build

        creds = None
        if TOKEN_FILE.exists():
            creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not CREDENTIALS_FILE.exists():
                    return None  # credentials.json not set up yet
                flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
                creds = flow.run_local_server(port=0)

            TOKEN_FILE.parent.mkdir(exist_ok=True)
            TOKEN_FILE.write_text(creds.to_json())

        return build("gmail", "v1", credentials=creds)
    except Exception as e:
        print(f"[Gmail] Service error: {e}")
        return None


def is_connected() -> bool:
    """Check if Gmail is properly connected."""
    return TOKEN_FILE.exists() or CREDENTIALS_FILE.exists()


def authorize():
    """Run OAuth flow to authorize Gmail access. Opens browser."""
    service = _get_service()
    return service is not None


def get_recent_emails(days: int = 7, max_results: int = 50) -> List[Dict]:
    """Fetch recent emails and classify them."""
    service = _get_service()
    if not service:
        return []

    try:
        after = int((datetime.utcnow() - timedelta(days=days)).timestamp())
        results = service.users().messages().list(
            userId="me",
            q=f"after:{after}",
            maxResults=max_results
        ).execute()

        messages = results.get("messages", [])
        emails = []

        for msg in messages:
            detail = service.users().messages().get(userId="me", id=msg["id"]).execute()
            email_data = _parse_email(detail)
            if email_data:
                emails.append(email_data)

        return emails
    except Exception as e:
        print(f"[Gmail] Fetch error: {e}")
        return []


def _parse_email(msg_detail: Dict) -> Optional[Dict]:
    """Parse Gmail message into structured dict."""
    try:
        headers = {h["name"]: h["value"] for h in msg_detail["payload"]["headers"]}
        subject = headers.get("Subject", "")
        sender = headers.get("From", "")
        date = headers.get("Date", "")

        # Get body
        body = _get_body(msg_detail["payload"])
        combined = (subject + " " + body).lower()

        # Classify
        email_type = "other"
        if any(k in combined for k in CONFIRMATION_KEYWORDS):
            email_type = "confirmation"
        elif any(k in combined for k in INTERVIEW_KEYWORDS):
            email_type = "interview"
        elif any(k in combined for k in REJECTION_KEYWORDS):
            email_type = "rejection"

        # Extract company name from sender
        company = _extract_company(sender, subject)

        return {
            "id": msg_detail["id"],
            "subject": subject,
            "from": sender,
            "date": date,
            "company": company,
            "type": email_type,
            "snippet": msg_detail.get("snippet", ""),
        }
    except Exception:
        return None


def _get_body(payload: Dict) -> str:
    """Extract email body text."""
    body = ""
    if payload.get("body", {}).get("data"):
        body = base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="ignore")
    elif payload.get("parts"):
        for part in payload["parts"]:
            if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
                body += base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="ignore")
    return body[:2000]


def _extract_company(sender: str, subject: str) -> str:
    """Try to extract company name from email sender."""
    # From: "Careers at Google <careers@google.com>" -> Google
    match = re.search(r'"?([^"<]+)"?\s*<', sender)
    if match:
        name = match.group(1).strip()
        for prefix in ["Careers at ", "Jobs at ", "Recruiting at ", "Team at ", "Talent at "]:
            if name.startswith(prefix):
                return name.replace(prefix, "")
        return name

    # Extract domain
    domain_match = re.search(r"@([^.>]+)", sender)
    if domain_match:
        domain = domain_match.group(1)
        if domain not in ("gmail", "yahoo", "outlook", "hotmail", "workday", "greenhouse", "lever"):
            return domain.title()

    return ""


def scan_for_updates(applications: List[Dict]) -> List[Dict]:
    """
    Scan inbox for updates related to submitted applications.
    Returns list of applications with updated status.
    """
    emails = get_recent_emails(days=30)
    updates = []

    for app in applications:
        company = app.get("company", "").lower()
        for email in emails:
            email_company = email.get("company", "").lower()
            if not company or not email_company:
                continue
            # Check if email is from this company
            if company in email_company or email_company in company:
                updates.append({
                    "application_id": app.get("id"),
                    "company": app.get("company"),
                    "email_type": email.get("type"),
                    "subject": email.get("subject"),
                    "date": email.get("date"),
                    "new_status": _email_type_to_status(email.get("type")),
                })

    return updates


def _email_type_to_status(email_type: str) -> str:
    mapping = {
        "confirmation": "applied",
        "interview": "interview",
        "rejection": "rejected",
    }
    return mapping.get(email_type, "reviewing")
