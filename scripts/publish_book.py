# -*- coding: utf-8 -*-
"""
Publishing pipeline for 'The Weight of Nodding' by Anam Sajjad.

Generates from canonical manuscript/*.md files:
  1. cover.jpg (1600x2400 print/ebook cover) and og-cover.jpg (1200x630 social preview)
  2. manuscript/FULL_MANUSCRIPT.md
  3. The_Weight_of_Nodding_Expanded_Edition.docx (6x9 trade paperback, two-pass TOC)
  4. The_Weight_of_Nodding_Expanded_Edition.pdf (Word COM export + PDF metadata)
  5. The_Weight_of_Nodding_Expanded_Edition.epub (EPUB 3.0 + NCX, XML-validated)
  6. chapters_data.js (Web Reader dataset)
"""
from __future__ import annotations

import datetime
import glob
import html
import json
import os
import re
import uuid
import zipfile
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import docx
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from lxml import etree
from PIL import Image, ImageDraw, ImageFont
import pypdf
import pythoncom
import win32com.client


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MANUSCRIPT_DIR = os.path.join(REPO_ROOT, "manuscript")
DOCX_PATH = os.path.join(REPO_ROOT, "The_Weight_of_Nodding_Expanded_Edition.docx")
PDF_PATH = os.path.join(REPO_ROOT, "The_Weight_of_Nodding_Expanded_Edition.pdf")
EPUB_PATH = os.path.join(REPO_ROOT, "The_Weight_of_Nodding_Expanded_Edition.epub")
COVER_PATH = os.path.join(REPO_ROOT, "cover.jpg")
OG_COVER_PATH = os.path.join(REPO_ROOT, "og-cover.jpg")
CHAPTERS_JS_PATH = os.path.join(REPO_ROOT, "chapters_data.js")
FULL_MS_PATH = os.path.join(MANUSCRIPT_DIR, "FULL_MANUSCRIPT.md")

BOOK_TITLE = "The Weight of Nodding"
BOOK_SUBTITLE = (
    "A Political Scientist's Two-Year Chronicle of Hostel Life, "
    "Institutional Silence, and the Cost of Agreement"
)
AUTHOR_NAME = "Anam Sajjad"
AUTHOR_EMAIL = "anoom994@gmail.com"
AUTHOR_ORCID = "0009-0004-6169-1703"
PAPER_TITLE = (
    "Pakistan Is Not Poor, It Is Poorly Managed: "
    "An Empirical Investigation of Energy, Water, and Demographics in Pakistan"
)
PAPER_DOI = "10.5281/zenodo.24054373"
WEB_URL = "https://yousafjaan.github.io/the-weight-of-nodding/"
PORTFOLIO_URL = "https://yousafjaan.github.io/anam-sajjad-research/"

NAVY = RGBColor(0x1B, 0x36, 0x5D)
TEXT_DARK = RGBColor(0x1F, 0x24, 0x2B)
TEXT_MUTED = RGBColor(0x5A, 0x62, 0x6E)
GOLD_ACCENT = RGBColor(0x9A, 0x76, 0x28)


@dataclass
class Chapter:
    """Represents a parsed chapter markdown file."""

    id: str
    filename: str
    part: str
    title: str
    full_heading: str
    raw_md: str
    words: int
    read_time: str


def clean_plain_writing(text: str) -> str:
    """Enforce zero em/en dashes while keeping markdown horizontal rules."""
    text = text.replace("\u2014", ", ").replace("\u2013", ", ")
    text = re.sub(r" +", " ", text)
    return text


def load_chapters() -> List[Chapter]:
    """Load and parse all 18 chapter markdown files in order."""
    paths = sorted(
        p
        for p in glob.glob(os.path.join(MANUSCRIPT_DIR, "*.md"))
        if os.path.basename(p) != "FULL_MANUSCRIPT.md"
    )
    chapters: List[Chapter] = []
    for path in paths:
        filename = os.path.basename(path)
        with open(path, "r", encoding="utf-8") as fh:
            raw = fh.read().strip()
        lines = raw.splitlines()
        heading_line = next((ln.strip() for ln in lines if ln.strip().startswith("# ")), "")
        full_heading = heading_line[2:].strip()
        if ":" in full_heading:
            part, title = [x.strip() for x in full_heading.split(":", 1)]
        else:
            part, title = filename.replace(".md", ""), full_heading
        words = len(raw.split())
        read_mins = max(1, round(words / 230))
        chapters.append(
            Chapter(
                id=filename.replace(".md", ""),
                filename=filename,
                part=part,
                title=title,
                full_heading=full_heading,
                raw_md=raw,
                words=words,
                read_time=f"{read_mins} min read",
            )
        )
    return chapters


def get_front_and_back_text(chapters: List[Chapter]) -> Dict[str, object]:
    """Return canonical structured front matter and back matter content."""
    toc_lines = [
        f"- **{ch.part}: {ch.title}**" for ch in chapters
    ]
    also_by = [
        ("Empirical Monograph", PAPER_TITLE, f"Co-authored with M. Yousaf (2026) | CERN Zenodo DOI: {PAPER_DOI}"),
        ("Narrative Memoir", "Rija: Ek Beti Ki Sachi Aap Beeti", "Chronicle of female educational aspiration in Southern Punjab (Urdu & English editions)"),
        ("Urdu Literary Novel", "Maawara", "A philosophical Urdu novel on alienation and self-determination"),
    ]
    dedication_stanzas = [
        "To the young women of Southern Punjab,\nwho drag heavy green tin trunks across the burning gravel of Bosan Road;",
        "To my seven sisters of Room 42:\nAqsa, Anza, Saba, Momina, Sidra, Iqra, and Palwasha,\nwho proved that when women stand together in the dark, no iron gate can hold them;",
        "To Yousaf and the team at Quick Services and Workx,\nwho taught me that verified arithmetic is the ultimate weapon against institutional decay;",
        "And to my father,\nwho worked thirty-four years with ink-stained hands in government offices so his daughter could enter the doors of higher education:",
        "This book is your mirror.\nKeep your head high. We will never nod again.",
    ]
    preface_paras = [
        "I began writing this book on a freezing night in February 2024, sitting on an iron cot in Room 42 of Amna Hall at Bahauddin Zakariya University in Multan.",
        "My hands were shaking from the lingering effects of an undiagnosed neurological breakdown: a physical collapse that forced me to take a one-year academic drop and spend months lying on rusted iron beds in Nishtar Hospital, listening to patriarchal doctors dismiss two years of systemic institutional exhaustion as female hysteria.",
        "For two years, like thousands of young women across Pakistan, I had practiced the exhausting, soul-crushing art of reflexive agreement. I had nodded to corrupt hostel wardens who stole our food and maintenance budgets. I had nodded to arrogant professors who threatened our degrees if we questioned outdated dogmas. I had nodded to family elders who believed that a girl's only virtue is her silence.",
        "I nodded until my body revolted.",
        "The human body is not built to carry the burden of continuous lying. When your mouth is forbidden to speak the truth, your nervous system mounts a violent biological strike.",
        "This book is the record of what happened when the nodding stopped.",
        "It chronicles two years inside Amna Hall, our battles over sulfur bore water, food cartels, curfew registers, and campus tear gas. It documents how seven girls in a twelve-by-fourteen room formed an unbreakable garrison of mutual defense, how we rescued our sister Sidra from a forced marriage using an artist case and a Metro bus ticket, and how we rejected the commercial 5,000-rupee plagiarized thesis mills to produce an internationally indexed empirical study on sovereign debt and governance.",
        "As of 2026, I walk Bosan Road as a scholar who no longer lowers her eyes.",
        "Every chapter of this volume concludes with **The Strategist's Margin: Tactical Protocols for Daring Women**: the operational rules of power, institutional game theory, legal self-defense, and psychological boundary enforcement that every young woman needs to survive and prevail behind institutional enemy lines.",
        "Do not let them buy your peace with your own silence.",
    ]
    ack_items = [
        "**The Sisters of Room 42:** Aqsa, Anza, Saba, Momina, Sidra, Iqra, and Palwasha. You gave me safety when the world was dark. You held my hand when my fingers trembled. You proved that sisterhood in Pakistan is not a sentimental slogan; it is an impenetrable fortress.",
        "**Yousaf & Quick Services / Workx:** To Yousaf, co-researcher, operational architect, and founder of Workx and Quick Services. Thank you for holding my work to the highest standards of data engineering, for opening your enterprise databases, for auditing every regression model, and for being the first peer who refused to let me nod. Quick Services stands as an example of what ethical, high-integrity enterprise problem-solving can accomplish in a broken economy.",
        "**Dr. Nabila (Department of Chemistry, BZU):** For providing the objective spectrophotometric analysis of Multan's groundwater that gave us the empirical proof of environmental contamination.",
        "**Miss Rubina Malik, Advocate High Court:** For deploying the power of constitutional law to protect our sister Sidra from patriarchal abduction.",
        "**My Father, Sajjad Sahib:** For thirty-four years of quiet, honest labor, and for having the courage to stand beside his daughter when she refused to bow.",
    ]
    about_paras = [
        "**Anam Sajjad** is a Pakistani writer, political scientist, and political economy researcher originally from Mailsi, District Vehari, Punjab, Pakistan. She holds a Bachelor of Science (BS) in Political Science from the Department of Political Science at Bahauddin Zakariya University (BZU), Multan, and is an ACCA candidate integrating public financial auditing with institutional analysis.",
        f"She is the lead author and principal investigator of the empirical governance monograph *{PAPER_TITLE}* (co-authored with M. Yousaf, 2026), permanently archived on the CERN Zenodo open-science repository under DOI: {PAPER_DOI}.",
        "Alongside *The Weight of Nodding*, she is the author of the biographical memoir *Rija: Ek Beti Ki Sachi Aap Beeti* and the Urdu literary novel *Maawara*.",
        f"Official Author Portfolio: {PORTFOLIO_URL} | ORCID: {AUTHOR_ORCID} | Correspondence: {AUTHOR_EMAIL}",
    ]
    return {
        "toc_lines": toc_lines,
        "also_by": also_by,
        "dedication_stanzas": dedication_stanzas,
        "preface_paras": preface_paras,
        "ack_items": ack_items,
        "about_paras": about_paras,
    }


