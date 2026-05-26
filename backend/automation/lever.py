"""
Lever ATS automation.
Handles jobs.lever.co applications.
"""
import asyncio
from typing import Dict, Callable, Optional
from .base import BaseAutomation
from ai_engine import answer_form_question


class LeverAutomation(BaseAutomation):

    async def apply(
        self,
        url: str,
        profile: Dict,
        tailored_resume_path: str,
        cover_letter_text: str,
        job_description: str = "",
    ) -> Dict:
        result = {"success": False, "status": "started", "error": ""}
        try:
            await self.start_browser(headless=False)
            # Lever: click Apply button first if on job listing page
            await self.page.goto(url, wait_until="networkidle")
            self.log("Opened Lever job page")
            await asyncio.sleep(2)

            # Click Apply button if present
            apply_btn = await self.page.query_selector("a.postings-btn, a[href*='apply'], .btn-apply, button:has-text('Apply')")
            if apply_btn:
                await apply_btn.click()
                await self.page.wait_for_load_state("networkidle")
                await asyncio.sleep(2)
                self.log("Clicked Apply button")

            await self._fill_lever_form(profile)
            self.log("Basic info filled")

            # Upload resume
            try:
                await self.page.wait_for_selector("input[type='file']", timeout=5000)
                await self.upload_resume(tailored_resume_path)
                self.log("Resume uploaded")
            except Exception:
                self.log("No file upload field")

            # Cover letter
            if cover_letter_text:
                await self._fill_cover_letter(cover_letter_text)

            # Custom questions
            await self._handle_custom_questions(profile, job_description)

            await self.page.evaluate("window.scrollTo(0, 0)")
            self.log("✅ Form filled — review in browser and click Submit when ready")
            result["status"] = "ready_for_review"
            result["success"] = True

        except Exception as e:
            result["error"] = str(e)
            result["status"] = "error"

        return result

    async def _fill_lever_form(self, profile: Dict):
        p = profile
        name_parts = p.get("full_name", "").split()
        first = name_parts[0] if name_parts else ""
        last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

        field_map = {
            "#name": p.get("full_name", ""),
            "input[name='name']": p.get("full_name", ""),
            "input[name='email']": p.get("email", ""),
            "#email": p.get("email", ""),
            "input[name='phone']": p.get("phone", ""),
            "#phone": p.get("phone", ""),
            "input[name='org']": p.get("location", ""),
            "input[name='location']": p.get("location", ""),
            "input[name*='linkedin']": p.get("linkedin_url", ""),
            "input[name*='github']": p.get("github_url", ""),
            "input[name*='website']": p.get("portfolio_url", ""),
            "input[name*='portfolio']": p.get("portfolio_url", ""),
        }

        for sel, val in field_map.items():
            if val:
                await self.safe_fill(sel, val)

    async def _fill_cover_letter(self, text: str):
        for sel in ["textarea[name*='cover']", "textarea[name='comments']",
                    "textarea[placeholder*='cover']", "#coverLetter", ".cover-letter textarea"]:
            if await self.safe_fill(sel, text):
                self.log("Cover letter filled")
                return

    async def _handle_custom_questions(self, profile: Dict, job_description: str):
        try:
            # Lever custom questions are in .application-question divs
            q_divs = await self.page.query_selector_all(".application-question, .custom-question, .lever-question")
            for div in q_divs:
                label = await div.query_selector("label, .question-text")
                if not label:
                    continue
                q_text = (await label.inner_text()).strip()
                input_el = await div.query_selector("input:not([type='file']):not([type='hidden']), textarea, select")
                if not input_el:
                    continue
                tag = await input_el.evaluate("el => el.tagName.toLowerCase()")
                answer = answer_form_question(q_text, tag, profile, job_description)
                if answer:
                    if tag == "select":
                        await input_el.select_option(label=answer)
                    else:
                        await input_el.fill(answer)
        except Exception as e:
            self.log(f"Custom questions: {e}")
