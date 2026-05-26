"""
Job Scraper — detects platform, extracts job description from any URL.
Uses Playwright for JS-rendered pages.
"""
import re
import asyncio
from typing import Dict, Optional
from bs4 import BeautifulSoup


# ─── PLATFORM DETECTION ──────────────────────────────────────────────────────

def detect_platform(url: str, html: str = "") -> str:
    url_l = url.lower()
    html_l = html.lower()

    if "linkedin.com/jobs" in url_l:
        return "linkedin"
    if "greenhouse.io" in url_l or "boards.greenhouse.io" in url_l:
        return "greenhouse"
    if "lever.co" in url_l or "jobs.lever.co" in url_l:
        return "lever"
    if "ashbyhq.com" in url_l or "jobs.ashbyhq.com" in url_l:
        return "ashby"
    if "indeed.com" in url_l:
        return "indeed"
    if "ziprecruiter.com" in url_l:
        return "ziprecruiter"
    if "workday.com" in url_l or "myworkdayjobs.com" in url_l:
        return "workday"
    if "icims.com" in url_l:
        return "icims"
    if "taleo.net" in url_l:
        return "taleo"
    if "bamboohr.com" in url_l:
        return "bamboohr"
    if "smartrecruiters.com" in url_l:
        return "smartrecruiters"
    if "jobvite.com" in url_l:
        return "jobvite"
    # Check HTML for embedded forms
    if "greenhouse" in html_l:
        return "greenhouse_embedded"
    if "lever" in html_l and "lever-job" in html_l:
        return "lever_embedded"
    return "generic"


# ─── JOB SCRAPER ─────────────────────────────────────────────────────────────

async def scrape_job(url: str) -> Dict:
    """
    Scrape a job listing. Returns dict with title, company, description, platform.
    """
    try:
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            page.set_default_timeout(30000)

            await page.goto(url, wait_until="networkidle")
            await asyncio.sleep(2)  # Let JS render

            html = await page.content()
            platform = detect_platform(url, html)

            result = await _extract_by_platform(page, html, url, platform)
            result["platform"] = platform
            result["url"] = url

            await browser.close()
            return result

    except Exception as e:
        return {
            "url": url,
            "platform": detect_platform(url),
            "title": "",
            "company": "",
            "location": "",
            "job_description": "",
            "error": str(e),
        }


async def _extract_by_platform(page, html: str, url: str, platform: str) -> Dict:
    """Extract job info based on detected platform."""
    if platform == "greenhouse" or platform == "greenhouse_embedded":
        return await _extract_greenhouse(page, html, url)
    if platform == "lever" or platform == "lever_embedded":
        return await _extract_lever(page, html, url)
    if platform == "ashby":
        return await _extract_ashby(page, html, url)
    if platform == "linkedin":
        return await _extract_linkedin(page, html, url)
    if platform == "indeed":
        return await _extract_indeed(page, html, url)
    return await _extract_generic(page, html, url)


async def _extract_greenhouse(page, html: str, url: str) -> Dict:
    soup = BeautifulSoup(html, "lxml")
    title = _text(soup, ["h1", ".app-title", ".job-title", "[data-ui='job-title']"])
    company = _text(soup, [".company-name", ".company", "h2"])
    location = _text(soup, [".location", ".job-location", "[data-ui='job-location']"])
    jd = _jd_text(soup, ["#content", ".job-description", "#job_description", "[data-ui='job-description']"])
    return {"title": title, "company": company, "location": location, "job_description": jd}


async def _extract_lever(page, html: str, url: str) -> Dict:
    soup = BeautifulSoup(html, "lxml")
    title = _text(soup, [".posting-headline h2", "h2", ".posting-name"])
    company = url.split("lever.co/")[1].split("/")[0].title() if "lever.co/" in url else ""
    location = _text(soup, [".location", ".posting-categories .sort-by-time"])
    jd = _jd_text(soup, [".posting-requirements", ".posting-description", ".section-wrapper"])
    return {"title": title, "company": company, "location": location, "job_description": jd}