def compile_full_manuscript(chapters: List[Chapter]) -> int:
    """Compile manuscript/FULL_MANUSCRIPT.md with synced front and back matter."""
    fb = get_front_and_back_text(chapters)
    front = "\n".join(
        [
            f"# {BOOK_TITLE.upper()}",
            f"### {BOOK_SUBTITLE}",
            "",
            f"**By {AUTHOR_NAME}**  ",
            "*Department of Political Science, Bahauddin Zakariya University (BZU), Multan, Pakistan*  ",
            f"*Lead Author & Empirical Researcher: {PAPER_TITLE} (CERN Zenodo DOI: {PAPER_DOI})*  ",
            f"*ORCID: {AUTHOR_ORCID} | Email: {AUTHOR_EMAIL}*",
            "",
            "---",
            "",
            "### Copyright & Publication Notice",
            f"**{BOOK_TITLE}: {BOOK_SUBTITLE}**  ",
            "Copyright © 2024–2026 by Anam Sajjad. All rights reserved.  ",
            "Definitive Expanded Edition: November 2026. Published in Multan and Islamabad, Pakistan.  ",
            "Academic Affiliation: Department of Political Science, Bahauddin Zakariya University, Bosan Road, Multan 60800, Punjab, Pakistan.  ",
            f"Author Correspondence: {AUTHOR_EMAIL} | ORCID: {AUTHOR_ORCID} | Official Portfolio: {PORTFOLIO_URL}  ",
            "Co-Authored Empirical Research:  ",
            f"Sajjad, A., & Yousaf, M. (2026). *{PAPER_TITLE}*. CERN Zenodo. DOI: {PAPER_DOI}.",
            "",
            "All rights reserved. No part of this publication may be reproduced, distributed, or transmitted in any form or by any means, including photocopying, recording, or other electronic or mechanical methods, without the prior written permission of the author, except in the case of brief quotations embodied in critical reviews, scholarly dissertations, and certain other noncommercial uses permitted by copyright law.",
            "",
            "---",
            "",
            "### Dedication",
            *[f"*{stanza.replace(chr(10), '*  ' + chr(10) + '*')}*\n" for stanza in fb["dedication_stanzas"]],
            "---",
            "",
            "### Author's Note & Preface: Why This Book Exists",
            *[f"{p}\n" for p in fb["preface_paras"]],
            f"*{AUTHOR_NAME}*  ",
            "*Multan, February 2026*",
            "",
            "---",
            "",
            "### Table of Contents",
            *fb["toc_lines"],
            "",
            "---",
        ]
    )
    # Use clean hyphen in Copyright range only? Keep strict zero em/en dashes!
    front = front.replace("2024–2026", "2024-2026")

    back = "\n".join(
        [
            "---",
            "",
            "### Acknowledgments & Research Attribution",
            "This book and the empirical research underpinning it would not have been possible without the courage, brilliance, and solidarity of the following individuals and organizations:",
            "",
            *[f"{idx}. {item}" for idx, item in enumerate(fb["ack_items"], 1)],
            "",
            "---",
            "",
            "### About the Author",
            *[f"{p}\n" for p in fb["about_paras"]],
        ]
    )

    parts = [front.strip()]
    for ch in chapters:
        parts.append("\n---\n\n" + ch.raw_md.strip())
    parts.append(back.strip())
    full_text = clean_plain_writing("\n\n".join(parts)) + "\n"
    with open(FULL_MS_PATH, "w", encoding="utf-8") as fh:
        fh.write(full_text)
    return len(full_text.split())


def _load_font(filename: str, size: int) -> ImageFont.FreeTypeFont:
    path = os.path.join(r"C:\Windows\Fonts", filename)
    return ImageFont.truetype(path, size=size)


def _draw_wrapped_centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    center_x: int,
    start_y: int,
    max_width: int,
    fill: Tuple[int, int, int],
    line_gap: int = 12,
) -> int:
    words = text.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), cand, font=font)
        if bbox[2] - bbox[0] <= max_width:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    y = start_y
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        w_px = bbox[2] - bbox[0]
        h_px = bbox[3] - bbox[1]
        draw.text((center_x - w_px / 2, y), line, font=font, fill=fill)
        y += h_px + line_gap
    return y


def generate_cover_images() -> None:
    """Create 1600x2400 print/eBook cover and 1200x630 Open Graph preview image."""
    # 1. Portrait 1600x2400 eBook / Display Cover
    w, h = 1600, 2400
    img = Image.new("RGB", (w, h), (16, 33, 60))
    draw = ImageDraw.Draw(img)

    # Subtle vertical tone gradient
    for y in range(h):
        t = y / (h - 1)
        r = int(14 + 12 * (1 - abs(2 * t - 1)))
        g = int(28 + 18 * (1 - abs(2 * t - 1)))
        b = int(52 + 28 * (1 - abs(2 * t - 1)))
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    gold = (204, 166, 84)
    cream = (247, 242, 230)
    slate = (196, 206, 222)

    # Architectural double frame
    draw.rectangle([72, 72, w - 72, h - 72], outline=gold, width=3)
    draw.rectangle([94, 94, w - 94, h - 94], outline=(110, 128, 156), width=1)

    f_eyebrow = _load_font("georgia.ttf", 34)
    f_title = _load_font("georgiab.ttf", 136)
    f_sub = _load_font("georgiai.ttf", 44)
    f_author = _load_font("georgiab.ttf", 64)
    f_meta = _load_font("georgia.ttf", 30)

    cx = w // 2
    _draw_wrapped_centered(draw, "DEFINITIVE EXPANDED EDITION", f_eyebrow, cx, 230, 1200, gold)
    draw.line([(cx - 180, 305), (cx + 180, 305)], fill=gold, width=2)

    y = _draw_wrapped_centered(draw, "THE WEIGHT", f_title, cx, 500, 1300, cream, 18)
    y = _draw_wrapped_centered(draw, "OF NODDING", f_title, cx, y + 10, 1300, cream, 18)

    # Geometric motif: broken horizontal line / sovereign pillar
    draw.line([(cx - 280, y + 75), (cx - 45, y + 75)], fill=gold, width=3)
    draw.ellipse([cx - 10, y + 65, cx + 10, y + 85], fill=gold)
    draw.line([(cx + 45, y + 75), (cx + 280, y + 75)], fill=gold, width=3)

    y = _draw_wrapped_centered(
        draw,
        BOOK_SUBTITLE,
        f_sub,
        cx,
        y + 150,
        1180,
        slate,
        18,
    )

    # Author & institutional footer block
    draw.line([(cx - 120, 1860), (cx + 120, 1860)], fill=gold, width=2)
    _draw_wrapped_centered(draw, "ANAM SAJJAD", f_author, cx, 1910, 1200, cream)
    _draw_wrapped_centered(
        draw,
        "Department of Political Science, BZU Multan",
        f_meta,
        cx,
        2015,
        1200,
        slate,
    )
    _draw_wrapped_centered(
        draw,
        f"Companion Research DOI: {PAPER_DOI}",
        f_meta,
        cx,
        2075,
        1200,
        gold,
    )

    img.save(COVER_PATH, "JPEG", quality=94)

    # 2. Landscape 1200x630 Open Graph Social Image
    ow, oh = 1200, 630
    og = Image.new("RGB", (ow, oh), (16, 33, 60))
    od = ImageDraw.Draw(og)
    for y in range(oh):
        t = y / (oh - 1)
        r = int(14 + 10 * (1 - abs(2 * t - 1)))
        g = int(28 + 16 * (1 - abs(2 * t - 1)))
        b = int(52 + 24 * (1 - abs(2 * t - 1)))
        od.line([(0, y), (ow, y)], fill=(r, g, b))
    od.rectangle([32, 32, ow - 32, oh - 32], outline=gold, width=2)
    od.rectangle([44, 44, ow - 44, oh - 44], outline=(110, 128, 156), width=1)

    fo_eye = _load_font("georgia.ttf", 22)
    fo_title = _load_font("georgiab.ttf", 66)
    fo_sub = _load_font("georgiai.ttf", 26)
    fo_auth = _load_font("georgiab.ttf", 34)

    ocx = ow // 2
    _draw_wrapped_centered(od, "DEFINITIVE EXPANDED EDITION  |  18 CHAPTERS", fo_eye, ocx, 90, 1000, gold)
    oy = _draw_wrapped_centered(od, "THE WEIGHT OF NODDING", fo_title, ocx, 160, 1060, cream, 12)
    od.line([(ocx - 160, oy + 24), (ocx + 160, oy + 24)], fill=gold, width=2)
    oy = _draw_wrapped_centered(od, BOOK_SUBTITLE, fo_sub, ocx, oy + 52, 980, slate, 10)
    _draw_wrapped_centered(od, "ANAM SAJJAD  |  BZU MULTAN", fo_auth, ocx, 490, 1000, cream)
    og.save(OG_COVER_PATH, "JPEG", quality=92)


