"""
Indeed / ZipRecruiter automation.
Handles Indeed Easy Apply and ZipRecruiter one-click apply flows.
"""
import asyncio
from typing import Dict
from .base import BaseAutomation
from ai_engine import answer_form_question


class IndeedAutomation(BaseAutomation):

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
            await self.page.goto(url, wait_until="networkidle")
            self.log("Opened Indeed job page")
            await asyncio.sleep(2)

            # Click "Apply now" / "Easy Apply"
            apply_clicked = False
            for sel in [
                "button[id*='apply']", ".jobsearch-IndeedApplyButton-newDesign",
                "button:has-text('Apply now')", "button:has-text('Easy Apply')",
                ".indeed-apply-button", "a:has-text('Apply on company site')"
            ]:
                if await self.safe_click(sel, "Apply button"):
                    apply_clicked = True
                    self.log("Clicked Apply button")
                    await asyncio.sleep(3)
                    break

            if not apply_clicked:
                self.log("Navigating to application directly")

            # Indeed multi-step form
            await self._handle_indeed_steps(profile, job_description, cover_letter_text)

            self.log("✅ Form filled — please review in browser and click Submit when ready")
            result["status"] = "ready_for_review"
            result["success"] = True

        except Exception as e:
            result["error"] = str(e)
            result["status"] = "error"

        return result

    async def _handle_indeed_steps(self, profile: Dict, jd: str, cover_letter: str):
        """Indeed has a multi-step wizard. Handle each step."""
        max_steps = 10
        for step in range(max_steps):
            await asyncio.sleep(1)
            page_content = await self.page.content()

            # Fill contact info
            await self._fill_contact(profile)

            # Fill work experience questions
            await self._fill_work_auth(profile)

            # Answer screening questions
            await self._answer_screening(profile, jd)

            # Cover letter
            if cover_letter:
                await self.safe_fill("textarea[name*='cover']", cover_letter)
                await self.safe_fill("#coverLetterTextArea", cover_letter)

            # Check if there's a "Continue" button
            continue_btn = await self.page.query_selector(
                "button:has-text('Continue'), button[type='submit']:has-text('Continue')"
            )
            if continue_btn:
                # Don't click final submit — let user review
                btn_text = await continue_btn.inner_text()
                if any(x in btn_text.lower() for x in ["submit", "apply", "send application"]):
                    self.log("⏸️ STOPPED before final Submit — ready for your review")
                    break
                self.log(f"Step {step+1}: clicking Continue...")
                await continue_btn.click()
                await asyncio.sleep(2)
            else:
                break

    async def _fill_contact(self, profile: Dict):
        p = profile
        name_parts = p.get("full_name", "").split()
        first = name_parts[0] if name_parts else ""
        last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

        for sel, val in [
            ("#input-firstName", first),
            ("#input-lastName", last),
            ("#input-phoneNumber", p.get("phone", "")),
            ("#input-city", p.get("location", "").split(",")[0]),
            ("[name*='first']", first),
            ("[name*='last']", last),
            ("[name*='phone']", p.get("phone", "")),
        ]:
            if val:
                await self.safe_fill(sel, val)

    async def _fill_work_auth(self, profile: Dict):
        work_auth = not profile.get("requires_sponsorship", False)
        if work_auth:
            # Click "Yes" on authorization question
            await self.handle_yes_no_question("authorized", True)
            await self.handle_yes_no_question("sponsorship", False)

    async def _answer_screening(self, profile: Dict, jd: str):
        """Answer screening questions on Indeed."""
        try:
            q_fields = await self.page.query_selector_all(".ia-Questions-item, .screening-question, [data-testid*='question']")
            for field in q_fields:
                label = await field.query_selector("label, .ia-Questions-item-label")
                if not label:
                    continue
                q_text = (await label.inner_text()).strip()
                input_el = await field.query_selector("input:not([type='hidden']), textarea, select")
                if not input_el:
                    continue
                tag = await input_el.evaluate("el => el.tagName.toLowerCase()")
                answer = answer_form_question(q_text, tag, profile, jd)
                if answer:
                    if tag == "select":
                        await input_el.select_option(label=answer)
                    else:
                        await input_el.fill(answer)
        except Exception as e:
            self.log(f"Screening questions: {e}")


class ZipRecruiterAutomation(BaseAutomation):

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
            await self.page.goto(url, wait_until="networkidle")
            self.log("Opened ZipRecruiter page")
            await asyncio.sleep(2)

            # Click apply
            for sel in ["button:has-text('Apply')", ".apply-button", "#applyButton"]:
                if await self.safe_click(sel, "Apply"):
                    await asyncio.sleep(2)
                    break

            # Fill basic form
            p = profile
            name_parts = p.get("full_name", "").split()
            first = name_parts[0] if name_parts else ""
            last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

            for sel, val in [
                ("[name='first_name']", first),
                ("[name='last_name']", last),
                ("[name='email']", p.get("email", "")),
                ("[name='phone']", p.get("phone", "")),
            ]:
                if val:
                    await self.safe_fill(sel, val)

            # Upload resume
            try:
                await self.page.wait_for_selector("input[type='file']", timeout=5000)
                await self.upload_resume(tailored_resume_path)
            except Exception:
                pass

            self.log("✅ Form filled — review and click Submit in browser")
            result["status"] = "ready_for_review"
            result["success"] = True

        except Exception as e:
            result["error"] = str(e)
            result["status"] = "error"

        return result