async def _extract_ashby(page, html: str, url: str) -> Dict:
    soup = BeautifulSoup(html, "lxml")
    title = _text(soup, ["h1", ".ashby-job-posting-brief-title"])
    company = _text(soup, [".ashby-job-posting-company-name", "h2"])
    location = _text(soup, [".ashby-job-posting-brief-location"])
    jd = _jd_text(soup, [".ashby-job-posting-description", "._description_"])
    return {"title": title, "company": company, "location": location, "job_description": jd}


async def _extract_linkedin(page, html: str, url: str) -> Dict:
    soup = BeautifulSoup(html, "lxml")
    title = _text(soup, [".job-details-jobs-unified-top-card__job-title", "h1", ".topcard__title"])
    company = _text(soup, [".job-details-jobs-unified-top-card__company-name", ".topcard__org-name-link"])
    location = _text(soup, [".job-details-jobs-unified-top-card__bullet", ".topcard__flavor--bullet"])
    jd = _jd_text(soup, [".jobs-description__content", ".job-description", "#job-details"])
    return {"title": title, "company": company, "location": location, "job_description": jd}


async def _extract_indeed(page, html: str, url: str) -> Dict:
    soup = BeautifulSoup(html, "lxml")
    title = _text(soup, [".jobsearch-JobInfoHeader-title", "h1", ".job-title"])
    company = _text(soup, [".jobsearch-CompanyInfoContainer", ".companyName", "[data-company-name]"])
    location = _text(soup, [".jobsearch-JobInfoHeader-subtitle", ".companyLocation"])
    jd = _jd_text(soup, ["#jobDescriptionText", ".job-snippet", ".jobsearch-jobDescriptionText"])
    return {"title": title, "company": company, "location": location, "job_description": jd}


async def _extract_generic(page, html: str, url: str) -> Dict:
    """Generic extractor — tries common selectors + heuristics."""
    soup = BeautifulSoup(html, "lxml")

    # Try to find title
    title = _text(soup, [
        "h1", ".job-title", ".position-title", ".posting-title",
        "[class*='job-title']", "[class*='position']", "[itemprop='title']"
    ])

    # Try to find company
    company = _text(soup, [
        ".company-name", ".company", "[class*='company']",
        "[itemprop='name']", "meta[property='og:site_name']"
    ])
    if not company:
        # Extract from URL domain
        domain = re.search(r"(?:https?://)?(?:www\.)?([^/]+)", url)
        company = domain.group(1).split(".")[0].title() if domain else ""

    # Try to find location
    location = _text(soup, [
        ".location", ".job-location", "[class*='location']",
        "[itemprop='addressLocality']"
    ])

    # Find job description — usually the longest div/section
    jd = _find_largest_text_block(soup)
    if len(jd) < 200:
        jd = _jd_text(soup, [
            ".job-description", ".job-details", ".description",
            "article", "main", "[class*='description']", "[class*='detail']"
        ])

    return {"title": title, "company": company, "location": location, "job_description": jd}


# ─── SOUP HELPERS ────────────────────────────────────────────────────────────

def _text(soup: BeautifulSoup, selectors: list) -> str:
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            t = el.get_text(" ", strip=True)
            if t:
                return t[:200]
    return ""


def _jd_text(soup: BeautifulSoup, selectors: list) -> str:
    for sel in selectors:
        el = soup.select_one(sel)
        if el:
            t = el.get_text("\n", strip=True)
            if len(t) > 200:
                return t[:8000]
    return ""


def _find_largest_text_block(soup: BeautifulSoup) -> str:
    """Find the div/section with the most text — likely the JD."""
    candidates = soup.find_all(["div", "section", "article"], recursive=True)
    best = ""
    for c in candidates:
        # Skip navigation, header, footer
        classes = " ".join(c.get("class", []))
        if any(x in classes.lower() for x in ["nav", "header", "footer", "menu", "sidebar"]):
            continue
        t = c.get_text("\n", strip=True)
        if len(t) > len(best) and len(t) < 20000:
            best = t
    return best[:8000]
