"""
Resume Engine — stores, generates, and exports resumes.
Supports plain text (for ATS analysis) and DOCX (for upload).
"""
import os
import re
import json
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).parent.parent / "data" / "resumes"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def save_resume_docx(resume_text: str, filename: str = "resume.docx") -> str:
    """
    Generate a clean ATS-friendly DOCX from resume text.
    Returns path to generated file.
    """
    try:
        from docx import Document
        from docx.shared import Pt, Inches, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        doc = Document()

        # Set margins
        for section in doc.sections:
            section.top_margin = Inches(0.75)
            section.bottom_margin = Inches(0.75)
            section.left_margin = Inches(0.75)
            section.right_margin = Inches(0.75)

        # Default style
        style = doc.styles["Normal"]
        style.font.name = "Calibri"
        style.font.size = Pt(10.5)

        lines = resume_text.split("\n")
        i = 0
        first_section = True

        while i < len(lines):
            line = lines[i].rstrip()

            if not line.strip():
                i += 1
                continue

            # Detect section headers (ALL CAPS or common headers)
            stripped = line.strip()
            is_header = (
                stripped.isupper() and len(stripped) > 3 or
                re.match(r"^(SUMMARY|EXPERIENCE|EDUCATION|SKILLS|PROJECTS|CERTIFICATIONS|OBJECTIVE|PROFILE|ACHIEVEMENTS|WORK HISTORY|PROFESSIONAL EXPERIENCE|TECHNICAL SKILLS|CONTACT)", stripped, re.IGNORECASE)
            )

            # First line is usually the name
            if first_section and i == 0:
                p = doc.add_paragraph()
                run = p.add_run(stripped)
                run.bold = True
                run.font.size = Pt(18)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                first_section = False
                i += 1
                continue

            # Contact info block (2nd-4th lines usually)
            if i < 4 and "|" in line or ("@" in line and i < 5):
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.add_run(stripped).font.size = Pt(10)
                i += 1
                continue

            if is_header:
                # Add horizontal rule via border
                p = doc.add_paragraph()
                run = p.add_run(stripped.upper())
                run.bold = True
                run.font.size = Pt(11)
                run.font.color.rgb = RGBColor(0x1a, 0x1a, 0x5e)
                # Add bottom border
                from docx.oxml.ns import qn
                from docx.oxml import OxmlElement
                pPr = p._p.get_or_add_pPr()
                pBdr = OxmlElement("w:pBdr")
                bottom = OxmlElement("w:bottom")
                bottom.set(qn("w:val"), "single")
                bottom.set(qn("w:sz"), "6")
                bottom.set(qn("w:color"), "1a1a5e")
                pBdr.append(bottom)
                pPr.append(pBdr)
                i += 1
                continue

            # Bullet points
            if stripped.startswith(("•", "-", "*", "·", "◦", "–")):
                p = doc.add_paragraph(style="List Bullet")
                bullet_text = re.sub(r"^[•\-\*·◦–]\s*", "", stripped)
                p.add_run(bullet_text)
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(1)
                i += 1
                continue

            # Regular line
            p = doc.add_paragraph()
            # Bold if it looks like a job title/company line
            if re.search(r"\b(20\d\d|present|current)\b", stripped, re.IGNORECASE) or "|" in stripped:
                run = p.add_run(stripped)
                run.bold = True
            else:
                p.add_run(stripped)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(1)
            i += 1

        out_path = DATA_DIR / filename
        doc.save(str(out_path))
        return str(out_path)

    except Exception as e:
        # Fallback: save as plain text with .docx extension isn't ideal
        # Save as txt instead
        txt_path = DATA_DIR / filename.replace(".docx", ".txt")
        txt_path.write_text(resume_text, encoding="utf-8")
        return str(txt_path)


def save_resume_text(resume_text: str, filename: str = "resume.txt") -> str:
    """Save resume as plain text."""
    path = DATA_DIR / filename
    path.write_text(resume_text, encoding="utf-8")
    return str(path)


def load_resume_text(filename: str = "resume.txt") -> str:
    """Load resume text from file."""
    path = DATA_DIR / filename
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def parse_pdf_resume(pdf_path: str) -> str:
    """Extract text from a PDF resume."""
    try:
        from pdfminer.high_level import extract_text
        return extract_text(pdf_path)
    except Exception as e:
        return f"Error parsing PDF: {e}"


def parse_docx_resume(docx_path: str) -> str:
    """Extract text from a DOCX resume."""
    try:
        from docx import Document
        doc = Document(docx_path)
        lines = []
        for para in doc.paragraphs:
            lines.append(para.text)
        return "\n".join(lines)
    except Exception as e:
        return f"Error parsing DOCX: {e}"


def save_tailored_resume(resume_text: str, job_id: int) -> str:
    """Save a tailored resume version for a specific job."""
    filename = f"resume_job_{job_id}.docx"
    return save_resume_docx(resume_text, filename)