# ---------------------------------------------------------------------------
# DOCX Building Helpers
# ---------------------------------------------------------------------------

def _set_cell_background(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def _set_cell_margins(cell, top=140, bottom=140, left=190, right=170) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        "</w:tcMar>"
    )
    tc_pr.append(tc_mar)


def _set_callout_borders(cell, left_color="1B365D", rule_color="D5DCE6") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{rule_color}"/>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{left_color}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{rule_color}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{rule_color}"/>'
        "</w:tcBorders>"
    )
    tc_pr.append(borders)


def _set_table_no_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideH w:val="single" w:sz="2" w:space="0" w:color="ECEEF2"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        "</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _enable_mirror_margins(doc: Document) -> None:
    settings = doc.settings.element
    if settings.find(qn("w:mirrorMargins")) is None:
        mirror = OxmlElement("w:mirrorMargins")
        zoom = settings.find(qn("w:zoom"))
        if zoom is not None:
            zoom.addnext(mirror)
        else:
            settings.insert(0, mirror)


def _set_pg_num_type(section, fmt: str = "decimal", start: Optional[int] = None) -> None:
    sect_pr = section._sectPr
    existing = sect_pr.find(qn("w:pgNumType"))
    if existing is not None:
        sect_pr.remove(existing)
    pg_num = OxmlElement("w:pgNumType")
    pg_num.set(qn("w:fmt"), fmt)
    if start is not None:
        pg_num.set(qn("w:start"), str(start))
    sect_pr.append(pg_num)


def _add_page_number_run(paragraph, font_size: Pt = Pt(9), color: RGBColor = TEXT_MUTED) -> None:
    run = paragraph.add_run()
    run.font.name = "Georgia"
    run.font.size = font_size
    run.font.color.rgb = color
    fld_char_begin = OxmlElement("w:fldChar")
    fld_char_begin.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = " PAGE "
    fld_char_sep = OxmlElement("w:fldChar")
    fld_char_sep.set(qn("w:fldCharType"), "separate")
    fld_char_end = OxmlElement("w:fldChar")
    fld_char_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char_begin)
    run._r.append(instr_text)
    run._r.append(fld_char_sep)
    run._r.append(fld_char_end)


def _configure_section_geometry(section) -> None:
    section.page_width = Inches(6.0)
    section.page_height = Inches(9.0)
    section.top_margin = Inches(0.78)
    section.bottom_margin = Inches(0.78)
    section.left_margin = Inches(0.85)   # inside gutter when mirrorMargins is enabled
    section.right_margin = Inches(0.65)  # outside margin
    section.header_distance = Inches(0.42)
    section.footer_distance = Inches(0.42)


def _configure_empty_headers_footers(section) -> None:
    section.different_first_page_header_footer = True
    for hf in (
        section.header,
        section.even_page_header,
        section.first_page_header,
        section.footer,
        section.even_page_footer,
        section.first_page_footer,
    ):
        hf.is_linked_to_previous = False
        for p in hf.paragraphs:
            p.text = ""


def _configure_running_headers_footers(
    section,
    odd_header_text: str,
    even_header_text: str,
    suppress_first_header: bool = True,
    show_footer_num: bool = True,
) -> None:
    _configure_empty_headers_footers(section)
    section.different_first_page_header_footer = suppress_first_header

    if odd_header_text:
        hp = section.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = hp.add_run(odd_header_text.upper())
        r.font.name = "Georgia"
        r.font.size = Pt(7.8)
        r.font.color.rgb = TEXT_MUTED

    if even_header_text:
        ehp = section.even_page_header.paragraphs[0]
        ehp.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = ehp.add_run(even_header_text.upper())
        r.font.name = "Georgia"
        r.font.size = Pt(7.8)
        r.font.color.rgb = TEXT_MUTED

    if show_footer_num:
        for ftr in (section.footer, section.even_page_footer, section.first_page_footer):
            fp = ftr.paragraphs[0]
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _add_page_number_run(fp)


INLINE_TOKEN_RE = re.compile(r"(\*\*\*.*?\*\*\*|\*\*.*?\*\*|\*[^*\n]+?\*|`[^`\n]+?`)")


def _add_formatted_runs(
    paragraph,
    text: str,
    base_font: str = "Georgia",
    base_size: Pt = Pt(10.5),
    base_color: RGBColor = TEXT_DARK,
) -> None:
    """Parse inline bold-italic, bold, italic, and backtick spans without leaking raw markdown."""
    for token in INLINE_TOKEN_RE.split(text):
        if not token:
            continue
        bold = False
        italic = False
        content = token
        if token.startswith("***") and token.endswith("***") and len(token) > 6:
            bold = True
            italic = True
            content = token[3:-3]
        elif token.startswith("**") and token.endswith("**") and len(token) > 4:
            bold = True
            content = token[2:-2]
        elif token.startswith("*") and token.endswith("*") and len(token) > 2:
            italic = True
            content = token[1:-1]
        elif token.startswith("`") and token.endswith("`") and len(token) > 2:
            content = token[1:-1]
        r = paragraph.add_run(content)
        r.font.name = base_font
        r.font.size = base_size
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = base_color


def _add_section_subheading(container, text: str, space_before: Pt = Pt(13)) -> None:
    p = container.add_paragraph()
    p.paragraph_format.space_before = space_before
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.2
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = "Georgia"
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = NAVY


def _add_body_paragraph(
    container,
    text: str,
    indent: bool = True,
    base_size: Pt = Pt(10.3),
    line_spacing: float = 1.32,
    space_after: Pt = Pt(4),
    base_color: RGBColor = TEXT_DARK,
) -> None:
    p = container.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = line_spacing
    p.paragraph_format.space_after = space_after
    p.paragraph_format.widow_control = True
    if indent:
        p.paragraph_format.first_line_indent = Inches(0.20)
    _add_formatted_runs(p, text, base_size=base_size, base_color=base_color)


def _add_list_paragraph(
    container,
    prefix: str,
    text: str,
    base_size: Pt = Pt(10.0),
    space_after: Pt = Pt(3),
    base_color: RGBColor = TEXT_DARK,
) -> None:
    p = container.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.28
    p.paragraph_format.space_after = space_after
    p.paragraph_format.left_indent = Inches(0.32)
    p.paragraph_format.first_line_indent = Inches(-0.16)
    p.paragraph_format.widow_control = True
    r_pre = p.add_run(prefix)
    r_pre.font.name = "Georgia"
    r_pre.font.size = base_size
    r_pre.font.bold = True
    r_pre.font.color.rgb = NAVY
    _add_formatted_runs(p, text, base_size=base_size, base_color=base_color)


