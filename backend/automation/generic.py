"""
Generic form automation + Ashby/BambooHR/SmartRecruiters handlers.
Falls back to AI-guided form filling for any company career page.
"""
import asyncio
import re
from typing import Dict
from .base import BaseAutomation
from ai_engine import answer_form_question


class GenericAutomation(BaseAutomation):
    """
    Handles any job application form using heuristic field detection.
    Works on most company career pages, Ashby, BambooHR, SmartRecruiters, etc.
    """

    async def apply(
        self,
        url: str,
        profile: Dict,
        tailored_resume_path: str,
        cover_letter_text: str,
        job_description: str = "",
        platform: str = "generic",
    ) -> Dict:
        result = {"success": False, "status": "started", "error": ""}
        try:
            await self.start_browser(headless=False)
            await self.page.goto(url, wait_until="networkidle")
            self.log(f"Opened application page ({platform})")
            await asyncio.sleep(2)

            # Try to click Apply button
            await self._click_apply_button()

            # Fill all detectable fields
            filled = await self._smart_fill_form(profile, job_description)
            self.log(f"Filled {filled} form fields")

            # Upload resume
            await self._upload_resume_smart(tailored_resume_path)

            # Cover letter
            if cover_letter_text:
                await self._fill_cover_letter(cover_letter_text)

            # Scroll to top for review
            await self.page.evaluate("window.scrollTo(0, 0)")
            self.log("✅ Form filled — please review everything in the browser, then click Submit")
            result["status"] = "ready_for_review"
            result["success"] = True

        except Exception as e:
            result["error"] = str(e)
            result["status"] = "error"
            self.log(f"Error during application: {e}")

        return result

    async def _click_apply_button(self):
        """Try to click an Apply button if on a listing page."""
        apply_selectors = [
            "a:has-text('Apply Now')", "a:has-text('Apply')",
            "button:has-text('Apply Now')", "button:has-text('Apply')",
            ".apply-btn", ".btn-apply", "#apply-button", "[data-apply]",
            "a[href*='apply']", "a[class*='apply']",
        ]
        for sel in apply_selectors:
            try:
                el = await self.page.query_selector(sel)
                if el and await el.is_visible():
                    await el.click()
                    await self.page.wait_for_load_state("networkidle")
                    await asyncio.sleep(2)
                    self.log("Clicked Apply button")
                    return True
            except Exception:
                continue
        return False

    async def _smart_fill_form(self, profile: Dict, jd: str) -> int:
        """
        Find all form fields and fill them intelligently.
        Returns count of fields filled.
        """
        p = profile
        name_parts = p.get("full_name", "").split()
        first = name_parts[0] if name_parts else ""
        last = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

        filled = 0

        # --- DIRECT SELECTOR FILLS ---
        direct_fills = {
            # Name variations
            "[name*='first_name' i], [name*='firstName' i], [id*='first_name' i], [id*='firstName' i], [placeholder*='first name' i], [aria-label*='first name' i]": first,
            "[name*='last_name' i], [name*='lastName' i], [id*='last_name' i], [id*='lastName' i], [placeholder*='last name' i], [aria-label*='last name' i]": last,
            "[name='name' i], [id='name' i], [placeholder='Full Name' i], [aria-label='Full Name' i], [placeholder*='your name' i]": p.get("full_name", ""),
            # Contact
            "[name*='email' i], [id*='email' i], [type='email'], [placeholder*='email' i]": p.get("email", ""),
            "[name*='phone' i], [id*='phone' i], [type='tel'], [placeholder*='phone' i]": p.get("phone", ""),
            # Location
            "[name*='location' i], [id*='location' i], [placeholder*='location' i], [placeholder*='city' i], [name*='city' i]": p.get("location", ""),
            # Professional links
            "[name*='linkedin' i], [id*='linkedin' i], [placeholder*='linkedin' i], [aria-label*='linkedin' i]": p.get("linkedin_url", ""),
            "[name*='github' i], [id*='github' i], [placeholder*='github' i]": p.get("github_url", ""),
            "[name*='website' i], [name*='portfolio' i], [id*='website' i], [placeholder*='website' i], [placeholder*='portfolio' i]": p.get("portfolio_url", ""),
        }

        for compound_sel, value in direct_fills.items():
            if not value:
                continue
            for sel in compound_sel.split(","):
                sel = sel.strip()
                try:
                    els = await self.page.query_selector_all(sel)
                    for el in els:
                        if not await el.is_visible():
                            continue
                        input_type = await el.get_attribute("type") or "text"
                        if input_type in ("hidden", "file", "submit", "button", "checkbox", "radio"):
                            continue
                        current_val = await el.get_attribute("value") or ""
                        if current_val:  # Already filled
                            continue
                        await el.clear()
                        await el.fill(value)
                        filled += 1
                        break
                except Exception:
                    continue

        # --- LABEL-BASED FILLS (AI answers for custom questions) ---
        try:
            labels = await self.page.query_selector_all("label")
            for label in labels:
                q_text = (await label.inner_text()).strip()
                if not q_text or len(q_text) > 500:
                    continue

                # Find associated input
                for_attr = await label.get_attribute("for")
                input_el = None
                if for_attr:
                    input_el = await self.page.query_selector(f"#{for_attr}")
                if not input_el:
                    parent = await label.evaluate_handle("el => el.parentElement")
                    if parent:
                        input_el = await parent.query_selector("input:not([type='hidden']):not([type='file']):not([type='submit']), textarea, select")

                if not input_el:
                    continue
                if not await input_el.is_visible():
                    continue

                tag = await input_el.evaluate("el => el.tagName.toLowerCase()")
                input_type = await input_el.get_attribute("type") or "text"
                if input_type in ("hidden", "file", "submit", "button"):
                    continue

                # Check if already filled
                current = await input_el.input_value() if tag != "select" else ""
                if current:
                    continue

                answer = answer_form_question(q_text, tag, p, jd)
                if not answer:
                    continue

                if tag == "select":
                    try:
                        await input_el.select_option(label=answer)
                        filled += 1
                    except Exception:
                        pass
                elif tag == "textarea":
                    await input_el.fill(answer)
                    filled += 1
                else:
                    await input_el.fill(answer)
                    filled += 1
        except Exception as e:
            self.log(f"Label-based fill: {e}")

        return filled

    async def _upload_resume_smart(self, resume_path: str):
        """Find file upload input and upload resume."""
        try:
            # Try DOCX first, then PDF
            import os
            from pathlib import Path
            pdf_path = str(Path(resume_path).with_suffix(".pdf"))
            upload_path = resume_path if os.path.exists(resume_path) else None
            if not upload_path and os.path.exists(pdf_path):
                upload_path = pdf_path
            if not upload_path:
                self.log("No resume file found to upload")
                return False

            file_inputs = await self.page.query_selector_all("input[type='file']")
            for fi in file_inputs:
                accept = await fi.get_attribute("accept") or ""
                # Skip non-resume file inputs
                if "image" in accept and "pdf" not in accept and "doc" not in accept:
                    continue
                await fi.set_input_files(upload_path)
                self.log("Resume file uploaded")
                await asyncio.sleep(1)
                return True
        except Exception as e:
            self.log(f"Resume upload: {e}")
        return False

    async def _fill_cover_letter(self, text: str):
        selectors = [
            "textarea[name*='cover' i]", "textarea[id*='cover' i]",
            "textarea[placeholder*='cover' i]", "textarea[aria-label*='cover' i]",
            "#coverLetter", ".cover-letter textarea",
            "textarea[name='message']", "textarea[name='comments']",
        ]
        for sel in selectors:
            if await self.safe_fill(sel, text):
                self.log("Cover letter filled")
                return
        # Try any large textarea that's empty
        try:
            textareas = await self.page.query_selector_all("textarea")
            for ta in textareas:
                val = await ta.input_value()
                if not val and await ta.is_visible():
                    rows = int(await ta.get_attribute("rows") or 0)
                    if rows >= 4:
                        await ta.fill(text)
                        self.log("Cover letter filled in textarea")
                        return
        except Exception:
            pass


class AshbyAutomation(GenericAutomation):
    """Ashby-specific overrides."""

    async def apply(self, url, profile, tailored_resume_path, cover_letter_text, job_description=""):
        # Ashby has a standard form, generic works well
        result = await super().apply(url, profile, tailored_resume_path, cover_letter_text, job_description, "ashby")
        return result
