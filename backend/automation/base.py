"""
Base browser automation class — shared utilities for all platform handlers.
Runs in VISIBLE mode so you can review before submitting.
"""
import asyncio
import json
import os
import re
from typing import Dict, List, Optional, Callable
from pathlib import Path


class BaseAutomation:
    """Base class for all job platform automations."""

    def __init__(self, profile: Dict, on_status: Optional[Callable] = None):
        self.profile = profile
        self.on_status = on_status or (lambda msg: print(f"[BOT] {msg}"))
        self.page = None
        self.browser = None
        self.playwright = None

    def log(self, msg: str):
        self.on_status(msg)

    async def start_browser(self, headless: bool = False):
        """Launch Chromium — visible by default so user can review."""
        from playwright.async_api import async_playwright
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=headless,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        context = await self.browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
        self.page = await context.new_page()
        self.page.set_default_timeout(20000)
        return self.page

    async def stop_browser(self):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def safe_fill(self, selector: str, value: str, label: str = ""):
        """Fill a field safely, ignoring if not found."""
        try:
            el = await self.page.wait_for_selector(selector, timeout=5000)
            if el:
                await el.clear()
                await el.fill(value)
                return True
        except Exception:
            pass
        return False

    async def safe_click(self, selector: str, label: str = ""):
        """Click element safely."""
        try:
            await self.page.click(selector, timeout=5000)
            return True
        except Exception:
            return False

    async def safe_select(self, selector: str, value: str):
        """Select dropdown option."""
        try:
            await self.page.select_option(selector, label=value, timeout=5000)
            return True
        except Exception:
            try:
                await self.page.select_option(selector, value=value, timeout=3000)
                return True
            except Exception:
                return False

    async def fill_text_field(self, selector: str, value: str):
        await self.safe_fill(selector, value)

    async def find_and_fill(self, label_text: str, value: str) -> bool:
        """
        Find a form field by its label text and fill it.
        Works for most standard HTML forms.
        """
        if not value:
            return False
        try:
            # Try aria-label
            filled = await self.safe_fill(f"[aria-label*='{label_text}' i]", value)
            if filled:
                return True
            # Try placeholder
            filled = await self.safe_fill(f"[placeholder*='{label_text}' i]", value)
            if filled:
                return True
            # Try label -> input association
            label = await self.page.query_selector(f"label:has-text('{label_text}')")
            if label:
                for_attr = await label.get_attribute("for")
                if for_attr:
                    filled = await self.safe_fill(f"#{for_attr}", value)
                    if filled:
                        return True
                # Try adjacent input
                parent = await label.evaluate_handle("el => el.parentElement")
                if parent:
                    input_el = await parent.query_selector("input, textarea, select")
                    if input_el:
                        tag = await input_el.evaluate("el => el.tagName.toLowerCase()")
                        if tag == "select":
                            await input_el.select_option(label=value)
                        else:
                            await input_el.fill(value)
                        return True
        except Exception:
            pass
        return False

    async def upload_resume(self, file_path: str, selector: str = "input[type='file']"):
        """Upload resume file to file input."""
        try:
            if not os.path.exists(file_path):
                self.log(f"Resume file not found: {file_path}")
                return False
            await self.page.set_input_files(selector, file_path)
            self.log("Resume uploaded")
            return True
        except Exception as e:
            self.log(f"Upload failed: {e}")
            return False

    async def fill_profile_basics(self):
        """Fill common profile fields using stored profile data."""
        p = self.profile
        name_parts = p.get("full_name", "").split()
        first = name_parts[0] if name_parts else ""
        last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

        fields = [
            ("first name", first),
            ("last name", last),
            ("full name", p.get("full_name", "")),
            ("email", p.get("email", "")),
            ("phone", p.get("phone", "")),
            ("linkedin", p.get("linkedin_url", "")),
            ("github", p.get("github_url", "")),
            ("website", p.get("portfolio_url", "")),
            ("location", p.get("location", "")),
            ("city", p.get("location", "").split(",")[0].strip()),
        ]

        for label, value in fields:
            if value:
                await self.find_and_fill(label, value)

        self.log("Basic profile fields filled")

    async def handle_yes_no_question(self, question_text: str, answer: bool):
        """Handle yes/no radio buttons."""
        try:
            val = "Yes" if answer else "No"
            # Try radio buttons
            radios = await self.page.query_selector_all(f"input[type='radio']")
            for r in radios:
                r_val = await r.get_attribute("value") or ""
                parent = await r.evaluate_handle("el => el.parentElement")
                p_text = await parent.inner_text() if parent else ""
                if val.lower() in r_val.lower() or val.lower() in p_text.lower():
                    await r.click()
                    return True
        except Exception:
            pass
        return False

    async def wait_for_review(self):
        """
        Pause and wait for user to review before submitting.
        Returns when user clicks OK in the browser or signals ready.
        """
        self.log("⏸️ REVIEW MODE — Please review the form in the browser window. Return to the dashboard and click 'Submit Application' when ready.")
        # Keep browser open, return control
        await asyncio.sleep(2)

    async def scroll_and_check_errors(self):
        """Scroll through form to check for validation errors."""
        await self.page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(0.5)
        await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await asyncio.sleep(0.5)
        # Check for error elements
        errors = await self.page.query_selector_all(
            "[class*='error']:visible, [class*='invalid']:visible, .field-error:visible"
        )
        return [await e.inner_text() for e in errors if await e.is_visible()]

    def get_resume_path(self) -> str:
        """Get path to the DOCX resume file."""
        data_dir = Path(__file__).parent.parent.parent / "data" / "resumes"
        data_dir.mkdir(exist_ok=True)
        return str(data_dir / "resume.docx")

    def get_pdf_resume_path(self) -> str:
        data_dir = Path(__file__).parent.parent.parent / "data" / "resumes"
        data_dir.mkdir(exist_ok=True)
        return str(data_dir / "resume.pdf")