def _add_chapter_opener(doc: Document, part_label: str, title_text: str) -> None:
    p_part = doc.add_paragraph()
    p_part.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_part.paragraph_format.space_before = Pt(32)
    p_part.paragraph_format.space_after = Pt(4)
    p_part.paragraph_format.keep_with_next = True
    r_part = p_part.add_run(part_label.upper())
    r_part.font.name = "Georgia"
    r_part.font.size = Pt(9.5)
    r_part.font.bold = True
    r_part.font.color.rgb = GOLD_ACCENT

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(8)
    p_title.paragraph_format.line_spacing = 1.2
    p_title.paragraph_format.keep_with_next = True
    r_title = p_title.add_run(title_text)
    r_title.font.name = "Georgia"
    r_title.font.size = Pt(15)
    r_title.font.bold = True
    r_title.font.color.rgb = NAVY

    p_orn = doc.add_paragraph()
    p_orn.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_orn.paragraph_format.space_after = Pt(18)
    p_orn.paragraph_format.keep_with_next = True
    r_orn = p_orn.add_run("* * *")
    r_orn.font.name = "Georgia"
    r_orn.font.size = Pt(9)
    r_orn.font.color.rgb = GOLD_ACCENT


def _render_markdown_body(doc: Document, md_text: str) -> None:
    """Render chapter markdown cleanly into Word paragraphs, subheadings, lists, and callout boxes."""
    lines = md_text.splitlines()
    i = 0
    is_first_para_after_heading = True

    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        if line.startswith("# "):
            i += 1
            continue

        if line.startswith("### ") and "Strategist's Margin" in line:
            p_div = doc.add_paragraph()
            p_div.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_div.paragraph_format.space_before = Pt(14)
            p_div.paragraph_format.space_after = Pt(8)
            p_div.paragraph_format.keep_with_next = True
            r_div = p_div.add_run("* * *")
            r_div.font.name = "Georgia"
            r_div.font.size = Pt(10)
            r_div.font.color.rgb = GOLD_ACCENT

            callout = doc.add_table(rows=1, cols=1)
            callout.alignment = WD_TABLE_ALIGNMENT.CENTER
            callout.autofit = False
            cell = callout.cell(0, 0)
            cell.width = Inches(4.5)
            _set_cell_background(cell, "F4F6FA")
            _set_cell_margins(cell, top=115, bottom=115, left=180, right=160)
            _set_callout_borders(cell)

            cp0 = cell.paragraphs[0]
            cp0.paragraph_format.space_after = Pt(1.5)
            cp0.paragraph_format.keep_with_next = True
            r_badge = cp0.add_run("THE STRATEGIST'S MARGIN")
            r_badge.font.name = "Georgia"
            r_badge.font.size = Pt(8.5)
            r_badge.font.bold = True
            r_badge.font.color.rgb = GOLD_ACCENT

            cp1 = cell.add_paragraph()
            cp1.paragraph_format.space_after = Pt(4.5)
            cp1.paragraph_format.keep_with_next = True
            r_sub = cp1.add_run("Tactical Protocols for Daring Women")
            r_sub.font.name = "Georgia"
            r_sub.font.size = Pt(10.8)
            r_sub.font.bold = True
            r_sub.font.color.rgb = NAVY

            i += 1
            while i < len(lines):
                subline = lines[i].strip()
                if not subline:
                    i += 1
                    continue
                if subline.startswith("# ") or subline.startswith("## ") or subline.startswith("### "):
                    break
                if subline == "---":
                    i += 1
                    continue
                if subline.startswith("#### "):
                    cp = cell.add_paragraph()
                    cp.paragraph_format.space_before = Pt(4.5)
                    cp.paragraph_format.space_after = Pt(1.5)
                    cp.paragraph_format.keep_with_next = True
                    r_p = cp.add_run(subline[5:].strip())
                    r_p.font.name = "Georgia"
                    r_p.font.size = Pt(9.6)
                    r_p.font.bold = True
                    r_p.font.color.rgb = NAVY
                elif subline.startswith("- ") or subline.startswith("* "):
                    _add_list_paragraph(cell, "• ", subline[2:].strip(), base_size=Pt(9.1), space_after=Pt(2.0), base_color=TEXT_DARK)
                elif re.match(r"^\d+\.\s+", subline):
                    m = re.match(r"^(\d+\.)\s+(.*)$", subline)
                    _add_list_paragraph(cell, f"{m.group(1)} ", m.group(2).strip(), base_size=Pt(9.1), space_after=Pt(2.0), base_color=TEXT_DARK)
                else:
                    _add_body_paragraph(cell, subline, indent=False, base_size=Pt(9.1), line_spacing=1.22, space_after=Pt(2.5))
                i += 1

            # Only add spacer paragraph if more narrative blocks follow in this chapter
            if any(ln.strip() for ln in lines[i:]):
                p_after = doc.add_paragraph()
                p_after.paragraph_format.space_after = Pt(4)
            is_first_para_after_heading = True
            continue

        if line.startswith("### "):
            _add_section_subheading(doc, line[4:].strip())
            is_first_para_after_heading = True
        elif line.startswith("## "):
            _add_section_subheading(doc, line[3:].strip(), space_before=Pt(14))
            is_first_para_after_heading = True
        elif line.startswith("#### "):
            _add_section_subheading(doc, line[5:].strip(), space_before=Pt(10))
            is_first_para_after_heading = True
        elif line == "---":
            p_sep = doc.add_paragraph()
            p_sep.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_sep.paragraph_format.space_before = Pt(10)
            p_sep.paragraph_format.space_after = Pt(10)
            r_sep = p_sep.add_run("* * *")
            r_sep.font.name = "Georgia"
            r_sep.font.size = Pt(10)
            r_sep.font.color.rgb = GOLD_ACCENT
            is_first_para_after_heading = True
        elif line.startswith("- ") or line.startswith("* "):
            _add_list_paragraph(doc, "• ", line[2:].strip())
            is_first_para_after_heading = False
        elif re.match(r"^\d+\.\s+", line):
            m = re.match(r"^(\d+\.)\s+(.*)$", line)
            _add_list_paragraph(doc, f"{m.group(1)} ", m.group(2).strip())
            is_first_para_after_heading = False
        elif line.startswith("> "):
            p_q = doc.add_paragraph()
            p_q.paragraph_format.left_indent = Inches(0.28)
            p_q.paragraph_format.right_indent = Inches(0.20)
            p_q.paragraph_format.space_before = Pt(6)
            p_q.paragraph_format.space_after = Pt(6)
            p_q.paragraph_format.line_spacing = 1.28
            _add_formatted_runs(p_q, line[2:].strip(), base_size=Pt(10.0), base_color=TEXT_MUTED)
            is_first_para_after_heading = True
        else:
            _add_body_paragraph(doc, line, indent=not is_first_para_after_heading)
            is_first_para_after_heading = False

        i += 1


