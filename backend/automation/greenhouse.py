"""
Greenhouse ATS automation.
Handles both boards.greenhouse.io and embedded Greenhouse forms on company sites.
"""
import asyncio
import json
from typing import Dict, Callable, Optional
from .base import BaseAutomation
from ai_engine import answer_form_question


class GreenhouseAutomation(BaseAutomation):

    async def apply(
        self,
        url: str,
        profile: Dict,
        tailored_resume_path: str,
        cover_letter_text: str,
        job_description: str = "",
    ) -> Dict:
        """Fill out a Greenhouse application form. Returns status dict."""
        result = {"success": False, "status": "started", "error": ""}
        try:
            await self.start_browser(headless=False)
            await self.page.goto(url, wait_until="networkidle")
            self.log("Opened Greenhouse application page")

            await asyncio.sleep(2)

            # Fill basic fields
            await self._fill_greenhouse_basics(profile)
            self.log("Basic info filled")

            # Upload resume
            try:
                await self.page.wait_for_selector("input[type='file']", timeout=5000)
                await self.upload_resume(tailored_resume_path)
                self.log("Resume uploaded")
            except Exception:
                self.log("No file upload field found or upload not required")

            # Cover letter
            if cover_letter_text:
                await self._fill_cover_letter(cover_letter_text)

            # Handle custom questions
            await self._handle_custom_questions(profile, job_description)

            # Scroll to review
            await self.page.evaluate("window.scrollTo(0, 0)")
            self.log("✅ Form filled — please review and click Submit in your browser")
            result["status"] = "ready_for_review"
            result["success"] = True

        except Exception as e:
            result["error"] = str(e)
            result["status"] = "error"
            self.log(f"Error: {e}")

        return result

    async def _fill_greenhouse_basics(self, profile: Dict):
        p = profile
        name_parts = p.get("full_name", "").split()
        first = name_parts[0] if name_parts else ""
        last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

        # Greenhouse uses specific field names
        field_map = {
            "#first_name": first,
            "#last_name": last,
            "#email": p.get("email", ""),
            "#phone": p.get("phone", ""),
            "#job_application_location": p.get("location", ""),
            "[name='job_application[location]']": p.get("location", ""),
            "[name='job_application[first_name]']": first,
            "[name='job_application[last_name]']": last,
            "[name='job_application[email]']": p.get("email", ""),
            "[name='job_application[phone]']": p.get("phone", ""),
        }

        for selector, value in field_map.items():
            if value:
                await self.safe_fill(selector, value)

        # LinkedIn URL field
        if p.get("linkedin_url"):
            await self.safe_fill("[name*='linkedin']", p["linkedin_url"])
            await self.safe_fill("#job_application_linkedin_profile", p["linkedin_url"])

        # GitHub URL
        if p.get("github_url"):
            await self.safe_fill("[name*='github']", p["github_url"])

        # Website / Portfolio
        if p.get("portfolio_url"):
            await self.safe_fill("[name*='website']", p["portfolio_url"])
            await self.safe_fill("[name*='portfolio']", p["portfolio_url"])

    async def _fill_cover_letter(self, cover_letter_text: str):
        """Fill cover letter — textarea or file upload."""
        filled = False
        # Try textarea
        for sel in ["textarea[name*='cover']", "#cover_letter_text", "textarea[placeholder*='cover']"]:
            if await self.safe_fill(sel, cover_letter_text):
                self.log("Cover letter filled in textarea")
                filled = True
                break
        if not filled:
            self.log("No cover letter text field found (may be file upload only)")

    async def _handle_custom_questions(self, profile: Dict, job_description: str):
        """Find and answer custom questions in the form."""
        try:
            # Greenhouse custom questions are in .field divs
            question_divs = await self.page.query_selector_all(".field")
            for div in question_divs:
                label_el = await div.query_selector("label")
                if not label_el:
                    continue
                question_text = await label_el.inner_text()
                question_text = question_text.strip()

                # Check what type of input this question has
                input_el = await div.query_selector("input:not([type='file']), textarea, select")
                if not input_el:
                    continue

                tag = await input_el.evaluate("el => el.tagName.toLowerCase()")
                input_type = await input_el.get_attribute("type") or "text"

                if input_type in ("hidden", "file", "checkbox"):
                    continue

                answer = answer_form_question(question_text, tag, profile, job_description)
                if answer:
                    if tag == "select":
                        await self.safe_select(f"#{await input_el.get_attribute('id') or ''}", answer)
                    elif tag == "textarea":
                        await input_el.fill(answer)
                    else:
                        await input_el.fill(answer)

        except Exception as e:
            self.log(f"Custom questions handling: {e}")