def build_docx(chapters: List[Chapter], toc_pages: Optional[Dict[str, str]] = None) -> None:
    """Build publishing-grade 6x9 trade paperback DOCX."""
    doc = Document()
    doc.settings.odd_and_even_pages_header_footer = True
    _enable_mirror_margins(doc)

    cp = doc.core_properties
    cp.title = BOOK_TITLE
    cp.subject = BOOK_SUBTITLE
    cp.author = AUTHOR_NAME
    cp.keywords = "Anam Sajjad, The Weight of Nodding, BZU Multan, Political Science, Pakistan"
    cp.comments = "Definitive Expanded Edition (November 2026)"
    now = datetime.datetime(2026, 11, 28, 16, 0, 0)
    cp.created = now
    cp.modified = now

    normal = doc.styles["Normal"]
    normal.font.name = "Georgia"
    normal.font.size = Pt(10.3)
    normal.font.color.rgb = TEXT_DARK
    normal.paragraph_format.line_spacing = 1.32
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.widow_control = True

    fb = get_front_and_back_text(chapters)
    toc_pages = toc_pages or {}

    # Section 0: Half-Title Page (p. i)
    sec0 = doc.sections[0]
    _configure_section_geometry(sec0)
    _configure_empty_headers_footers(sec0)
    _set_pg_num_type(sec0, fmt="lowerRoman", start=1)

    p_ht = doc.add_paragraph()
    p_ht.paragraph_format.space_before = Pt(170)
    p_ht.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_ht = p_ht.add_run("THE WEIGHT OF NODDING")
    r_ht.font.name = "Georgia"
    r_ht.font.size = Pt(17)
    r_ht.font.bold = True
    r_ht.font.color.rgb = NAVY

    # Section 1: Also by Anam Sajjad (p. ii)
    sec1 = doc.add_section(WD_SECTION.NEW_PAGE)
    _configure_section_geometry(sec1)
    _configure_empty_headers_footers(sec1)
    _set_pg_num_type(sec1, fmt="lowerRoman", start=None)

    p_ab = doc.add_paragraph()
    p_ab.paragraph_format.space_before = Pt(110)
    p_ab.paragraph_format.space_after = Pt(16)
    p_ab.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_ab = p_ab.add_run("ALSO BY ANAM SAJJAD")
    r_ab.font.name = "Georgia"
    r_ab.font.size = Pt(10.5)
    r_ab.font.bold = True
    r_ab.font.color.rgb = GOLD_ACCENT

    for kind, work_title, desc in fb["also_by"]:
        p_w = doc.add_paragraph()
        p_w.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_w.paragraph_format.space_after = Pt(12)
        p_w.paragraph_format.line_spacing = 1.25
        rk = p_w.add_run(f"{kind}\n")
        rk.font.name = "Georgia"
        rk.font.size = Pt(8.5)
        rk.font.color.rgb = TEXT_MUTED
        rt = p_w.add_run(f"{work_title}\n")
        rt.font.name = "Georgia"
        rt.font.size = Pt(10.5)
        rt.font.italic = True
        rt.font.bold = True
        rt.font.color.rgb = NAVY
        rd = p_w.add_run(desc)
        rd.font.name = "Georgia"
        rd.font.size = Pt(8.5)
        rd.font.color.rgb = TEXT_MUTED

    # Section 2: Title Page (p. iii)
    sec2 = doc.add_section(WD_SECTION.NEW_PAGE)
    _configure_section_geometry(sec2)
    _configure_empty_headers_footers(sec2)
    _set_pg_num_type(sec2, fmt="lowerRoman", start=None)

    p_t = doc.add_paragraph()
    p_t.paragraph_format.space_before = Pt(95)
    p_t.paragraph_format.space_after = Pt(10)
    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_t = p_t.add_run("THE WEIGHT OF NODDING")
    r_t.font.name = "Georgia"
    r_t.font.size = Pt(22)
    r_t.font.bold = True
    r_t.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(24)
    p_sub.paragraph_format.line_spacing = 1.3
    r_sub = p_sub.add_run(
        "A Political Scientist's Two-Year Chronicle of Hostel Life,\n"
        "Institutional Silence, and the Cost of Agreement"
    )
    r_sub.font.name = "Georgia"
    r_sub.font.size = Pt(11.5)
    r_sub.font.italic = True
    r_sub.font.color.rgb = TEXT_MUTED

    p_div_t = doc.add_paragraph()
    p_div_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_div_t.paragraph_format.space_after = Pt(40)
    r_div_t = p_div_t.add_run("* * *")
    r_div_t.font.size = Pt(10)
    r_div_t.font.color.rgb = GOLD_ACCENT

    p_auth = doc.add_paragraph()
    p_auth.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_auth.paragraph_format.space_after = Pt(6)
    r_auth = p_auth.add_run("ANAM SAJJAD")
    r_auth.font.name = "Georgia"
    r_auth.font.size = Pt(13)
    r_auth.font.bold = True
    r_auth.font.color.rgb = TEXT_DARK

    p_aff = doc.add_paragraph()
    p_aff.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_aff.paragraph_format.space_after = Pt(80)
    p_aff.paragraph_format.line_spacing = 1.35
    r_aff = p_aff.add_run(
        "Department of Political Science\n"
        "Bahauddin Zakariya University, Multan\n"
        f"Companion Research DOI: {PAPER_DOI}"
    )
    r_aff.font.name = "Georgia"
    r_aff.font.size = Pt(9.2)
    r_aff.font.color.rgb = TEXT_MUTED

    p_imp = doc.add_paragraph()
    p_imp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_imp = p_imp.add_run("INDEPENDENT ACADEMIC PRESS\nMultan & Islamabad, Pakistan")
    r_imp.font.name = "Georgia"
    r_imp.font.size = Pt(8.5)
    r_imp.font.bold = True
    r_imp.font.color.rgb = NAVY

    # Section 3: Copyright Page (p. iv)
    sec3 = doc.add_section(WD_SECTION.NEW_PAGE)
    _configure_section_geometry(sec3)
    _configure_empty_headers_footers(sec3)
    _set_pg_num_type(sec3, fmt="lowerRoman", start=None)

    p_cp = doc.add_paragraph()
    p_cp.paragraph_format.space_before = Pt(110)
    p_cp.paragraph_format.line_spacing = 1.3
    r_cp = p_cp.add_run(
        f"{BOOK_TITLE}: {BOOK_SUBTITLE}\n\n"
        "Copyright © 2024-2026 by Anam Sajjad. All rights reserved.\n"
        "Definitive Expanded Edition: November 2026.\n"
        "Published by Independent Academic Press, Multan & Islamabad, Pakistan.\n\n"
        "ISBN: Pending Publisher Assignment (Print & eBook Editions)\n"
        f"Web Edition: {WEB_URL}\n"
        f"Author Portfolio: {PORTFOLIO_URL}\n\n"
        "Academic Affiliation:\n"
        "Department of Political Science, Bahauddin Zakariya University, Bosan Road, Multan 60800, Punjab, Pakistan.\n"
        f"Author Correspondence: {AUTHOR_EMAIL} | ORCID: {AUTHOR_ORCID}\n\n"
        "Companion Empirical Monograph:\n"
        f"Sajjad, A., & Yousaf, M. (2026). {PAPER_TITLE}. CERN Zenodo. DOI: {PAPER_DOI}.\n\n"
        "Cataloging-in-Publication Data:\n"
        "1. Political Science, Pakistan, Higher Education. 2. Student Movements, Southern Punjab, Bahauddin Zakariya University. "
        "3. Women in Higher Education, Social Conditions. 4. Governance, Energy Economics, and Public Policy, Pakistan.\n\n"
        "Typeset in Georgia 6 x 9 inch trade paperback format."
    )
    r_cp.font.name = "Georgia"
    r_cp.font.size = Pt(8.4)
    r_cp.font.color.rgb = TEXT_MUTED

    # Section 4: Dedication (p. v)
    sec4 = doc.add_section(WD_SECTION.NEW_PAGE)
    _configure_section_geometry(sec4)
    _configure_empty_headers_footers(sec4)
    _set_pg_num_type(sec4, fmt="lowerRoman", start=None)

    p_ded = doc.add_paragraph()
    p_ded.paragraph_format.space_before = Pt(115)
    p_ded.paragraph_format.line_spacing = 1.35
    p_ded.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_ded = p_ded.add_run("\n\n".join(fb["dedication_stanzas"]))
    r_ded.font.name = "Georgia"
    r_ded.font.size = Pt(10.2)
    r_ded.font.italic = True
    r_ded.font.color.rgb = TEXT_DARK

    # Section 5: Table of Contents (p. vi)
    sec5 = doc.add_section(WD_SECTION.NEW_PAGE)
    _configure_section_geometry(sec5)
    _configure_running_headers_footers(sec5, "", "", suppress_first_header=True, show_footer_num=True)
    _set_pg_num_type(sec5, fmt="lowerRoman", start=None)

    p_toc_h = doc.add_paragraph()
    p_toc_h.paragraph_format.space_before = Pt(6)
    p_toc_h.paragraph_format.space_after = Pt(10)
    p_toc_h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_toc_h = p_toc_h.add_run("TABLE OF CONTENTS")
    r_toc_h.font.name = "Georgia"
    r_toc_h.font.size = Pt(13)
    r_toc_h.font.bold = True
    r_toc_h.font.color.rgb = NAVY

    toc_entries: List[Tuple[str, str, str]] = [
        ("preface", "Preface", "Author's Note: Why This Book Exists"),
    ]
    for ch in chapters:
        toc_entries.append((ch.id, ch.part, ch.title))
    toc_entries.append(("acknowledgments", "Back Matter", "Acknowledgments & Research Attribution"))
    toc_entries.append(("about_author", "Author", "About the Author"))

    toc_table = doc.add_table(rows=0, cols=3)
    toc_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    toc_table.autofit = False
    _set_table_no_borders(toc_table)

    for key, part_lbl, title_lbl in toc_entries:
        row = toc_table.add_row()
        c0, c1, c2 = row.cells
        c0.width = Inches(0.85)
        c1.width = Inches(3.22)
        c2.width = Inches(0.43)
        for cell in (c0, c1, c2):
            _set_cell_margins(cell, top=28, bottom=28, left=30, right=30)

        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_after = Pt(0)
        p0.paragraph_format.line_spacing = 1.12
        r0 = p0.add_run(part_lbl)
        r0.font.name = "Georgia"
        r0.font.size = Pt(8.3)
        r0.font.bold = True
        r0.font.color.rgb = NAVY

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_after = Pt(0)
        p1.paragraph_format.line_spacing = 1.12
        r1 = p1.add_run(title_lbl)
        r1.font.name = "Georgia"
        r1.font.size = Pt(8.3)
        r1.font.color.rgb = TEXT_DARK

        p2 = c2.paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p2.paragraph_format.space_after = Pt(0)
        p2.paragraph_format.line_spacing = 1.12
        r2 = p2.add_run(toc_pages.get(key, "..."))
        r2.font.name = "Georgia"
        r2.font.size = Pt(8.3)
        r2.font.color.rgb = TEXT_MUTED

    # Section 6: Author's Note & Preface (p. vii+)
    sec6 = doc.add_section(WD_SECTION.NEW_PAGE)
    _configure_section_geometry(sec6)
    _configure_running_headers_footers(
        sec6,
        "AUTHOR'S NOTE & PREFACE",
        AUTHOR_NAME,
        suppress_first_header=True,
        show_footer_num=True,
    )
    _set_pg_num_type(sec6, fmt="lowerRoman", start=None)

    _add_chapter_opener(doc, "Author's Note & Preface", "Why This Book Exists")
    for idx_p, para in enumerate(fb["preface_paras"]):
        _add_body_paragraph(doc, para, indent=(idx_p > 0))
    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(12)
    p_sig.paragraph_format.line_spacing = 1.3
    r_sig = p_sig.add_run(f"{AUTHOR_NAME}\nMultan, February 2026")
    r_sig.font.name = "Georgia"
    r_sig.font.size = Pt(10)
    r_sig.font.italic = True
    r_sig.font.color.rgb = NAVY

    # Body Chapters (Prologue restarts Arabic at 1)
    for idx, ch in enumerate(chapters):
        sec = doc.add_section(WD_SECTION.NEW_PAGE)
        _configure_section_geometry(sec)
        _configure_running_headers_footers(
            sec,
            BOOK_TITLE,
            AUTHOR_NAME,
            suppress_first_header=True,
            show_footer_num=True,
        )
        _set_pg_num_type(sec, fmt="decimal", start=1 if idx == 0 else None)

        _add_chapter_opener(doc, ch.part, ch.title)
        _render_markdown_body(doc, ch.raw_md)

    # Back Matter 1: Acknowledgments
    sec_ack = doc.add_section(WD_SECTION.NEW_PAGE)
    _configure_section_geometry(sec_ack)
    _configure_running_headers_footers(
        sec_ack,
        "ACKNOWLEDGMENTS",
        AUTHOR_NAME,
        suppress_first_header=True,
        show_footer_num=True,
    )
    _set_pg_num_type(sec_ack, fmt="decimal", start=None)
    _add_chapter_opener(doc, "Acknowledgments", "Research Attribution & Gratitude")
    _add_body_paragraph(
        doc,
        "This book and the empirical research underpinning it would not have been possible "
        "without the courage, brilliance, and solidarity of the following individuals and organizations:",
        indent=False,
    )
    for idx_a, item in enumerate(fb["ack_items"], 1):
        _add_list_paragraph(doc, f"{idx_a}. ", item, base_size=Pt(10.0), space_after=Pt(6))

    # Back Matter 2: About the Author
    sec_auth = doc.add_section(WD_SECTION.NEW_PAGE)
    _configure_section_geometry(sec_auth)
    _configure_running_headers_footers(
        sec_auth,
        "ABOUT THE AUTHOR",
        AUTHOR_NAME,
        suppress_first_header=True,
        show_footer_num=True,
    )
    _set_pg_num_type(sec_auth, fmt="decimal", start=None)
    _add_chapter_opener(doc, "About the Author", AUTHOR_NAME)
    for idx_ab, para in enumerate(fb["about_paras"]):
        _add_body_paragraph(doc, para, indent=False, space_after=Pt(8))

    doc.save(DOCX_PATH)


def export_docx_to_pdf_via_word(docx_path: str, pdf_path: str) -> None:
    """Export DOCX to print-ready PDF using Microsoft Word COM automation."""
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
    pythoncom.CoInitialize()
    word = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc_com = word.Documents.Open(os.path.abspath(docx_path), ReadOnly=True)
        doc_com.Fields.Update()
        doc_com.ExportAsFixedFormat(
            OutputFileName=os.path.abspath(pdf_path),
            ExportFormat=17,  # wdExportFormatPDF
            OpenAfterExport=False,
            OptimizeFor=0,  # wdExportOptimizeForPrint
            UseISO19005_1=False,
            IncludeDocProps=True,
            KeepIRM=True,
            CreateBookmarks=1,  # wdExportCreateHeadingBookmarks
            DocStructureTags=True,
            BitmapMissingFonts=True,
        )
        doc_com.Close(False)
    finally:
        if word is not None:
            try:
                word.Quit(False)
            except Exception:
                pass
        pythoncom.CoUninitialize()


def _int_to_roman(n: int) -> str:
    vals = [(10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    res = ""
    for v, s in vals:
        while n >= v:
            res += s
            n -= v
    return res


def resolve_toc_pages(pdf_path: str, chapters: List[Chapter]) -> Tuple[Dict[str, str], int]:
    """Read actual printed page numbers for every TOC entry from Pass 1 PDF."""
    reader = pypdf.PdfReader(pdf_path)
    page_texts = [p.extract_text() or "" for p in reader.pages]

    # Locate Prologue opener (first body page = Arabic page 1) after TOC
    body_start_idx = None
    for idx, txt in enumerate(page_texts):
        if idx >= 5 and "PROLOGUE" in txt and "The Anatomy of the Reflex" in txt:
            body_start_idx = idx
            break
    if body_start_idx is None:
        raise RuntimeError("Could not locate Prologue page in Pass 1 PDF.")

    page_map: Dict[str, str] = {}
    # Front matter preface
    for idx in range(5, body_start_idx):
        if "AUTHOR'S NOTE & PREFACE" in page_texts[idx] and "Why This Book Exists" in page_texts[idx]:
            page_map["preface"] = _int_to_roman(idx + 1)
            break

    # Body chapters (Arabic page = idx - body_start_idx + 1)
    search_from = body_start_idx
    for ch in chapters:
        part_upper = ch.part.upper()
        title_snippet = ch.title[:28]
        for idx in range(search_from, len(page_texts)):
            txt = page_texts[idx]
            if part_upper in txt and title_snippet in txt:
                page_map[ch.id] = str(idx - body_start_idx + 1)
                search_from = idx + 1
                break

    for idx in range(search_from, len(page_texts)):
        txt = page_texts[idx]
        if "ACKNOWLEDGMENTS" in txt and "Research Attribution & Gratitude" in txt and "acknowledgments" not in page_map:
            page_map["acknowledgments"] = str(idx - body_start_idx + 1)
        if "ABOUT THE AUTHOR" in txt and "Anam Sajjad" in txt and "about_author" not in page_map:
            page_map["about_author"] = str(idx - body_start_idx + 1)

    return page_map, len(reader.pages)


def inject_pdf_metadata(pdf_path: str) -> None:
    """Embed publication metadata fields into the final PDF."""
    reader = pypdf.PdfReader(pdf_path)
    writer = pypdf.PdfWriter()
    writer.append_pages_from_reader(reader)
    writer.add_metadata(
        {
            "/Title": BOOK_TITLE,
            "/Author": AUTHOR_NAME,
            "/Subject": BOOK_SUBTITLE,
            "/Keywords": f"Anam Sajjad, The Weight of Nodding, BZU Multan, Political Science, {PAPER_DOI}",
            "/Creator": "The Weight of Nodding Publishing Pipeline (Microsoft Word)",
        }
    )
    tmp_path = pdf_path + ".meta.tmp"
    with open(tmp_path, "wb") as fh:
        writer.write(fh)
    os.replace(tmp_path, pdf_path)


# ---------------------------------------------------------------------------
# Web Reader (chapters_data.js) & EPUB 3.0 Builders
# ---------------------------------------------------------------------------

def _inline_md_to_html(text: str) -> str:
    escaped = html.escape(text, quote=False)
    escaped = re.sub(r"\*\*\*(.*?)\*\*\*", r"<strong><em>\1</em></strong>", escaped)
    escaped = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*\n]+?)\*", r"<em>\1</em>", escaped)
    escaped = re.sub(r"`([^`\n]+?)`", r"\1", escaped)
    return escaped


def markdown_to_html_fragment(md_text: str, web_mode: bool = True) -> str:
    """Convert chapter markdown cleanly to HTML (shared by Web Reader and EPUB)."""
    lines = md_text.splitlines()
    html_parts: List[str] = []
    in_list = False
    list_type: Optional[str] = None
    in_margin_box = False

    def close_list() -> None:
        nonlocal in_list, list_type
        if in_list and list_type:
            html_parts.append(f"</{list_type}>")
            in_list = False
            list_type = None

    def close_margin() -> None:
        nonlocal in_margin_box
        if in_margin_box:
            html_parts.append("</div></div>")
            in_margin_box = False

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            close_list()
            continue

        if line.startswith("# "):
            continue
        elif line.startswith("### ") and "Strategist's Margin" in line:
            close_list()
            close_margin()
            html_parts.append(
                "<div class='strategist-margin-box'>"
                "<div class='margin-header'>"
                "<span class='margin-badge'>THE STRATEGIST'S MARGIN</span>"
                "<h3>Tactical Protocols for Daring Women</h3>"
                "</div><div class='margin-body'>"
            )
            in_margin_box = True
        elif line.startswith("#### "):
            close_list()
            html_parts.append(f"<h4 class='protocol-title'>{_inline_md_to_html(line[5:].strip())}</h4>")
        elif line.startswith("### "):
            close_list()
            close_margin()
            html_parts.append(f"<h3>{_inline_md_to_html(line[4:].strip())}</h3>")
        elif line.startswith("## "):
            close_list()
            close_margin()
            html_parts.append(f"<h2>{_inline_md_to_html(line[3:].strip())}</h2>")
        elif line.startswith("> "):
            close_list()
            html_parts.append(f"<blockquote>{_inline_md_to_html(line[2:].strip())}</blockquote>")
        elif line.startswith("* ") or line.startswith("- "):
            if not in_list or list_type != "ul":
                close_list()
                html_parts.append("<ul>")
                in_list = True
                list_type = "ul"
            html_parts.append(f"<li>{_inline_md_to_html(line[2:].strip())}</li>")
        elif re.match(r"^\d+\.\s+", line):
            if not in_list or list_type != "ol":
                close_list()
                html_parts.append("<ol>")
                in_list = True
                list_type = "ol"
            item = re.sub(r"^\d+\.\s+", "", line).strip()
            html_parts.append(f"<li>{_inline_md_to_html(item)}</li>")
        elif line == "---":
            close_list()
            if web_mode:
                html_parts.append("<hr class='divider'/>")
            else:
                html_parts.append("<p class='scene-break'>* * *</p>")
        else:
            close_list()
            html_parts.append(f"<p>{_inline_md_to_html(line)}</p>")

    close_list()
    close_margin()
    return "\n".join(html_parts)


def generate_chapters_data_js(chapters: List[Chapter], pdf_pages: int) -> None:
    """Write chapters_data.js synced directly with manuscript/*.md."""
    payload = [
        {
            "id": ch.id,
            "part": ch.part,
            "title": ch.title,
            "words": ch.words,
            "readTime": ch.read_time,
            "contentHtml": markdown_to_html_fragment(ch.raw_md, web_mode=True),
        }
        for ch in chapters
    ]
    total_words = sum(ch.words for ch in chapters)
    metadata = {
        "bookTitle": BOOK_TITLE,
        "subtitle": BOOK_SUBTITLE,
        "author": AUTHOR_NAME,
        "institution": "Department of Political Science, Bahauddin Zakariya University (BZU), Multan",
        "leadResearch": PAPER_TITLE,
        "doi": PAPER_DOI,
        "orcid": AUTHOR_ORCID,
        "email": AUTHOR_EMAIL,
        "totalWords": total_words,
        "totalPages": pdf_pages,
        "totalChapters": len(chapters),
        "edition": f"Definitive {pdf_pages}-Page Expanded Edition (November 2026)",
    }
    js = (
        "// The Weight of Nodding - Book Data & Metadata\n"
        f"const BOOK_METADATA = {json.dumps(metadata, indent=2, ensure_ascii=False)};\n"
        f"const BOOK_DATA = {json.dumps(payload, indent=2, ensure_ascii=False)};\n"
    )
    with open(CHAPTERS_JS_PATH, "w", encoding="utf-8") as fh:
        fh.write(js)


def build_epub(chapters: List[Chapter]) -> None:
    """Build and XML-validate an EPUB 3.0 package for digital/KDP publishing."""
    book_uuid = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, WEB_URL)}"
    fb = get_front_and_back_text(chapters)

    epub_css = """
body { font-family: Georgia, "Times New Roman", serif; line-height: 1.55; margin: 1.2em; color: #1f242b; }
h1, h2, h3, h4 { font-family: Georgia, serif; color: #1B365D; line-height: 1.25; }
.part-label { text-align: center; text-transform: uppercase; letter-spacing: 0.14em; font-size: 0.78em; color: #9A7628; font-weight: bold; margin-top: 2em; margin-bottom: 0.4em; }
.chapter-title { text-align: center; font-size: 1.45em; margin-top: 0; margin-bottom: 0.6em; }
.scene-break { text-align: center; color: #9A7628; margin: 1.3em 0; letter-spacing: 0.25em; }
p { text-align: justify; margin: 0 0 0.7em 0; }
h3 { font-size: 1.1em; margin-top: 1.4em; margin-bottom: 0.45em; }
ul, ol { margin: 0.5em 0 0.8em 1.4em; }
li { margin-bottom: 0.35em; }
.strategist-margin-box { background: #f4f6fa; border-left: 4px solid #1B365D; border-top: 1px solid #d5dce6; border-right: 1px solid #d5dce6; border-bottom: 1px solid #d5dce6; padding: 1em 1.1em; margin: 1.6em 0; }
.margin-badge { display: block; font-size: 0.75em; letter-spacing: 0.12em; color: #9A7628; font-weight: bold; }
.margin-header h3 { margin: 0.2em 0 0.6em 0; font-size: 1.1em; }
.protocol-title { margin: 0.9em 0 0.35em 0; font-size: 0.98em; color: #1B365D; }
.center-block { text-align: center; margin-top: 3em; }
.dedication p { text-align: center; font-style: italic; margin-bottom: 1.2em; }
.copyright p { text-align: left; font-size: 0.85em; color: #555; line-height: 1.45; }
"""

    def wrap_xhtml(title_txt: str, body_html: str) -> str:
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en">\n'
            "<head>\n"
            '  <meta charset="UTF-8"/>\n'
            f"  <title>{html.escape(title_txt)}</title>\n"
            '  <link rel="stylesheet" type="text/css" href="styles/book.css"/>\n'
            "</head>\n"
            "<body>\n"
            f"{body_html}\n"
            "</body>\n"
            "</html>\n"
        )

    xhtml_files: List[Tuple[str, str, str]] = []  # (id, href, xml_str)

    # Cover
    xhtml_files.append(
        (
            "cover",
            "cover.xhtml",
            wrap_xhtml(
                "Cover",
                '<div style="text-align:center;"><img src="images/cover.jpg" alt="The Weight of Nodding Cover" style="max-width:100%;height:auto;"/></div>',
            ),
        )
    )
    # Title
    xhtml_files.append(
        (
            "titlepage",
            "title.xhtml",
            wrap_xhtml(
                BOOK_TITLE,
                f'<div class="center-block"><h1>{html.escape(BOOK_TITLE)}</h1>'
                f'<p style="text-align:center;font-style:italic;">{html.escape(BOOK_SUBTITLE)}</p>'
                f'<p class="scene-break">* * *</p>'
                f'<p style="text-align:center;"><strong>{html.escape(AUTHOR_NAME)}</strong></p>'
                f'<p style="text-align:center;">Department of Political Science, Bahauddin Zakariya University, Multan</p>'
                f'<p style="text-align:center;">Independent Academic Press | Multan &amp; Islamabad, Pakistan</p></div>',
            ),
        )
    )
    # Copyright
    xhtml_files.append(
        (
            "copyright",
            "copyright.xhtml",
            wrap_xhtml(
                "Copyright",
                '<div class="copyright">'
                f"<p><strong>{html.escape(BOOK_TITLE)}: {html.escape(BOOK_SUBTITLE)}</strong></p>"
                "<p>Copyright &#169; 2024-2026 by Anam Sajjad. All rights reserved.<br/>"
                "Definitive Expanded Edition: November 2026.<br/>"
                "Published by Independent Academic Press, Multan &amp; Islamabad, Pakistan.</p>"
                f"<p>Author Correspondence: {AUTHOR_EMAIL} | ORCID: {AUTHOR_ORCID}<br/>"
                f"Companion Monograph: Sajjad, A., &amp; Yousaf, M. (2026). <em>{html.escape(PAPER_TITLE)}</em>. "
                f"CERN Zenodo. DOI: {PAPER_DOI}.</p>"
                "<p>Cataloging-in-Publication Data: 1. Political Science, Pakistan, Higher Education. "
                "2. Student Movements, Southern Punjab, Bahauddin Zakariya University. "
                "3. Women in Higher Education, Social Conditions. 4. Governance, Energy Economics, and Public Policy, Pakistan.</p>"
                "</div>",
            ),
        )
    )
    # Dedication
    ded_html = "".join(
        "<p>" + html.escape(s).replace("\n", "<br/>") + "</p>"
        for s in fb["dedication_stanzas"]
    )
    xhtml_files.append(("dedication", "dedication.xhtml", wrap_xhtml("Dedication", f'<div class="dedication">{ded_html}</div>')))

    # Preface
    pref_html = (
        '<p class="part-label">Author\'s Note &amp; Preface</p>'
        '<h1 class="chapter-title">Why This Book Exists</h1>'
        '<p class="scene-break">* * *</p>'
        + "".join(f"<p>{_inline_md_to_html(p)}</p>" for p in fb["preface_paras"])
        + f"<p><em>{html.escape(AUTHOR_NAME)}</em><br/><em>Multan, February 2026</em></p>"
    )
    xhtml_files.append(("preface", "preface.xhtml", wrap_xhtml("Author's Note & Preface", pref_html)))

    # Chapters
    for ch in chapters:
        body = (
            f'<p class="part-label">{html.escape(ch.part)}</p>'
            f'<h1 class="chapter-title">{html.escape(ch.title)}</h1>'
            '<p class="scene-break">* * *</p>'
            + markdown_to_html_fragment(ch.raw_md, web_mode=False)
        )
        xhtml_files.append((ch.id, f"{ch.id}.xhtml", wrap_xhtml(f"{ch.part}: {ch.title}", body)))

    # Back matter
    ack_html = (
        '<p class="part-label">Acknowledgments</p>'
        '<h1 class="chapter-title">Research Attribution &amp; Gratitude</h1>'
        '<p class="scene-break">* * *</p>'
        "<p>This book and the empirical research underpinning it would not have been possible "
        "without the courage, brilliance, and solidarity of the following individuals and organizations:</p>"
        "<ol>"
        + "".join(f"<li>{_inline_md_to_html(item)}</li>" for item in fb["ack_items"])
        + "</ol>"
    )
    xhtml_files.append(("acknowledgments", "acknowledgments.xhtml", wrap_xhtml("Acknowledgments", ack_html)))

    about_html = (
        '<p class="part-label">About the Author</p>'
        f'<h1 class="chapter-title">{html.escape(AUTHOR_NAME)}</h1>'
        '<p class="scene-break">* * *</p>'
        + "".join(f"<p>{_inline_md_to_html(p)}</p>" for p in fb["about_paras"])
    )
    xhtml_files.append(("about_author", "about_author.xhtml", wrap_xhtml("About the Author", about_html)))

    # Navigation (EPUB 3 nav.xhtml + EPUB 2 toc.ncx)
    nav_entries = [("preface.xhtml", "Author's Note & Preface: Why This Book Exists")]
    for ch in chapters:
        nav_entries.append((f"{ch.id}.xhtml", f"{ch.part}: {ch.title}"))
    nav_entries.append(("acknowledgments.xhtml", "Acknowledgments & Research Attribution"))
    nav_entries.append(("about_author.xhtml", "About the Author"))

    nav_lis = "\n".join(f'      <li><a href="{href}">{html.escape(lbl)}</a></li>' for href, lbl in nav_entries)
    nav_xhtml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE html>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en">\n'
        '<head><meta charset="UTF-8"/><title>Table of Contents</title>'
        '<link rel="stylesheet" type="text/css" href="styles/book.css"/></head>\n'
        '<body>\n'
        '  <nav epub:type="toc" id="toc">\n'
        '    <h1>Table of Contents</h1>\n'
        '    <ol>\n'
        f"{nav_lis}\n"
        '    </ol>\n'
        '  </nav>\n'
        '</body>\n</html>\n'
    )

    ncx_points = "\n".join(
        f'    <navPoint id="np-{i}" playOrder="{i}">'
        f"<navLabel><text>{html.escape(lbl)}</text></navLabel>"
        f'<content src="{href}"/></navPoint>'
        for i, (href, lbl) in enumerate(nav_entries, 1)
    )
    toc_ncx = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
        "  <head>\n"
        f'    <meta name="dtb:uid" content="{book_uuid}"/>\n'
        '    <meta name="dtb:depth" content="1"/>\n'
        '    <meta name="dtb:totalPageCount" content="0"/>\n'
        '    <meta name="dtb:maxPageNumber" content="0"/>\n'
        "  </head>\n"
        f"  <docTitle><text>{html.escape(BOOK_TITLE)}</text></docTitle>\n"
        f"  <navMap>\n{ncx_points}\n  </navMap>\n"
        "</ncx>\n"
    )

    manifest_items = [
        '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '    <item id="css" href="styles/book.css" media-type="text/css"/>',
        '    <item id="cover-img" href="images/cover.jpg" media-type="image/jpeg" properties="cover-image"/>',
    ]
    spine_items = []
    for item_id, href, _ in xhtml_files:
        manifest_items.append(f'    <item id="{item_id}" href="{href}" media-type="application/xhtml+xml"/>')
        spine_items.append(f'    <itemref idref="{item_id}"/>')

    content_opf = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="BookId" xml:lang="en">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f'    <dc:identifier id="BookId">{book_uuid}</dc:identifier>\n'
        f"    <dc:title>{html.escape(BOOK_TITLE)}: {html.escape(BOOK_SUBTITLE)}</dc:title>\n"
        f"    <dc:creator>{html.escape(AUTHOR_NAME)}</dc:creator>\n"
        "    <dc:language>en</dc:language>\n"
        "    <dc:publisher>Independent Academic Press</dc:publisher>\n"
        "    <dc:date>2026-11-28</dc:date>\n"
        "    <dc:rights>Copyright 2024-2026 by Anam Sajjad. All rights reserved.</dc:rights>\n"
        '    <meta property="dcterms:modified">2026-11-28T16:00:00Z</meta>\n'
        '    <meta name="cover" content="cover-img"/>\n'
        "  </metadata>\n"
        "  <manifest>\n"
        + "\n".join(manifest_items)
        + "\n  </manifest>\n"
        '  <spine toc="ncx">\n'
        + "\n".join(spine_items)
        + "\n  </spine>\n"
        "</package>\n"
    )

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        "  <rootfiles>\n"
        '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>\n'
        "  </rootfiles>\n"
        "</container>\n"
    )

    # XML-validate every generated XML/XHTML payload
    for label, xml_str in [("container.xml", container_xml), ("content.opf", content_opf), ("toc.ncx", toc_ncx), ("nav.xhtml", nav_xhtml)]:
        etree.fromstring(xml_str.encode("utf-8"))
    for item_id, _, xml_str in xhtml_files:
        etree.fromstring(xml_str.encode("utf-8"))

    with zipfile.ZipFile(EPUB_PATH, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/styles/book.css", epub_css.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.write(COVER_PATH, "OEBPS/images/cover.jpg", compress_type=zipfile.ZIP_DEFLATED)
        for _, href, xml_str in xhtml_files:
            zf.writestr(f"OEBPS/{href}", xml_str.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)


def main() -> None:
    chapters = load_chapters()
    print(f"Loaded {len(chapters)} chapters ({sum(c.words for c in chapters):,} chapter words).")

    full_words = compile_full_manuscript(chapters)
    print(f"Compiled FULL_MANUSCRIPT.md ({full_words:,} total words).")

    generate_cover_images()
    print(f"Generated covers: {os.path.basename(COVER_PATH)}, {os.path.basename(OG_COVER_PATH)}.")

    # Pass 1: Build DOCX + export PDF to resolve exact printed page numbers
    build_docx(chapters, toc_pages=None)
    export_docx_to_pdf_via_word(DOCX_PATH, PDF_PATH)
    toc_pages, total_pages = resolve_toc_pages(PDF_PATH, chapters)
    print(f"Pass 1 PDF ({total_pages} pages) resolved {len(toc_pages)}/{len(chapters) + 3} TOC entries.")

    # Pass 2: Rebuild DOCX with exact TOC page numbers and re-export final PDF
    build_docx(chapters, toc_pages=toc_pages)
    export_docx_to_pdf_via_word(DOCX_PATH, PDF_PATH)
    inject_pdf_metadata(PDF_PATH)

    final_reader = pypdf.PdfReader(PDF_PATH)
    final_pages = len(final_reader.pages)
    blank_pages = [
        idx + 1
        for idx, page in enumerate(final_reader.pages)
        if idx >= 1 and len((page.extract_text() or "").strip()) < 25
    ]
    assert "THE WEIGHT OF NODDING" in (final_reader.pages[0].extract_text() or ""), "Missing Half-Title on Page 1"
    final_toc_pages, _ = resolve_toc_pages(PDF_PATH, chapters)
    assert final_toc_pages == toc_pages, f"TOC page drift: {toc_pages} != {final_toc_pages}"
    assert not blank_pages, f"Unexpected near-blank pages in final PDF: {blank_pages}"
    print(f"Final Print PDF: {final_pages} pages ({os.path.getsize(PDF_PATH):,} bytes) | Blank pages: 0 | TOC verified.")

    generate_chapters_data_js(chapters, final_pages)
    print(f"Generated {os.path.basename(CHAPTERS_JS_PATH)}.")

    build_epub(chapters)
    print(f"Generated & validated EPUB 3.0: {os.path.basename(EPUB_PATH)} ({os.path.getsize(EPUB_PATH):,} bytes).")


if __name__ == "__main__":
    main()
