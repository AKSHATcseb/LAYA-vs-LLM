"""
srs_evolution.document_parser
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Layout- and context-preserving SRS document parser supporting PDF, DOCX,
Markdown, and plain text.

Capabilities:
- PDF extraction via PyMuPDF (fitz) with pypdf fallback:
  - Interleaves non-table prose and ruled tables in reading order using bounding-box
    exclusion (prevents duplicate extraction between table cells and prose).
  - Strips repeating multi-page headers/footers and standalone page numbers.
  - Repairs character-spaced or line-wrapped PDF headings (e.g., "1 .1 \\n P u r p o s e:").
  - Normalizes Unicode ligatures, non-breaking spaces, and bullet glyphs.
  - Filters Table of Contents, Revision History, and Approval metadata tables.
- DOCX extraction via python-docx (with stdlib zipfile/XML fallback) walking body
  elements in exact document order (paragraphs, lists, headings, and tables).
- Markdown & plain text extraction preserving headings, pipe tables, HTML <table>
  blocks, and multi-level bullet/numbered lists.
- Builds section-aware, zero-context-loss document chunks and auto-extracts
  SRSContext metadata (title, domain summary, glossary).
"""

from __future__ import annotations

import html
import logging
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class DocumentElement:
    """A structural block parsed from an SRS document."""
    element_type: str  # "heading", "paragraph", "list_item", "table", "diagram_caption"
    text: str
    section: str = "General Requirements"
    section_path: str = "General Requirements"
    section_role: str = "general"  # "non_requirement_meta", "contextual_intro", "constraint_or_interface", "requirement_bearing", "general"
    page: Optional[int] = None
    line_number: Optional[int] = None
    source_type: str = "paragraph"  # "paragraph", "table", "list_item", "bullet", "numbered_list", "heading"
    lead_in_context: Optional[str] = None
    bullet_children: List[str] = field(default_factory=list)
    table_headers: List[str] = field(default_factory=list)
    table_rows: List[List[str]] = field(default_factory=list)
    table_caption: Optional[str] = None
    is_excluded_section: bool = False


@dataclass
class ParsedDocument:
    """Complete structured representation of an uploaded SRS document."""
    title: str
    source_format: str
    elements: List[DocumentElement] = field(default_factory=list)
    glossary: Dict[str, str] = field(default_factory=dict)
    domain_summary: str = ""
    total_pages: int = 1
    toc_outline: List[str] = field(default_factory=list)
    full_text_by_page: Dict[int, str] = field(default_factory=dict)
    structure_classification: str = "semi_structured"  # "structured", "semi_structured", "unstructured", "mixed_format"
    conventions: Dict[str, str] = field(default_factory=dict)
    sections_tree: List[Dict[str, Any]] = field(default_factory=list)
    ocr_pages: List[int] = field(default_factory=list)
    ocr_status: str = "not_needed"  # "not_needed", "applied", "unavailable_graceful"

    @property
    def combined_normalized_text(self) -> str:
        """Full normalized text across all pages/elements for evidence grounding."""
        if self.full_text_by_page:
            return "\n\n".join(
                self.full_text_by_page[p] for p in sorted(self.full_text_by_page)
            )
        parts: List[str] = []
        for el in self.elements:
            if el.element_type == "table":
                if el.table_headers:
                    parts.append(" | ".join(el.table_headers))
                for r in el.table_rows:
                    parts.append(" | ".join(r))
            elif el.text:
                parts.append(el.text)
                for c in el.bullet_children:
                    parts.append(c)
        return "\n".join(parts)


# ---------------------------------------------------------------------------
# Normalization & Heading Classification Constants
# ---------------------------------------------------------------------------

LIGATURE_MAP = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "ft",
    "\ufb06": "st",
    "\u00a0": " ",
    "\u2007": " ",
    "\u202f": " ",
    "\uf0d8": "•",
    "\uf0b7": "•",
    "\uf0a7": "•",
    "\u27a2": "•",
    "\u27a4": "•",
    "\u2022": "•",
    "\u25cf": "•",
    "\u25cb": "◦",
    "\u25aa": "•",
    "\u25ab": "◦",
}

NON_REQUIREMENT_META_KEYWORDS = (
    "table of contents",
    "list of figures",
    "list of tables",
    "revision history",
    "document history",
    "document approval",
    "change management process",
    "sign-off",
    "sign off",
    "definitions",
    "definition of terms",
    "glossary",
    "acronyms",
    "abbreviations",
    "list of abbreviations",
    "list of definitions",
    "terminology",
    "document conventions",
    "references",
    "bibliography",
    "acknowledgements",
    "acknowledgments",
    "assumptions and dependencies",
    "assumptions",
    "user documentation",
    "issues list",
    "analysis models",
    "data flow diagram",
    "context analysis diagram",
    "e-r diagram",
    "er diagram",
    "foreword",
    "important notice",
    "legal notice",
)

CONTEXTUAL_INTRO_KEYWORDS = (
    "introduction",
    "purpose",
    "scope",
    "product scope",
    "project scope",
    "overview",
    "project overview",
    "overall description",
    "general description",
    "general project description",
    "product perspective",
    "product functions",
    "intended audience",
    "reading suggestions",
    "problem statement",
    "existing system",
    "current system",
    "solution vision",
    "project vision",
    "background",
    "motivation",
    "system description",
    "architecture overview",
    "user characteristics",
    "user characeristics",
    "user classes",
    "principle actors",
    "principal actors",
    "stakeholders",
    "system design specification",
    "architecture design",
    "methodological approach",
    "user perspective",
    "rationale",
    "project risk",
    "risk analysis",
)

# Backwards-compatible alias
NARRATIVE_INTRO_KEYWORDS = CONTEXTUAL_INTRO_KEYWORDS

CONSTRAINT_OR_INTERFACE_KEYWORDS = (
    "general constraints",
    "design constraints",
    "design and implementation constraints",
    "system constraints",
    "operating environment",
    "technical environment",
    "external interface",
    "interface requirement",
    "user interface",
    "software interface",
    "hardware interface",
    "communication interface",
    "communications interface",
    "technical issues",
    "technical requirements",
    "operational environment",
)

REQUIREMENT_BEARING_KEYWORDS = (
    "specific requirements",
    "system requirements",
    "system features",
    "functional requirements",
    "functional validations",
    "non-functional requirements",
    "nonfunctional requirements",
    "non functional requirements",
    "performance requirements",
    "safety requirements",
    "security requirements",
    "usability requirements",
    "reliability requirements",
    "software quality",
    "data migration",
    "internationalization requirements",
    "training requirements",
    "cultural and political",
    "operational requirements",
    "business rules",
    "data requirements",
    "database requirements",
    "network requirements",
    "other requirements",
    "requirements",
)

METADATA_TABLE_HEADERS = (
    {"date", "description", "author"},
    {"date", "version", "author"},
    {"revision", "date", "author"},
    {"printed name", "title", "date"},
    {"work package", "dissemination level"},
    {"delivery date", "3rd"},
)

REQ_ID_START_RE = re.compile(
    r"^(?:[\*\-\[\(•◦]+\s*)*"
    r"("
    r"(?-i:[A-Z]{2,5}(?:[-_][A-Z0-9]+){0,3})[-_]\d+[A-Za-z0-9\.]*"
    r"|"
    r"(?:REQ|SYS|SAF|SEC|PERF|FUNC|NFR|FR|SR|IR|CR|BR|PR|SQR|EVA|DEM|REC|OSR|UC|TR|UI|SW|HW|IF)"
    r"(?:[-_][A-Z0-9]+){0,3}[-_]?\d+[A-Za-z0-9\.]*"
    r"|"
    r"[FT]\d+(?:\.\d+)*"
    r")"
    r"(?:\s*[\]\)\*:\-–—]|\s+|$)",
    re.IGNORECASE,
)

TOC_LINE_RE = re.compile(r"(?:\.{4,}|…{2,})\s*[ivxlcdm\d]+\s*$", re.IGNORECASE)
STANDALONE_PAGE_NUM_RE = re.compile(
    r"^\s*(?:page\s*\d+(?:\s*of\s*\d+)?|\d+\s*/\s*\d+|p\.?\s*\d+|\d{1,3}|[ivxlcdm]{1,6})\s*$",
    re.IGNORECASE,
)


def normalize_text(text: str) -> str:
    """Normalizes Unicode ligatures, spaces, bullets, and control characters."""
    if not text:
        return ""
    for src, dst in LIGATURE_MAP.items():
        text = text.replace(src, dst)
    text = unicodedata.normalize("NFKC", text)
    # Collapse zero-width / weird control chars (keep \n and \t)
    text = re.sub(r"[\u200b-\u200f\ufeff\u00ad\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", text)
    # Normalize spaced-out decimals like "1  .1" or "4 .  2" when clearly section digits
    return text


def _collapse_spaced_letters(text: str) -> str:
    """
    Repairs letter-spaced PDF artifacts like 'P  u  r  p  o  s  e:',
    '1. Intr odu cti o n', '1.3 D e f i n i ti o n s:', or 'T  e  c  h  n  i c  a  l  I s  s  u  e  s:'
    into clean words while NEVER collapsing normal English prose.
    """
    raw = text.strip()
    s = re.sub(r"\s+", " ", raw).strip()
    if not s:
        return s

    # Clean spaced section numbering like "1 . 1" or "1 .1" -> "1.1"
    s = re.sub(r"\b(\d+)\s*\.\s*(\d+(?:\s*\.\s*\d+)*)", lambda m: re.sub(r"\s+", "", m.group(0)), s)
    s = re.sub(r"^(\d+)\s+\.", r"\1.", s)

    # Never alter lines longer than 55 chars or prose containing sentence periods/commas/semicolons
    body_no_num = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", s)
    if len(s) > 55 or any(p in body_no_num for p in (".", ",", ";", "?")):
        return s

    tokens = s.split(" ")
    if len(tokens) < 2:
        return s

    m_pref = re.match(r"^(\d+(?:\.\d+)*\.?)\s*(.+)$", s)
    pref = (m_pref.group(1) + " ") if m_pref else ""
    body = m_pref.group(2) if m_pref else s
    body_tokens = [t for t in body.split(" ") if t]
    if len(body_tokens) < 2:
        return s

    common_short_words = {
        "a", "an", "as", "at", "be", "by", "do", "go", "he", "if", "in", "is",
        "it", "me", "my", "no", "of", "on", "or", "so", "to", "up", "us", "we",
        "and", "are", "but", "can", "for", "had", "has", "her", "his", "how",
        "its", "may", "new", "not", "now", "old", "one", "our", "out", "see",
        "set", "she", "the", "too", "two", "use", "way", "who", "why", "will",
    }
    stripped_toks = [t.strip(":").lower() for t in body_tokens]
    common_hits = sum(1 for t in stripped_toks if t in common_short_words and len(t) >= 2)
    single_letter_tokens = sum(1 for t in stripped_toks if len(t) == 1 and t.isalpha())

    # Require unmistakable single-letter spacing: >=3 single-letter tokens (excluding English 'a'/'I' prose),
    # and very few common 2-3 letter English stop words
    if single_letter_tokens >= 3 and (single_letter_tokens / len(body_tokens)) >= 0.45 and common_hits <= 1:
        body_raw = re.sub(r"^\s*\d+(?:\s*\.\s*\d+)*\.?\s*", "", raw)
        wide_groups = re.split(r"\s{3,}", body_raw.strip())
        if len(wide_groups) >= 2 and all(len(re.sub(r"\s+", "", g)) >= 3 for g in wide_groups):
            rebuilt = " ".join(re.sub(r"\s+", "", g) for g in wide_groups)
        else:
            rebuilt = "".join(body_tokens)
            rebuilt = re.sub(r"([a-z])([A-Z])", r"\1 \2", rebuilt)
        res = _split_glued_heading_words(f"{pref}{rebuilt}".strip())
        return res

    # Also repair known split-syllable heading words (e.g. "Intr odu cti o n", "Definiti ons", "Inter face")
    # ONLY when glued form matches an explicit heading dictionary word!
    glued_check = re.sub(r"[^a-z]", "", body.lower())
    known_headings = {
        "introduction": "Introduction",
        "purpose": "Purpose",
        "scope": "Scope",
        "definitions": "Definitions",
        "references": "References",
        "overview": "Overview",
        "description": "Description",
        "technicalissues": "Technical Issues",
        "interfacerequirement": "Interface Requirement",
        "interfacerequirements": "Interface Requirements",
        "functionalrequirements": "Functional Requirements",
        "nonfunctionalrequirements": "Non-Functional Requirements",
        "performancerequirements": "Performance Requirements",
        "generalconstraints": "General Constraints",
        "overalldescription": "Overall Description",
        "productperspective": "Product Perspective",
        "productfunctions": "Product Functions",
        "usercharacteristics": "User Characteristics",
        "usercharaceristics": "User Characteristics",
        "principleactors": "Principle Actors",
        "specificrequirements": "Specific Requirements",
        "softwareinterface": "Software Interface",
        "hardwareinterface": "Hardware Interface",
        "communicationinterfaces": "Communication Interfaces",
    }
    if glued_check in known_headings and len(body_tokens) >= 2 and single_letter_tokens + common_hits <= len(body_tokens):
        # Verify the tokens aren't already valid spaced multi-word English heading (like "Technical Issues")
        if not all(t in {"technical", "issues", "interface", "requirement", "requirements", "functional", "non", "performance", "general", "constraints", "overall", "description", "product", "perspective", "functions", "user", "characteristics", "principle", "actors", "specific", "software", "hardware", "communication", "interfaces"} for t in stripped_toks):
            colon = ":" if body.endswith(":") else ""
            return f"{pref}{known_headings[glued_check]}{colon}".strip()

    return s


def _split_glued_heading_words(text: str) -> str:
    """Splits accidentally glued common SRS heading words like 'InterfaceRequirement' -> 'Interface Requirement'."""
    known_splits = [
        ("technicalissues", "Technical Issues"),
        ("interfacerequirement", "Interface Requirement"),
        ("interfacerequirements", "Interface Requirements"),
        ("functionalrequirements", "Functional Requirements"),
        ("nonfunctionalrequirements", "Non-Functional Requirements"),
        ("non-functionalrequirements", "Non-Functional Requirements"),
        ("performancerequirements", "Performance Requirements"),
        ("softwareinterface", "Software Interface"),
        ("hardwareinterface", "Hardware Interface"),
        ("communicationinterfaces", "Communication Interfaces"),
        ("overalldescription", "Overall Description"),
        ("generalconstraints", "General Constraints"),
        ("productperspective", "Product Perspective"),
        ("productfunctions", "Product Functions"),
        ("usercharacteristics", "User Characteristics"),
        ("principleactors", "Principle Actors"),
        ("specificrequirements", "Specific Requirements"),
    ]
    low = text.lower().strip()
    m = re.match(r"^(\d+(?:\.\d+)*\.?)\s*(.+)$", text.strip())
    pref, body = (m.group(1) + " ", m.group(2)) if m else ("", text.strip())
    body_low = re.sub(r"[\s]+", "", body).rstrip(":").lower()
    colon = ":" if body.endswith(":") else ""
    for k, repl in known_splits:
        if body_low == k:
            return f"{pref}{repl}{colon}".strip()
    return text


def classify_section_role(section_title: str) -> str:
    """Classifies a section title into a structural semantic role."""
    low = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", section_title or "").strip().lower()
    full_low = (section_title or "").strip().lower()
    if not low:
        return "general"
    # 1. Explicit non-requirement meta sections (TOC, Definitions, Glossary, Conventions, References, Assumptions, Revision History)
    if any(k in low for k in NON_REQUIREMENT_META_KEYWORDS):
        return "non_requirement_meta"
    if re.match(r"^appendix\b", low) and "requirement" not in low:
        return "non_requirement_meta"
    # 2. Direct constraint / external interface / operating environment sections
    if any(k in full_low for k in CONSTRAINT_OR_INTERFACE_KEYWORDS):
        return "constraint_or_interface"
    # 3. Direct requirement-bearing sections (Specific Requirements, Functional/NFR, System Features, etc.)
    if any(k in full_low for k in REQUIREMENT_BEARING_KEYWORDS):
        return "requirement_bearing"
    # 4. Contextual introductory sections (Introduction, Purpose, Scope, Overview, Audience, Background, User Classes)
    if any(re.search(r"\b" + re.escape(k) + r"\b", low) for k in CONTEXTUAL_INTRO_KEYWORDS):
        return "contextual_intro"
    return "general"


def _resolve_section_role(
    section_stack: List[Tuple[int, str]],
    title_clean: str,
    role_stack: Optional[List[Tuple[int, str]]] = None,
) -> str:
    """
    Determines effective section role using the heading's own meaning combined
    with ancestor section inheritance (e.g. '3.1.1 Registration' inherits from
    '3. Functional Requirements', '5.8.1 Cultural Considerations' inherits from
    '5. Non-Functional Requirements', while '2.5 General Constraints' overrides
    parent '2. Overall Description').
    """
    direct = classify_section_role(title_clean)
    if direct != "general":
        return direct
    if role_stack:
        for _lvl, p_role in reversed(role_stack[:-1] if len(role_stack) > 1 else role_stack):
            if p_role in ("non_requirement_meta", "contextual_intro", "constraint_or_interface", "requirement_bearing"):
                return p_role
    # Fallback numeric hierarchy heuristic (3.x/4.x/5.x/6.x subsections under standard IEEE SRS)
    full_low = (title_clean or "").strip().lower()
    if re.match(r"^(?:3|4|5|6)\.\d+(?:\.\d+)*", full_low):
        return "requirement_bearing"
    if re.match(r"^(?:1|2)\.\d+(?:\.\d+)*", full_low):
        return "contextual_intro"
    return "general"


# ---------------------------------------------------------------------------
# Heading Detection
# ---------------------------------------------------------------------------

def detect_heading(line: str, is_markdown: bool = False) -> Optional[Tuple[int, str]]:
    """
    Detects whether a cleaned line is a section heading.
    Returns (heading_level, clean_title) or None.
    """
    s = line.strip()
    if not s or len(s) > 110:
        return None
    if TOC_LINE_RE.search(s):
        return None

    # Never confuse explicit requirement ID lines (REQ-01, FR-01., IR-01, DR-01, SR-01, F4.01, T1, OSR-001) as headings
    if REQ_ID_START_RE.match(s) and len(s) > 25:
        return None
    if re.match(r"^(?:REQ|FR|NFR|SYS|OSR|IR|DR|SR|CR|BR|PR|UI|TR)[-_ ]?\d*", s, re.I) and re.search(r"[-_]\d", s):
        return None

    # 1. Markdown ATX headings: # Title, ## 1.1 Purpose ##
    if s.startswith("#"):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", s)
        if m:
            level = len(m.group(1))
            title = re.sub(r"\s*<a\s+name=[^>]*>.*?</a>\s*", "", m.group(2), flags=re.I).strip()
            title = title.strip(" :*")
            if title:
                return level, title

    # Strip bold markdown wrapper for plain heading tests e.g. **3.1 Registration**
    plain = re.sub(r"^\*\*(.+?)\*\*$", r"\1", s).strip()

    # Do not treat bullet items as headings unless explicitly numbered sub-sections
    if plain.startswith(("•", "◦", "-", "*")):
        return None

    # 2. Multi-level numeric sections (including trailing dot e.g. "3.1.1. Job Seeker Registration", "6.4 Appendix A: Analysis Models"):
    m_num = re.match(r"^(\d+(?:\.\d+)+)\.?\s+([A-Z][A-Za-z0-9\s/&,\-\(\)'–—:.]+?)\s*:?\s*$", plain)
    if m_num:
        sec_num = m_num.group(1).rstrip(".")
        sec_body = m_num.group(2).strip(" :")
        words = sec_body.split()
        if (
            len(words) <= 12
            and not sec_body.endswith(".")
            and not re.search(r"\b(shall|shall not|must|must not|are detailed|will be|should be|is a|if the|can view)\b", sec_body, re.I)
        ):
            level = min(5, sec_num.count(".") + 1)
            return level, f"{sec_num} {sec_body}"

    # Also allow ALL-CAPS or short TitleCase numbered headings like "1.1. Scope of the document"
    m_num2 = re.match(r"^(\d+(?:\.\d+)+)\.?\s+([A-Za-z][A-Za-z0-9\s/&,\-\(\)]{1,75})\s*:?\s*$", plain)
    if m_num2:
        sec_num = m_num2.group(1).rstrip(".")
        sec_body = m_num2.group(2).strip(" :")
        words = sec_body.split()
        if (
            len(words) <= 9
            and not sec_body.endswith(".")
            and not re.search(r"\b(shall|must|can|should|will|is|are|was|were|contains|displays)\b", sec_body, re.I)
        ):
            level = min(5, sec_num.count(".") + 1)
            return level, f"{sec_num} {sec_body}"

    # 3. Top-level numbered heading: "1. Introduction", "3. Specific Requirements:", "4. Interface Requirement:"
    m_top = re.match(r"^(\d{1,2}|[A-Z])\.\s*([A-Z][A-Za-z0-9\s/&,\-\(\)]{2,70})\s*:?\s*$", plain)
    if m_top:
        num, body = m_top.group(1), m_top.group(2).strip(" :")
        words = body.split()
        # Distinguish "1. Login Page" list items from actual top-level sections unless body is a known heading or ends with ':' or ALL CAPS or Title Case >=2 words
        if (
            not body.endswith(".")
            and not re.match(r"^\d+\)\.", plain)
            and len(words) <= 7
            and (
                plain.endswith(":")
                or body.isupper()
                or all(w[0].isupper() or w.lower() in {"and", "or", "of", "the", "for", "to", "in", "on", "with", "if"} for w in words if w and w[0].isalpha())
            )
            and not re.search(r"\b(shall|must|should|will|can|is required|displays|combining|splitting|modif)\b", body, re.I)
            and len(num) <= 2
        ):
            # Guard against UI list items like "1). Login Page" (already blocked) or "1.Operating System:Windows7..."
            if ":" not in body:
                return 1, f"{num}. {body}"

    # 4. Unnumbered structural headings ending in ':' or well-known SRS subheadings
    m_sub = re.match(
        r"^([A-Z][A-Za-z0-9\s/&\(\)]{2,50})\s*:?\s*$",
        plain,
    )
    if m_sub:
        body = m_sub.group(1).strip(" :")
        body_low = body.lower()
        words = body.split()
        # Note: block glossary items ("GUI - ...", "GUI-...") via excluded '-' in character class above (allow only known hyphenated heading)
        is_known = any(
            body_low == k or body_low.startswith(k)
            for k in (
                "interface requirement",
                "user interface",
                "software interface",
                "hardware interface",
                "communication interface",
                "communications interface",
                "functional requirements",
                "non-functional requirements",
                "performance requirements",
                "security requirements",
                "table of contents",
                "revision history",
                "document approval",
                "context analysis diagram",
                "e-r diagram",
                "abbreviations",
                "list of",
                "front end details",
                "functional validations",
                "technical requirements",
                "description of the modules",
            )
        )
        if is_known and len(words) <= 6 and not body.endswith("."):
            return 2, body

    # Also allow "Context Analysis Diagram(CAD)" / "E-R Diagram" / "Non-Functional Requirements" with hyphens/parens
    if re.match(r"^(?:Non[\-\s]?Functional Requirements|E-R DIAGRAM|CONTEXT ANALYSIS DIAGRAM(?:\(CAD\))?)$", plain.rstrip(":"), re.I):
        return 2, plain.rstrip(":")

    return None


# ---------------------------------------------------------------------------
# Multi-Line PDF Fragment Stitching & Header/Footer Cleanup
# ---------------------------------------------------------------------------

def _repair_pdf_page_lines(raw_text: str) -> List[str]:
    """
    Normalizes lines from a single PDF page and repairs split/spaced-out
    headings such as:
        '1  .1 \\n P  u  r  p  o  s  e:'  -> '1.1 Purpose:'
        '1.5 O \\n v e r v i ew:'       -> '1.5 Overview:'
        '4  .  Inter \\n f ace \\n Re \\n q u i re \\n m \\n e n t:' -> '4. Interface Requirement:'
    """
    norm = normalize_text(raw_text)
    raw_lines = norm.splitlines()

    # First pass: keep non-empty lines alongside whether blank line preceded them
    compact: List[Tuple[str, bool]] = []
    saw_blank = False
    for ln in raw_lines:
        stripped = ln.strip()
        if not stripped:
            saw_blank = True
            continue
        compact.append((stripped, saw_blank))
        saw_blank = False

    stitched: List[str] = []
    i = 0
    while i < len(compact):
        cur, cur_after_blank = compact[i]
        cur_clean = re.sub(r"\s+", " ", cur).strip()

        # Stitch standalone bullet glyphs (e.g. "•\nThe system SHALL ...") common in Word-exported PDFs
        if cur_clean in ("•", "◦", "-", "*", "▪", "▫") and i + 1 < len(compact):
            nxt_only = re.sub(r"\s+", " ", compact[i + 1][0]).strip()
            if nxt_only:
                stitched.append(f"{cur_clean} {nxt_only}")
                i += 2
                continue

        # Case A: Partial numbered heading like "1 .1" or "1 .2 S" or "1.5 O" or "1. Intr" or "4 . Inter"
        # followed by short word/letter fragments ending at ':' or continuing spaced word
        is_partial_num_hdr = bool(
            re.match(r"^\d+(?:\s*\.\s*\d*)?\s*\.?\s*[A-Za-z]{1,6}(?:\s+[A-Za-z]{1,6})*\s*$", cur_clean)
        )
        is_just_sec_num = bool(re.match(r"^\d+(?:\s*\.\s*\d+)*\.?$", cur_clean))
        if is_just_sec_num and i + 1 < len(compact):
            nxt_only = re.sub(r"\s+", " ", compact[i + 1][0]).strip()
            if (
                nxt_only
                and not TOC_LINE_RE.search(nxt_only)
                and not REQ_ID_START_RE.match(nxt_only)
                and 3 <= len(nxt_only) <= 85
                and nxt_only[0].isupper()
                and not nxt_only.endswith(".")
                and not re.search(r"\b(?:shall|must|should|will|is\s+required)\b", nxt_only, re.I)
                and sum(1 for w in nxt_only.split() if len(w) == 1 and w.isalpha()) < 2
            ):
                sec_prefix = cur_clean.rstrip(".") if "." in cur_clean[:-1] else cur_clean
                stitched.append(f"{sec_prefix} {nxt_only}".strip())
                i += 2
                continue

        if (is_partial_num_hdr or is_just_sec_num) and i + 1 < len(compact):
            buf_parts = [cur]
            j = i + 1
            while j < len(compact) and j - i <= 7:
                nxt, _ = compact[j]
                nxt_clean = re.sub(r"\s+", " ", nxt).strip()
                # Stop if next line looks like a real sentence or another section/ID
                if len(nxt_clean) > 35:
                    break
                if re.match(r"^\d+(?:\s*\.\s*\d+)+\s+[A-Za-z]{2,}", nxt_clean):
                    break
                if re.match(r"^\d+(?:\s*\.\s*\d+)*\.?\s*$", nxt_clean):
                    break
                if REQ_ID_START_RE.match(nxt_clean):
                    break
                # Continue collecting if short fragment (<25 chars) and doesn't look like normal multi-word clause
                nxt_words = nxt_clean.split()
                short_frac = sum(1 for w in nxt_words if len(w.strip(":")) <= 3) / max(1, len(nxt_words))
                looks_like_word_frag = (
                    short_frac >= 0.5
                    or nxt_clean.endswith(":")
                    or (len(nxt_clean) <= 15 and not nxt_clean.endswith("."))
                )
                if not looks_like_word_frag:
                    break
                buf_parts.append(nxt)
                j += 1
                if nxt_clean.endswith(":") or nxt_clean.endswith("?"):
                    break
                # Stop cleanly if the stitched word is a complete heading word
                test_join = _stitch_heading_fragments(buf_parts).lower().rstrip(":")
                if test_join in {
                    "1. introduction",
                    "1.1 purpose",
                    "1.2 scope",
                    "1.3 definitions",
                    "1.5 overview",
                    "3.4 technical issues",
                    "4. interface requirement",
                    "interface requirement",
                }:
                    break

            if j > i + 1:
                merged = _stitch_heading_fragments(buf_parts)
                stitched.append(merged)
                i = j
                continue

        # Normal single line repair (spaced letters inside one line like "3.4 T  e  c  h  n  i c  a  l  I s  s  u  e  s:")
        repaired = _collapse_spaced_letters(cur)
        stitched.append(repaired)
        i += 1

    return stitched


def _stitch_heading_fragments(parts: List[str]) -> str:
    """Stitches broken word fragments across lines into a clean heading."""
    cleaned_parts = []
    for p in parts:
        c = _collapse_spaced_letters(p)
        cleaned_parts.append(c)

    if not cleaned_parts:
        return ""
    result = cleaned_parts[0]
    for nxt in cleaned_parts[1:]:
        nxt_s = nxt.strip()
        if not nxt_s:
            continue
        if re.match(r"^\d+(?:\.\d+)*\.?$", result.strip()):
            result = result.strip() + " " + nxt_s
        elif re.match(r"^[A-Z]$", result.strip()[-1:]) and nxt_s[0].islower():
            result = result.rstrip() + nxt_s
        elif nxt_s[0].islower() and len(result.split()[-1]) <= 6 and not result.endswith("."):
            result = result.rstrip() + nxt_s
        else:
            result = result.rstrip() + " " + nxt_s

    result = re.sub(r"\b(\d+)\s*\.\s*(\d+)", r"\1.\2", result)
    result = re.sub(r"^(\d+)\s+\.", r"\1.", result)
    result = re.sub(r"\s+", " ", result).strip()
    # Re-run known heading normalization on the fully stitched heading string!
    result = _collapse_spaced_letters(result)
    result = _split_glued_heading_words(result)
    return result


def _strip_repeating_headers_footers(pages_lines: List[List[str]]) -> List[List[str]]:
    """
    Removes repeating header/footer boilerplate lines across pages (e.g.
    running project titles, dates, document codes, and standalone page numbers).
    """
    n_pages = len(pages_lines)
    if n_pages < 2:
        return pages_lines

    def template_sig(line: str) -> str:
        s = re.sub(r"\s+", " ", line.strip()).lower()
        s = re.sub(r"\d+", "#", s)
        return s

    margin_counts: Counter = Counter()
    for plines in pages_lines:
        if not plines:
            continue
        edge_idxs = set(range(min(3, len(plines)))) | set(range(max(0, len(plines) - 3), len(plines)))
        seen_on_page = set()
        for idx in edge_idxs:
            sig = template_sig(plines[idx])
            if sig and len(sig) <= 95 and sig not in seen_on_page:
                # Never strip genuine numbered requirements or headings
                if not REQ_ID_START_RE.match(plines[idx]) and not re.search(r"\bshall\b", plines[idx], re.I):
                    seen_on_page.add(sig)
                    margin_counts[sig] += 1

    threshold = max(3, int(n_pages * 0.25)) if n_pages >= 4 else n_pages
    repeating_sigs = {sig for sig, cnt in margin_counts.items() if cnt >= threshold}

    cleaned_pages: List[List[str]] = []
    for plines in pages_lines:
        kept: List[str] = []
        total = len(plines)
        for idx, line in enumerate(plines):
            is_edge = idx < 4 or idx >= total - 4
            if is_edge:
                if STANDALONE_PAGE_NUM_RE.match(line):
                    continue
                if template_sig(line) in repeating_sigs:
                    continue
            # Also skip "Page X of Y" or "Page X" anywhere in edge area
            if is_edge and re.match(r"^(?:page\s*\d+(?:\s*of\s*\d+)?|deliverable\s+[a-z0-9.]+.*)$", line.strip(), re.I):
                continue
            kept.append(line)
        cleaned_pages.append(kept)
    return cleaned_pages


# ---------------------------------------------------------------------------
# Fast Connected-Component PDF Table Extractor (No Duplicate Prose Extraction)
# ---------------------------------------------------------------------------

def _cluster_coords(vals: List[float], tol: float = 3.5) -> List[float]:
    if not vals:
        return []
    vals = sorted(vals)
    groups: List[List[float]] = []
    for v in vals:
        if not groups or v - groups[-1][-1] > tol:
            groups.append([v])
        else:
            groups[-1].append(v)
    return [sum(g) / len(g) for g in groups]


def _extract_pdf_tables_fast(page: Any) -> List[Dict[str, Any]]:
    """
    Fast orthogonal grid table extractor using PyMuPDF vector drawings + words.
    Separates multiple tables per page via bounding-box clustering, avoids O(N^3)
    hangs on complex diagrams, and filters out non-table flowcharts/ER diagrams
    by checking cell density.
    """
    pw, ph = page.rect.width, page.rect.height
    drawings = page.get_drawings()
    if len(drawings) < 4 or len(drawings) > 1200:
        return []

    raw_rects: List[Tuple[float, float, float, float, List[Tuple[float, float, float]], List[Tuple[float, float, float]]]] = []
    all_h: List[Tuple[float, float, float]] = []
    all_v: List[Tuple[float, float, float]] = []

    for d in drawings:
        r = d["rect"]
        if r.width >= pw * 0.90 and r.height >= ph * 0.90:
            continue
        for item in d["items"]:
            kind = item[0]
            if kind == "l":
                p1, p2 = item[1], item[2]
                if abs(p1.y - p2.y) <= 2.2 and abs(p1.x - p2.x) >= 22.0:
                    all_h.append((round((p1.y + p2.y) / 2.0, 1), min(p1.x, p2.x), max(p1.x, p2.x)))
                elif abs(p1.x - p2.x) <= 2.2 and abs(p1.y - p2.y) >= 10.0:
                    all_v.append((round((p1.x + p2.x) / 2.0, 1), min(p1.y, p2.y), max(p1.y, p2.y)))
            elif kind == "re":
                rr = item[1]
                if rr.width >= pw * 0.90 and rr.height >= ph * 0.90:
                    continue
                if rr.width >= 18.0 and rr.height >= 7.0:
                    all_h.append((round(rr.y0, 1), rr.x0, rr.x1))
                    all_h.append((round(rr.y1, 1), rr.x0, rr.x1))
                    all_v.append((round(rr.x0, 1), rr.y0, rr.y1))
                    all_v.append((round(rr.x1, 1), rr.y0, rr.y1))

    if len(all_h) < 3 or len(all_v) < 3:
        return []

    # Build bounding segments for connected-component clustering so multiple tables on one page stay separate
    segs: List[Tuple[float, float, float, float, bool, Tuple[float, float, float]]] = []
    for y, x0, x1 in all_h:
        segs.append((x0, y, x1, y, True, (y, x0, x1)))
    for x, y0, y1 in all_v:
        segs.append((x, y0, x, y1, False, (x, y0, y1)))

    n = len(segs)
    if n > 800:
        return []
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    tol = 5.0
    for i in range(n):
        ax0, ay0, ax1, ay1, _, _ = segs[i]
        for j in range(i + 1, n):
            bx0, by0, bx1, by1, _, _ = segs[j]
            if ax1 + tol >= bx0 and bx1 + tol >= ax0 and ay1 + tol >= by0 and by1 + tol >= ay0:
                union(i, j)

    clusters: Dict[int, List[int]] = {}
    for i in range(n):
        clusters.setdefault(find(i), []).append(i)

    words = page.get_text("words")
    tables: List[Dict[str, Any]] = []

    for idxs in clusters.values():
        h_list = [segs[k][5] for k in idxs if segs[k][4]]
        v_list = [segs[k][5] for k in idxs if not segs[k][4]]
        if len(h_list) < 3 or len(v_list) < 3:
            continue

        xs = _cluster_coords([v[0] for v in v_list], tol=3.5)
        ys = _cluster_coords([h[0] for h in h_list], tol=3.5)
        if len(xs) < 3 or len(ys) < 3:
            continue

        # Must span a meaningful table width/height
        if (xs[-1] - xs[0]) < 100 or (ys[-1] - ys[0]) < 24:
            continue
        # Guard against overly dense false grids on vector illustrations
        if (len(xs) - 1) * (len(ys) - 1) > 400:
            continue

        table_bbox = (xs[0], ys[0], xs[-1], ys[-1])
        table_words = [
            w for w in words
            if (w[0] + w[2]) / 2.0 >= table_bbox[0] - 2
            and (w[0] + w[2]) / 2.0 <= table_bbox[2] + 2
            and (w[1] + w[3]) / 2.0 >= table_bbox[1] - 2
            and (w[1] + w[3]) / 2.0 <= table_bbox[3] + 2
        ]
        if not table_words:
            continue

        rows: List[List[str]] = []
        non_empty_cells = 0
        total_cells = 0

        for r_i in range(len(ys) - 1):
            ry0, ry1 = ys[r_i], ys[r_i + 1]
            if ry1 - ry0 < 5.0:
                continue
            row_cells: List[str] = []
            for c_i in range(len(xs) - 1):
                cx0, cx1 = xs[c_i], xs[c_i + 1]
                if cx1 - cx0 < 8.0:
                    continue
                total_cells += 1
                c_words = [
                    w for w in table_words
                    if (w[0] + w[2]) / 2.0 >= cx0 - 2
                    and (w[0] + w[2]) / 2.0 <= cx1 + 2
                    and (w[1] + w[3]) / 2.0 >= ry0 - 2
                    and (w[1] + w[3]) / 2.0 <= ry1 + 2
                ]
                c_words.sort(key=lambda w: (round(w[1] / 4.0), w[0]))
                cell_txt = normalize_text(" ".join(w[4] for w in c_words)).strip()
                cell_txt = re.sub(r"\s+", " ", cell_txt)
                if cell_txt:
                    non_empty_cells += 1
                row_cells.append(cell_txt)
            if any(row_cells):
                rows.append(row_cells)

        # Reject sparse diagram clusters where isolated boxes sit on a shared axis
        if len(rows) < 2 or total_cells == 0:
            continue
        density = non_empty_cells / total_cells
        if density < 0.30:
            continue

        tables.append({
            "bbox": table_bbox,
            "y0": table_bbox[1],
            "rows": rows,
        })

    tables.sort(key=lambda t: t["y0"])
    return tables


def _clean_table_cell(raw_cell: Any) -> str:
    """Normalizes a PDF table cell while preserving internal sub-bullets clearly."""
    if raw_cell is None:
        return ""
    txt = normalize_text(str(raw_cell))
    if not txt.strip():
        return ""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in txt.splitlines() if ln.strip()]
    if not lines:
        return ""
    rebuilt: List[str] = []
    for ln in lines:
        if ln.startswith(("•", "◦", "-", "*")):
            rebuilt.append(ln)
        elif rebuilt and not rebuilt[-1].endswith((":", ".", ";")):
            rebuilt[-1] = f"{rebuilt[-1]} {ln}"
        else:
            rebuilt.append(ln)
    return " ".join(rebuilt).strip()


def _compact_table_rows(rows: List[List[str]]) -> List[List[str]]:
    """
    Removes completely blank spacer columns and realigns Word merged-column PDF tables
    (e.g. ['', 'ID', '', '', 'Requirement', ''] + ['FR-01.', None, None, 'The system SHALL...', None, None]).
    """
    if not rows:
        return rows
    max_cols = max(len(r) for r in rows)
    padded = [r + [""] * (max_cols - len(r)) for r in rows]

    # 1. Drop columns empty across every single row
    active_cols = [c for c in range(max_cols) if any(r[c].strip() for r in padded)]
    if not active_cols:
        return []
    slim = [[r[c].strip() for c in active_cols] for r in padded]

    # 2. If Word shifted/merged columns leave empty gaps on header & rows with same non-empty count <= non-empty header count
    if len(slim[0]) >= 3:
        hdr_nonempty = [c for c in slim[0] if c]
        if 2 <= len(hdr_nonempty) < len(slim[0]):
            if all(len([c for c in r if c]) <= len(hdr_nonempty) for r in slim[1:]):
                compacted: List[List[str]] = []
                target_w = len(hdr_nonempty)
                for r in slim:
                    vals = [c for c in r if c]
                    while len(vals) < target_w:
                        vals.append("")
                    compacted.append(vals[:target_w])
                return compacted
    return slim


def _extract_pdf_tables_with_fallback(page: Any) -> List[Dict[str, Any]]:
    """
    Multi-strategy PDF table extractor:
    1. Fast orthogonal grid detector (closed ruled boxes).
    2. Conditional PyMuPDF find_tables() fallback for shaded/borderless Word tables.
    """
    tables = _extract_pdf_tables_fast(page)
    if tables:
        cleaned = []
        for t in tables:
            crows = _compact_table_rows(t["rows"])
            if len(crows) >= 2:
                cleaned.append({"bbox": t["bbox"], "y0": t["y0"], "rows": crows})
        if cleaned:
            return cleaned

    if hasattr(page, "find_tables"):
        raw_txt = page.get_text("text") or ""
        n_draw = len(page.get_drawings())
        if len(raw_txt.strip()) >= 220 and (4 <= n_draw <= 450 or re.search(r"\b(?:FR|NFR|IR|DR|SR|REQ)[-_]?\d+\b", raw_txt)):
            try:
                found = page.find_tables()
                out: List[Dict[str, Any]] = []
                for ft in getattr(found, "tables", []):
                    raw_rows = ft.extract() or []
                    cleaned_rows = [[_clean_table_cell(c) for c in row] for row in raw_rows if any(c and str(c).strip() for c in row)]
                    cleaned_rows = _compact_table_rows(cleaned_rows)
                    is_single_tagged_row = (
                        len(cleaned_rows) == 1
                        and len(cleaned_rows[0]) >= 2
                        and bool(REQ_ID_START_RE.match(cleaned_rows[0][0].strip()))
                    )
                    if (len(cleaned_rows) >= 2 or is_single_tagged_row) and len(cleaned_rows[0]) >= 2:
                        bbox = tuple(ft.bbox)
                        out.append({"bbox": bbox, "y0": float(bbox[1]), "rows": cleaned_rows})
                if out:
                    out.sort(key=lambda t: t["y0"])
                    return out
            except Exception as exc:
                logger.debug("PyMuPDF find_tables fallback skipped on page: %s", exc)
    return []


def _try_ocr_page_text(page: Any) -> Tuple[str, str]:
    """
    Graceful OCR fallback for image-only / scanned PDF pages.
    Returns (extracted_text, status) where status is 'applied' or 'unavailable_graceful'.
    """
    try:
        import pytesseract
        from PIL import Image
        import io as _io

        pix = page.get_pixmap(dpi=200)
        img = Image.open(_io.BytesIO(pix.tobytes("png")))
        txt = normalize_text(pytesseract.image_to_string(img) or "").strip()
        if txt:
            return txt, "applied"
        return "", "applied"
    except Exception:
        pass

    try:
        from rapidocr_onnxruntime import RapidOCR
        import numpy as np
        from PIL import Image
        import io as _io

        pix = page.get_pixmap(dpi=200)
        img = np.array(Image.open(_io.BytesIO(pix.tobytes("png"))))
        ocr = RapidOCR()
        result, _ = ocr(img)
        if result:
            txt = normalize_text("\n".join(str(item[1]) for item in result if len(item) > 1)).strip()
            return txt, "applied"
    except Exception:
        pass

    return "", "unavailable_graceful"


def _is_metadata_table(rows: List[List[str]]) -> bool:
    """Identifies Revision History, Approval Sign-off, Cover Page, or Deliverable Info tables."""
    if not rows:
        return False
    first_row = {c.strip().lower() for c in rows[0] if c.strip()}
    # Key-value cover tables (like Project/Delivery Date/Work Package or ONEM2M technical specification cover)
    all_cells_low = {c.strip().lower() for r in rows[:6] for c in r if c.strip()}
    meta_cell_keys = {
        "delivery date", "work package", "dissemination level", "lead partner",
        "technical specification", "document number", "document title",
        "version date", "onem2m", "software requirements specification",
        "prepared for", "document information",
    }
    if len(all_cells_low & meta_cell_keys) >= 2:
        return True
    if "title" in all_cells_low and ("status" in all_cells_low or "reference" in all_cells_low or "version" in all_cells_low):
        return True
    for sig_set in METADATA_TABLE_HEADERS:
        if len(first_row & sig_set) >= 2:
            return True
    # Revision sign-off / dates only
    if "version" in first_row and ("author" in first_row or "date" in first_row or "comments" in first_row):
        return True
    return False


# ---------------------------------------------------------------------------
# Unified Document Parser
# ---------------------------------------------------------------------------

class DocumentParser:
    """
    Converts PDF, DOCX, Markdown, or plain text SRS documents into a structured
    ParsedDocument while preserving headings, lists, tables, and page numbers.
    """

    def parse_file(self, file_path: Path) -> ParsedDocument:
        ext = file_path.suffix.lower()
        if ext == ".pdf":
            return self._parse_pdf(file_path)
        elif ext == ".docx":
            return self._parse_docx(file_path)
        elif ext in (".md", ".markdown"):
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            return self.parse_text(text, title=file_path.stem, source_format="markdown")
        else:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            return self.parse_text(text, title=file_path.stem, source_format="text")

    def parse_text(
        self,
        text: str,
        title: str = "Software Requirements Specification",
        source_format: str = "text",
    ) -> ParsedDocument:
        """Parses raw text or Markdown (including pipe & HTML tables) into a ParsedDocument."""
        norm = normalize_text(text)
        is_md = source_format in ("markdown", "md") or bool(re.search(r"^#{1,6}\s+", norm, re.M))

        elements: List[DocumentElement] = []
        current_section = "General Requirements"
        section_stack: List[Tuple[int, str]] = []
        role_stack: List[Tuple[int, str]] = []
        current_role = "general"
        in_toc_block = False
        glossary: Dict[str, str] = {}
        toc_outline: List[str] = []

        lines = norm.splitlines()
        i = 0
        line_buf: List[str] = []
        buf_start_line = 1
        pending_lead_in: Optional[str] = None

        def flush_paragraph(end_idx: int) -> None:
            nonlocal line_buf, pending_lead_in
            if not line_buf:
                return
            joined = " ".join(x.strip() for x in line_buf if x.strip()).strip()
            line_buf = []
            if not joined:
                return
            if TOC_LINE_RE.search(joined):
                toc_outline.append(joined)
                return
            # Update pending lead-in if colon-ended lead-in
            if joined.endswith(":") and len(joined) < 260 and not REQ_ID_START_RE.match(joined):
                pending_lead_in = joined
                elements.append(
                    DocumentElement(
                        element_type="paragraph",
                        text=joined,
                        section=current_section,
                        section_path=_format_section_path(section_stack, current_section),
                        section_role=current_role,
                        line_number=buf_start_line,
                        is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                    )
                )
                return

            elements.append(
                DocumentElement(
                    element_type="paragraph",
                    text=joined,
                    section=current_section,
                    section_path=_format_section_path(section_stack, current_section),
                    section_role=current_role,
                    line_number=buf_start_line,
                    lead_in_context=pending_lead_in,
                    is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                )
            )
            if current_role == "non_requirement_meta" and "glossary" in current_section.lower() or "definition" in current_section.lower() or "abbreviation" in current_section.lower():
                _maybe_add_glossary_entry(joined, glossary)

        while i < len(lines):
            raw = lines[i]
            stripped = raw.strip()
            line_num = i + 1

            # Blank line closes current paragraph & clears dangling non-bullet lead-in
            if not stripped:
                flush_paragraph(line_num)
                i += 1
                continue

            # Skip standalone copyright / legal footer noise
            if _is_copyright_or_legal_line(stripped):
                flush_paragraph(line_num)
                i += 1
                continue

            # HTML table block (common in Markdown e.g. SMIRK)
            if stripped.lower().startswith("<table"):
                flush_paragraph(line_num)
                html_buf = [stripped]
                j = i + 1
                while j < len(lines) and "</table>" not in html_buf[-1].lower():
                    html_buf.append(lines[j])
                    j += 1
                rows = _parse_html_table("\n".join(html_buf))
                if rows and not _is_metadata_table(rows):
                    elements.append(
                        DocumentElement(
                            element_type="table",
                            text="\n".join(" | ".join(r) for r in rows),
                            section=current_section,
                            section_path=_format_section_path(section_stack, current_section),
                            section_role=current_role,
                            line_number=line_num,
                            table_headers=rows[0],
                            table_rows=rows[1:],
                            is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                        )
                    )
                i = j
                continue

            # Markdown pipe table detection
            if "|" in stripped and stripped.count("|") >= 2 and i + 1 < len(lines):
                nxt_s = lines[i + 1].strip()
                if re.match(r"^\|?[\s:\-]+\|[\s:\-|]+\|?$", nxt_s):
                    flush_paragraph(line_num)
                    tbl_lines = [stripped, nxt_s]
                    j = i + 2
                    while j < len(lines) and "|" in lines[j] and lines[j].strip():
                        tbl_lines.append(lines[j].strip())
                        j += 1
                    rows = _parse_markdown_table(tbl_lines)
                    if rows and not _is_metadata_table(rows):
                        elements.append(
                            DocumentElement(
                                element_type="table",
                                text="\n".join(" | ".join(r) for r in rows),
                                section=current_section,
                                section_path=_format_section_path(section_stack, current_section),
                                section_role=current_role,
                                line_number=line_num,
                                table_headers=rows[0],
                                table_rows=rows[1:],
                                is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                            )
                        )
                    i = j
                    continue

            # TOC line skip
            if TOC_LINE_RE.search(stripped):
                flush_paragraph(line_num)
                toc_outline.append(stripped)
                in_toc_block = True
                i += 1
                continue

            # Heading check (do NOT treat lines mid-sentence or with req IDs as headings)
            hdr = detect_heading(stripped, is_markdown=is_md)
            if hdr:
                flush_paragraph(line_num)
                lvl, title_clean = hdr
                # If we were inside TOC, exit TOC only when real heading appears without following bare page number
                nxt_nonempty = next((lines[k].strip() for k in range(i + 1, min(i + 4, len(lines))) if lines[k].strip()), "")
                if in_toc_block and STANDALONE_PAGE_NUM_RE.match(nxt_nonempty):
                    toc_outline.append(f"{title_clean} ... {nxt_nonempty}")
                    i += 2
                    continue
                in_toc_block = "table of contents" in title_clean.lower() or title_clean.lower() == "contents"
                while section_stack and section_stack[-1][0] >= lvl:
                    section_stack.pop()
                while role_stack and role_stack[-1][0] >= lvl:
                    role_stack.pop()
                section_stack.append((lvl, title_clean))
                current_section = title_clean
                current_role = _resolve_section_role(section_stack, title_clean, role_stack + [(lvl, classify_section_role(title_clean))])
                role_stack.append((lvl, current_role))
                pending_lead_in = None
                elements.append(
                    DocumentElement(
                        element_type="heading",
                        text=title_clean,
                        section=current_section,
                        section_path=_format_section_path(section_stack, current_section),
                        section_role=current_role,
                        line_number=line_num,
                        is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                    )
                )
                i += 1
                continue

            if in_toc_block:
                if STANDALONE_PAGE_NUM_RE.match(stripped) or len(stripped) < 55:
                    i += 1
                    continue
                # Longer narrative means TOC ended
                in_toc_block = False

            # Glossary line capture
            if current_role == "non_requirement_meta" and any(
                k in current_section.lower() for k in ("definition", "glossary", "acronym", "abbreviation")
            ):
                _maybe_add_glossary_entry(stripped, glossary)

            # Bullet or numbered list item OR explicit requirement ID start
            is_bullet = bool(re.match(r"^(?:[\-•◦\*]|(?:\(?\d{1,2}\)|[ivxIVX]{1,4}\)|\([a-zA-Z]\)|[a-zA-Z]\))(?:\s|\.)?)\s+\S", stripped))
            is_numbered_paren = bool(re.match(r"^(?:\(\s*[ivx]+\s*\)|\d+\s*\)\.?)\s*\S", stripped, re.I))
            is_req_tag = bool(REQ_ID_START_RE.match(stripped))

            if is_bullet or is_numbered_paren or is_req_tag:
                flush_paragraph(line_num)
                # Accumulate wrapped continuation lines belonging to this list/req item
                item_lines = [stripped]
                j = i + 1
                while j < len(lines):
                    nxt_raw = lines[j]
                    nxt = nxt_raw.strip()
                    if not nxt:
                        break
                    if detect_heading(nxt, is_markdown=is_md):
                        break
                    if re.match(r"^(?:[\-•◦\*]|(?:\(?\d{1,2}\)|[ivxIVX]{1,4}\)|\([a-zA-Z]\))(?:\s|\.)?)\s+\S", nxt):
                        break
                    if re.match(r"^(?:\(\s*[ivx]+\s*\)|\d+\s*\)\.?)\s*\S", nxt, re.I):
                        break
                    if REQ_ID_START_RE.match(nxt):
                        break
                    if TOC_LINE_RE.search(nxt) or nxt.lower().startswith("<table"):
                        break
                    # Stop if previous line ended with sentence boundary AND current looks like narrative break (e.g. "Rationale:") or new independent obligation
                    if nxt.lower().startswith(("rationale:", "note:", "example:")) or _stops_list_continuation(item_lines[-1], nxt):
                        break
                    item_lines.append(nxt)
                    j += 1

                item_text = re.sub(r"\s+", " ", " ".join(item_lines)).strip()
                # Check if this item ends with ':' and is followed by child bullets!
                child_bullets: List[str] = []
                if item_text.endswith(":") and j < len(lines):
                    k = j
                    # Skip at most 1 blank line before sub-bullets
                    if k < len(lines) and not lines[k].strip():
                        k += 1
                    while k < len(lines):
                        c_line = lines[k].strip()
                        if not c_line:
                            break
                        if re.match(r"^[•◦\-\*]\s+\S", c_line):
                            # Collect wrapped sub-bullet lines
                            sub_buf = [c_line]
                            k += 1
                            while k < len(lines):
                                sub_nxt = lines[k].strip()
                                if not sub_nxt or re.match(r"^[•◦\-\*]\s+\S", sub_nxt) or REQ_ID_START_RE.match(sub_nxt) or detect_heading(sub_nxt, is_markdown=is_md) or _stops_list_continuation(sub_buf[-1], sub_nxt) or (len(sub_buf[-1]) <= 60 and re.match(r"^(?:The\s+(?:system|platform|application|software)|All\s+(?:software|user|public|communications?))\s+(?:shall|must|should)\b", sub_nxt, re.I)):
                                    break
                                sub_buf.append(sub_nxt)
                                k += 1
                            child_bullets.append(re.sub(r"\s+", " ", " ".join(sub_buf)).strip())
                        else:
                            break
                    if child_bullets:
                        j = k

                elements.append(
                    DocumentElement(
                        element_type="list_item",
                        text=item_text,
                        section=current_section,
                        section_path=_format_section_path(section_stack, current_section),
                        section_role=current_role,
                        line_number=line_num,
                        lead_in_context=pending_lead_in,
                        bullet_children=child_bullets,
                        is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                    )
                )
                i = j
                continue

            # Regular prose continuation line
            if not line_buf:
                buf_start_line = line_num
            line_buf.append(stripped)
            i += 1

        flush_paragraph(len(lines))

        # Infer title & domain summary
        inferred_title = _infer_title(elements, fallback=title)
        domain_summary = _infer_domain_summary(elements, fallback_title=inferred_title)

        return _finalize_parsed_document(
            ParsedDocument(
                title=inferred_title,
                source_format=source_format,
                elements=elements,
                glossary=glossary,
                domain_summary=domain_summary,
                total_pages=1,
                toc_outline=toc_outline,
                full_text_by_page={1: norm},
            )
        )

    def _parse_pdf(self, file_path: Path) -> ParsedDocument:
        """
        Extracts layout-preserved content from a PDF:
        - Strips repeating headers/footers and page numbers.
        - Extracts tables structurally and excludes table bounding boxes from prose.
        - Repairs broken/spaced headings.
        - Preserves exact 1-based page numbers on every DocumentElement.
        """
        try:
            import fitz
            return self._parse_pdf_pymupdf(file_path, fitz)
        except ImportError:
            try:
                from pypdf import PdfReader
                return self._parse_pdf_pypdf(file_path, PdfReader)
            except ImportError:
                raise ImportError(
                    "PyMuPDF (fitz) or pypdf is required to read PDFs. Install with: pip install pypdf"
                )

    def _parse_pdf_pymupdf(self, file_path: Path, fitz_mod: Any) -> ParsedDocument:
        doc = fitz_mod.open(str(file_path))
        total_pages = len(doc)

        page_raw_items: List[List[Tuple[float, str, Any]]] = []  # per page: list of (y0, kind, payload)
        all_prose_lines_per_page: List[List[str]] = []
        full_text_by_page: Dict[int, str] = {}

        for p_idx, page in enumerate(doc):
            tables = _extract_pdf_tables_with_fallback(page)
            t_bboxes = [t["bbox"] for t in tables]

            # Extract non-table text lines via blocks so reading order is preserved cleanly
            page_items: List[Tuple[float, str, Any]] = []
            for t in tables:
                page_items.append((t["y0"], "table", t["rows"]))

            text_dict = page.get_text("dict", sort=True)
            prose_lines: List[str] = []
            line_records: List[Tuple[float, str]] = []

            for blk in text_dict.get("blocks", []):
                if blk.get("type", 0) != 0:
                    continue
                for ln in blk.get("lines", []):
                    bx0, by0, bx1, by1 = ln["bbox"]
                    cx, cy = (bx0 + bx1) / 2.0, (by0 + by1) / 2.0
                    # Exclude lines inside any extracted table bbox
                    inside_table = any(
                        cx >= tb[0] - 2 and cx <= tb[2] + 2 and cy >= tb[1] - 2 and cy <= tb[3] + 2
                        for tb in t_bboxes
                    )
                    if inside_table:
                        continue
                    txt = "".join(sp.get("text", "") for sp in ln.get("spans", []))
                    txt = normalize_text(txt).strip()
                    if not txt:
                        continue
                    prose_lines.append(txt)
                    line_records.append((by0, txt))

            page_img_count = len(page.get_images())
            all_prose_lines_per_page.append(prose_lines)
            page_raw_items.append((line_records, page_items, page_img_count))

        # Strip repeating headers/footers across pages
        cleaned_prose_per_page = _strip_repeating_headers_footers(all_prose_lines_per_page)

        # Now map cleaned lines per page alongside tables in vertical order
        elements: List[DocumentElement] = []
        current_section = "General Requirements"
        section_stack: List[Tuple[int, str]] = []
        role_stack: List[Tuple[int, str]] = []
        current_role = "general"
        in_toc_block = False
        glossary: Dict[str, str] = {}
        toc_outline: List[str] = []
        pending_lead_in: Optional[str] = None
        ocr_pages: List[int] = []
        ocr_statuses: List[str] = []

        for p_idx in range(total_pages):
            page_num = p_idx + 1
            line_records, table_items, page_img_count = page_raw_items[p_idx]
            kept_set = Counter(cleaned_prose_per_page[p_idx])

            # Filter line_records preserving multiplicity and vertical order, and repair PDF heading fragments
            kept_records: List[Tuple[float, str]] = []
            for y0, txt in line_records:
                if kept_set[txt] > 0:
                    kept_set[txt] -= 1
                    kept_records.append((y0, txt))

            # Graceful OCR check for scanned / image-heavy pages with minimal text (skip diagram-only appendices)
            joined_kept_chars = sum(len(t) for _, t in kept_records)
            if (
                joined_kept_chars < 35
                and not table_items
                and page_img_count > 0
                and not ("diagram" in current_section.lower() or "analysis model" in current_section.lower() or "appendix a" in current_section.lower())
            ):
                ocr_txt, o_status = _try_ocr_page_text(doc[p_idx])
                ocr_statuses.append(o_status)
                if ocr_txt:
                    ocr_pages.append(page_num)
                    for o_idx, o_ln in enumerate(ocr_txt.splitlines()):
                        if o_ln.strip():
                            kept_records.append((float(o_idx * 12), o_ln.strip()))

            # Group kept prose lines into bands separated by tables (by y0)
            t_positions = sorted(table_items, key=lambda x: x[0])
            bands: List[Tuple[str, Any]] = []
            tbl_idx = 0
            cur_band_lines: List[str] = []
            for y0, txt in kept_records:
                while tbl_idx < len(t_positions) and t_positions[tbl_idx][0] < y0:
                    if cur_band_lines:
                        bands.append(("prose", cur_band_lines))
                        cur_band_lines = []
                    bands.append(("table", t_positions[tbl_idx][2]))
                    tbl_idx += 1
                cur_band_lines.append(txt)
            if cur_band_lines:
                bands.append(("prose", cur_band_lines))
            while tbl_idx < len(t_positions):
                bands.append(("table", t_positions[tbl_idx][2]))
                tbl_idx += 1

            page_text_parts: List[str] = []

            for band_type, band_payload in bands:
                if band_type == "table":
                    rows: List[List[str]] = band_payload
                    table_txt = "\n".join(" | ".join(r) for r in rows)
                    page_text_parts.append(table_txt)
                    if _is_metadata_table(rows):
                        continue
                    if not in_toc_block:
                        prev_tbl = elements[-1] if (elements and elements[-1].element_type == "table" and elements[-1].table_headers) else None
                        same_cols = bool(prev_tbl and rows and len(rows[0]) == len(prev_tbl.table_headers))
                        if same_cols and prev_tbl is not None:
                            hdr_norm = [c.strip().lower() for c in prev_tbl.table_headers]
                            row0_norm = [c.strip().lower() for c in rows[0]]
                            is_repeated_hdr = (row0_norm == hdr_norm)
                            looks_like_new_hdr = any(
                                h in " ".join(rows[0]).lower()
                                for h in ("requirement id", "module name", "description", "category", "teleservice")
                            )
                            if is_repeated_hdr:
                                rows_clean = rows[1:]
                                if rows_clean:
                                    elements.append(
                                        DocumentElement(
                                            element_type="table",
                                            text="\n".join(" | ".join(r) for r in rows_clean),
                                            section=current_section,
                                            section_path=_format_section_path(section_stack, current_section),
                                            section_role=current_role,
                                            page=page_num,
                                            source_type="table",
                                            lead_in_context=pending_lead_in,
                                            table_headers=prev_tbl.table_headers,
                                            table_rows=rows_clean,
                                            is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                                        )
                                    )
                                continue
                            elif not looks_like_new_hdr:
                                # Mid-row cut (first row has empty ID cell) -> stitch text onto prev_tbl last row
                                remaining_rows = rows
                                if prev_tbl.table_rows and rows[0] and not rows[0][0].strip() and any(c.strip() for c in rows[0][1:]):
                                    last_row = prev_tbl.table_rows[-1]
                                    for ci in range(min(len(last_row), len(rows[0]))):
                                        if rows[0][ci].strip():
                                            last_row[ci] = (last_row[ci] + " " + rows[0][ci]).strip()
                                    remaining_rows = rows[1:]
                                if remaining_rows:
                                    elements.append(
                                        DocumentElement(
                                            element_type="table",
                                            text="\n".join(" | ".join(r) for r in remaining_rows),
                                            section=current_section,
                                            section_path=_format_section_path(section_stack, current_section),
                                            section_role=current_role,
                                            page=page_num,
                                            source_type="table",
                                            lead_in_context=pending_lead_in,
                                            table_headers=prev_tbl.table_headers,
                                            table_rows=remaining_rows,
                                            is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                                        )
                                    )
                                continue

                        elements.append(
                            DocumentElement(
                                element_type="table",
                                text=table_txt,
                                section=current_section,
                                section_path=_format_section_path(section_stack, current_section),
                                section_role=current_role,
                                page=page_num,
                                source_type="table",
                                lead_in_context=pending_lead_in,
                                table_headers=rows[0] if rows else [],
                                table_rows=rows[1:] if len(rows) > 1 else rows,
                                is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                            )
                        )
                    continue

                # Prose band: repair broken/spaced PDF headings first
                repaired_lines = _repair_pdf_page_lines("\n".join(band_payload))
                page_text_parts.append("\n".join(repaired_lines))

                # Convert this prose band into structured headings/lists/paragraphs while maintaining section state
                sub_doc_els, current_section, current_role, in_toc_block, pending_lead_in = _parse_lines_into_elements(
                    lines=repaired_lines,
                    page_num=page_num,
                    current_section=current_section,
                    section_stack=section_stack,
                    current_role=current_role,
                    in_toc_block=in_toc_block,
                    pending_lead_in=pending_lead_in,
                    glossary=glossary,
                    toc_outline=toc_outline,
                    role_stack=role_stack,
                )
                # Merge paragraph fragment if page wrapped cleanly without sentence end
                if (
                    sub_doc_els
                    and elements
                    and elements[-1].element_type == "paragraph"
                    and sub_doc_els[0].element_type == "paragraph"
                    and elements[-1].section == sub_doc_els[0].section
                    and not elements[-1].text.rstrip().endswith((".", "!", "?", ":"))
                    and not REQ_ID_START_RE.match(sub_doc_els[0].text)
                ):
                    elements[-1].text = f"{elements[-1].text} {sub_doc_els[0].text}".strip()
                    sub_doc_els = sub_doc_els[1:]
                elements.extend(sub_doc_els)

            full_text_by_page[page_num] = "\n".join(page_text_parts).strip()

        doc.close()

        inferred_title = _infer_title(elements, fallback=file_path.stem)
        domain_summary = _infer_domain_summary(elements, fallback_title=inferred_title)
        overall_ocr_status = (
            "applied"
            if ocr_pages
            else ("unavailable_graceful" if "unavailable_graceful" in ocr_statuses else "not_needed")
        )

        return _finalize_parsed_document(
            ParsedDocument(
                title=inferred_title,
                source_format="pdf",
                elements=elements,
                glossary=glossary,
                domain_summary=domain_summary,
                total_pages=total_pages,
                toc_outline=toc_outline,
                full_text_by_page=full_text_by_page,
                ocr_pages=ocr_pages,
                ocr_status=overall_ocr_status,
            )
        )

    def _parse_pdf_pypdf(self, file_path: Path, pdf_reader_cls: Any) -> ParsedDocument:
        reader = pdf_reader_cls(str(file_path))
        total_pages = len(reader.pages)
        pages_lines: List[List[str]] = []
        for pg in reader.pages:
            raw = normalize_text(pg.extract_text() or "")
            pages_lines.append([ln.strip() for ln in raw.splitlines() if ln.strip()])

        cleaned_pages = _strip_repeating_headers_footers(pages_lines)
        elements: List[DocumentElement] = []
        current_section = "General Requirements"
        section_stack: List[Tuple[int, str]] = []
        role_stack: List[Tuple[int, str]] = []
        current_role = "general"
        in_toc_block = False
        glossary: Dict[str, str] = {}
        toc_outline: List[str] = []
        pending_lead_in: Optional[str] = None
        full_text_by_page: Dict[int, str] = {}

        for p_idx, lines in enumerate(cleaned_pages):
            page_num = p_idx + 1
            repaired = _repair_pdf_page_lines("\n".join(lines))
            full_text_by_page[page_num] = "\n".join(repaired)
            sub_els, current_section, current_role, in_toc_block, pending_lead_in = _parse_lines_into_elements(
                lines=repaired,
                page_num=page_num,
                current_section=current_section,
                section_stack=section_stack,
                current_role=current_role,
                in_toc_block=in_toc_block,
                pending_lead_in=pending_lead_in,
                glossary=glossary,
                toc_outline=toc_outline,
                role_stack=role_stack,
            )
            elements.extend(sub_els)

        inferred_title = _infer_title(elements, fallback=file_path.stem)
        domain_summary = _infer_domain_summary(elements, fallback_title=inferred_title)

        return _finalize_parsed_document(
            ParsedDocument(
                title=inferred_title,
                source_format="pdf",
                elements=elements,
                glossary=glossary,
                domain_summary=domain_summary,
                total_pages=total_pages,
                toc_outline=toc_outline,
                full_text_by_page=full_text_by_page,
            )
        )

    def _parse_docx(self, file_path: Path) -> ParsedDocument:
        """
        Parses a DOCX file preserving headings, paragraphs, nested lists,
        and tables in their exact document order.
        """
        try:
            import docx
            from docx.oxml.table import CT_Tbl
            from docx.oxml.text.paragraph import CT_P
            from docx.table import Table
            from docx.text.paragraph import Paragraph

            doc = docx.Document(str(file_path))
            ordered_blocks: List[Tuple[str, Any, Optional[str], bool]] = []

            for child in doc.element.body.iterchildren():
                if isinstance(child, CT_P):
                    para = Paragraph(child, doc)
                    txt = normalize_text(para.text).strip()
                    if not txt:
                        continue
                    style_name = (para.style.name if para.style else "") or ""
                    pPr = child.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pPr")
                    is_list = bool(
                        pPr is not None
                        and pPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}numPr") is not None
                    ) or "list" in style_name.lower()
                    ordered_blocks.append(("p", txt, style_name, is_list))
                elif isinstance(child, CT_Tbl):
                    tbl = Table(child, doc)
                    rows = []
                    for row in tbl.rows:
                        r_cells = [normalize_text(" ".join(cell.text.splitlines())).strip() for cell in row.cells]
                        if any(r_cells):
                            rows.append(r_cells)
                    if rows:
                        ordered_blocks.append(("t", rows, None, False))
        except ImportError:
            ordered_blocks = _parse_docx_xml_fallback(file_path)

        elements: List[DocumentElement] = []
        current_section = "General Requirements"
        section_stack: List[Tuple[int, str]] = []
        role_stack: List[Tuple[int, str]] = []
        current_role = "general"
        in_toc_block = False
        glossary: Dict[str, str] = {}
        toc_outline: List[str] = []
        pending_lead_in: Optional[str] = None
        all_text_parts: List[str] = []

        idx = 0
        while idx < len(ordered_blocks):
            btype, payload, style_name, is_list = ordered_blocks[idx]
            if btype == "t":
                rows: List[List[str]] = payload
                table_txt = "\n".join(" | ".join(r) for r in rows)
                all_text_parts.append(table_txt)
                if not _is_metadata_table(rows) and not in_toc_block:
                    elements.append(
                        DocumentElement(
                            element_type="table",
                            text=table_txt,
                            section=current_section,
                            section_path=_format_section_path(section_stack, current_section),
                            section_role=current_role,
                            lead_in_context=pending_lead_in,
                            table_headers=rows[0],
                            table_rows=rows[1:] if len(rows) > 1 else rows,
                            is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                        )
                    )
                idx += 1
                continue

            txt: str = payload
            all_text_parts.append(txt)

            if TOC_LINE_RE.search(txt):
                toc_outline.append(txt)
                in_toc_block = True
                idx += 1
                continue

            # Explicit Word heading styles
            heading_res = None
            if style_name and ("heading" in style_name.lower() or style_name.lower() in ("title", "subtitle")):
                if not REQ_ID_START_RE.match(txt) or len(txt) < 40:
                    m_lvl = re.search(r"(\d+)", style_name)
                    lvl = int(m_lvl.group(1)) if m_lvl else 1
                    clean_hdr = txt.strip(" :")
                    if clean_hdr:
                        heading_res = (lvl, clean_hdr)
            if not heading_res:
                heading_res = detect_heading(txt, is_markdown=False)

            if heading_res and not is_list:
                lvl, title_clean = heading_res
                in_toc_block = "table of contents" in title_clean.lower() or title_clean.lower() == "contents"
                while section_stack and section_stack[-1][0] >= lvl:
                    section_stack.pop()
                while role_stack and role_stack[-1][0] >= lvl:
                    role_stack.pop()
                section_stack.append((lvl, title_clean))
                current_section = title_clean
                current_role = _resolve_section_role(section_stack, title_clean, role_stack + [(lvl, classify_section_role(title_clean))])
                role_stack.append((lvl, current_role))
                pending_lead_in = None
                elements.append(
                    DocumentElement(
                        element_type="heading",
                        text=title_clean,
                        section=current_section,
                        section_path=_format_section_path(section_stack, current_section),
                        section_role=current_role,
                        line_number=idx + 1,
                        is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                    )
                )
                idx += 1
                continue

            if in_toc_block:
                if len(txt) < 65:
                    idx += 1
                    continue
                in_toc_block = False

            if current_role == "non_requirement_meta" and any(
                k in current_section.lower() for k in ("definition", "glossary", "acronym", "abbreviation")
            ):
                _maybe_add_glossary_entry(txt, glossary)

            if txt.endswith(":") and len(txt) < 260 and not REQ_ID_START_RE.match(txt):
                pending_lead_in = txt

            # Attach list item children if this paragraph ends in ':' followed by list paragraphs
            child_bullets: List[str] = []
            next_idx = idx + 1
            if txt.endswith(":") and next_idx < len(ordered_blocks):
                while next_idx < len(ordered_blocks):
                    nbtype, npayload, _, n_is_list = ordered_blocks[next_idx]
                    if nbtype == "p" and n_is_list and not REQ_ID_START_RE.match(npayload):
                        child_bullets.append(npayload)
                        all_text_parts.append(npayload)
                        next_idx += 1
                    else:
                        break

            el_type = "list_item" if (is_list or REQ_ID_START_RE.match(txt) or child_bullets) else "paragraph"
            elements.append(
                DocumentElement(
                    element_type=el_type,
                    text=txt,
                    section=current_section,
                    section_path=_format_section_path(section_stack, current_section),
                    section_role=current_role,
                    line_number=idx + 1,
                    lead_in_context=None if txt.endswith(":") else pending_lead_in,
                    bullet_children=child_bullets,
                    is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                )
            )
            idx = next_idx

        inferred_title = _infer_title(elements, fallback=file_path.stem)
        domain_summary = _infer_domain_summary(elements, fallback_title=inferred_title)

        return _finalize_parsed_document(
            ParsedDocument(
                title=inferred_title,
                source_format="docx",
                elements=elements,
                glossary=glossary,
                domain_summary=domain_summary,
                total_pages=1,
                toc_outline=toc_outline,
                full_text_by_page={1: "\n".join(all_text_parts)},
            )
        )


# ---------------------------------------------------------------------------
# Internal Parsing Helpers
# ---------------------------------------------------------------------------

def _parse_docx_xml_fallback(file_path: Path) -> List[Tuple[str, Any, Optional[str], bool]]:
    """Pure-Python fallback DOCX reader using stdlib zipfile + ElementTree."""
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    blocks: List[Tuple[str, Any, Optional[str], bool]] = []
    with zipfile.ZipFile(str(file_path), "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return blocks
        root = ET.fromstring(zf.read("word/document.xml"))
    body = root.find("w:body", ns)
    if body is None:
        return blocks

    for child in list(body):
        tag = child.tag.split("}")[-1]
        if tag == "p":
            texts = [t.text or "" for t in child.findall(".//w:t", ns)]
            txt = normalize_text("".join(texts)).strip()
            if not txt:
                continue
            p_style = child.find("./w:pPr/w:pStyle", ns)
            style_val = p_style.attrib.get(f"{{{ns['w']}}}val") if p_style is not None else None
            is_list = child.find("./w:pPr/w:numPr", ns) is not None
            blocks.append(("p", txt, style_val, is_list))
        elif tag == "tbl":
            rows: List[List[str]] = []
            for tr in child.findall("./w:tr", ns):
                row_cells: List[str] = []
                for tc in tr.findall("./w:tc", ns):
                    c_paras = []
                    for p in tc.findall(".//w:p", ns):
                        ptxt = "".join(t.text or "" for t in p.findall(".//w:t", ns)).strip()
                        if ptxt:
                            c_paras.append(ptxt)
                    row_cells.append(normalize_text(" ".join(c_paras)).strip())
                if any(row_cells):
                    rows.append(row_cells)
            if rows:
                blocks.append(("t", rows, None, False))
    return blocks


def _parse_lines_into_elements(
    lines: List[str],
    page_num: int,
    current_section: str,
    section_stack: List[Tuple[int, str]],
    current_role: str,
    in_toc_block: bool,
    pending_lead_in: Optional[str],
    glossary: Dict[str, str],
    toc_outline: List[str],
    role_stack: Optional[List[Tuple[int, str]]] = None,
) -> Tuple[List[DocumentElement], str, str, bool, Optional[str]]:
    """Parses repaired PDF lines into structural elements while tracking section state."""
    if role_stack is None:
        role_stack = []
    elements: List[DocumentElement] = []
    para_buf: List[str] = []

    def flush_para() -> None:
        nonlocal para_buf, pending_lead_in
        if not para_buf:
            return
        joined = re.sub(r"\s+", " ", " ".join(para_buf)).strip()
        para_buf = []
        if not joined:
            return
        if TOC_LINE_RE.search(joined):
            toc_outline.append(joined)
            return
        if joined.endswith(":") and len(joined) < 260 and not REQ_ID_START_RE.match(joined):
            pending_lead_in = joined
        elements.append(
            DocumentElement(
                element_type="paragraph",
                text=joined,
                section=current_section,
                section_path=_format_section_path(section_stack, current_section),
                section_role=current_role,
                page=page_num,
                lead_in_context=None if joined.endswith(":") else pending_lead_in,
                is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
            )
        )
        if current_role == "non_requirement_meta" and any(
            k in current_section.lower() for k in ("definition", "glossary", "acronym", "abbreviation")
        ):
            _maybe_add_glossary_entry(joined, glossary)

    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or s in (":", "-", "–", "—"):
            flush_para()
            i += 1
            continue

        if _is_copyright_or_legal_line(s):
            flush_para()
            i += 1
            continue

        if TOC_LINE_RE.search(s):
            flush_para()
            toc_outline.append(s)
            in_toc_block = True
            i += 1
            continue

        hdr = detect_heading(s, is_markdown=False)
        if hdr:
            lvl, title_clean = hdr
            # Guard against unnumbered short phrases inside Document Conventions / Definitions / TOC hijacking section role
            is_numbered_hdr = bool(re.match(r"^\d+(?:\.\d+)*\.?\s+", title_clean))
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            nxt2 = lines[i + 2].strip() if i + 2 < len(lines) else ""
            if in_toc_block and (
                STANDALONE_PAGE_NUM_RE.match(nxt)
                or TOC_LINE_RE.search(nxt)
                or TOC_LINE_RE.search(nxt2)
            ):
                toc_outline.append(f"{title_clean} ... {nxt}")
                i += 2 if STANDALONE_PAGE_NUM_RE.match(nxt) else 1
                continue
            if current_role == "non_requirement_meta" and not is_numbered_hdr and classify_section_role(title_clean) != "non_requirement_meta":
                hdr = None

        if hdr:
            flush_para()
            lvl, title_clean = hdr
            in_toc_block = "table of contents" in title_clean.lower() or title_clean.lower() == "contents"
            while section_stack and section_stack[-1][0] >= lvl:
                section_stack.pop()
            while role_stack and role_stack[-1][0] >= lvl:
                role_stack.pop()
            section_stack.append((lvl, title_clean))
            current_section = title_clean
            current_role = _resolve_section_role(section_stack, title_clean, role_stack + [(lvl, classify_section_role(title_clean))])
            role_stack.append((lvl, current_role))
            pending_lead_in = None
            elements.append(
                DocumentElement(
                    element_type="heading",
                    text=title_clean,
                    section=current_section,
                    section_path=_format_section_path(section_stack, current_section),
                    section_role=current_role,
                    page=page_num,
                    source_type="heading",
                    is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                )
            )
            i += 1
            continue

        if in_toc_block:
            if STANDALONE_PAGE_NUM_RE.match(s) or len(s) < 55:
                i += 1
                continue
            in_toc_block = False

        if current_role == "non_requirement_meta" and any(
            k in current_section.lower() for k in ("definition", "glossary", "acronym", "abbreviation")
        ):
            # Split inline multi-definition line if multiple ACRO- Desc patterns glued
            for sub_g in re.split(r"(?<=[a-z\)])\s+(?=[A-Z]{2,}[A-Za-z]*\s*[-:])", s):
                _maybe_add_glossary_entry(sub_g, glossary)

        # Ignore bare diagram uppercase tokens like "RECEIVER", "SENDER", "CUSTOMER", "ADMINISTRATOR"
        if (
            s.isupper()
            and len(s) <= 45
            and not detect_heading(s, is_markdown=False)
            and not re.search(r"^(?:REQ|FR|NFR|SYS|OSR)[-_]", s)
            and ("diagram" in current_section.lower() or "communication" in current_section.lower() or "architecture" in current_section.lower())
        ):
            flush_para()
            i += 1
            continue

        # Handle colon key-value specification items (e.g. "Processor:Dual Core", "RAM:2 GB") separately
        is_kv_spec = bool(re.match(r"^[A-Za-z][A-Za-z0-9\s/\-]{1,28}:\s*\S.{0,45}$", s)) and not s.endswith(":")
        if is_kv_spec and current_role != "non_requirement_meta" and not re.search(r"\b(shall|must|should)\b", s, re.I):
            flush_para()
            elements.append(
                DocumentElement(
                    element_type="list_item",
                    text=s,
                    section=current_section,
                    section_path=_format_section_path(section_stack, current_section),
                    section_role=current_role,
                    page=page_num,
                    lead_in_context=pending_lead_in,
                    is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                )
            )
            i += 1
            continue

        is_list_start = bool(
            re.match(r"^(?:[•◦\-\*]|(?:\(\s*[ivx]+\s*\)|\d+\s*\)\.?)|(?:\d{1,2}\.))\s*\S", s, re.I)
            or REQ_ID_START_RE.match(s)
        )
        # Check if standalone item marker like "(i)" or "(ii)" is on its own line before text
        if re.match(r"^(?:\(\s*[ivx]+\s*\)|\d+\s*\)\.?)\s*$", s, re.I) and i + 1 < len(lines):
            s = f"{s} {lines[i + 1].strip()}"
            i += 1
            is_list_start = True
        # Avoid treating "1. Combining data streams" inside DFD explanation vs real items uniformly: extract as list_item
        if is_list_start:
            flush_para()
            buf = [s]
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if not nxt:
                    break
                if detect_heading(nxt, is_markdown=False):
                    break
                if (
                    re.match(r"^(?:[•◦\-\*]|(?:\(\s*[ivx]+\s*\)|\d+\s*\)\.?)|(?:\d{1,2}\.))\s*\S", nxt, re.I)
                    or re.match(r"^(?:\(\s*[ivx]+\s*\)|\d+\s*\)\.?)\s*$", nxt, re.I)
                    or REQ_ID_START_RE.match(nxt)
                    or TOC_LINE_RE.search(nxt)
                ):
                    break
                # Stop if previous line completed a sentence and next looks like a standalone role/group label or new independent requirement
                if (buf[-1].rstrip().endswith(".") and nxt in ("Customer", "Manager", "Administrator")) or _stops_list_continuation(buf[-1], nxt):
                    break
                buf.append(nxt)
                j += 1

            item_text = re.sub(r"\s+", " ", " ".join(buf)).strip()
            child_bullets: List[str] = []
            if item_text.endswith(":") and j < len(lines):
                k = j
                while k < len(lines):
                    c_line = lines[k].strip()
                    if re.match(r"^[•◦\-\*]\s*\S", c_line):
                        sub_buf = [c_line]
                        k += 1
                        while k < len(lines):
                            sub_nxt = lines[k].strip()
                            if (
                                not sub_nxt
                                or re.match(r"^[•◦\-\*]\s*\S", sub_nxt)
                                or REQ_ID_START_RE.match(sub_nxt)
                                or detect_heading(sub_nxt, is_markdown=False)
                                or _stops_list_continuation(sub_buf[-1], sub_nxt)
                                or (len(sub_buf[-1]) <= 60 and re.match(r"^(?:The\s+(?:system|platform|application|software)|All\s+(?:software|user|public|communications?))\s+(?:shall|must|should)\b", sub_nxt, re.I))
                            ):
                                break
                            sub_buf.append(sub_nxt)
                            k += 1
                        child_bullets.append(re.sub(r"\s+", " ", " ".join(sub_buf)).strip())
                    else:
                        break
                if child_bullets:
                    j = k

            elements.append(
                DocumentElement(
                    element_type="list_item",
                    text=item_text,
                    section=current_section,
                    section_path=_format_section_path(section_stack, current_section),
                    section_role=current_role,
                    page=page_num,
                    lead_in_context=pending_lead_in,
                    bullet_children=child_bullets,
                    is_excluded_section=(current_role == "non_requirement_meta" or in_toc_block),
                )
            )
            i = j
            continue

        # Handle colon-ended lead-ins inside PDF text
        if s.endswith(":") and len(s) < 220 and not para_buf:
            para_buf.append(s)
            flush_para()
            i += 1
            continue

        # Flush prior paragraph on sentence end when next line starts a clear new paragraph/role header
        if para_buf and para_buf[-1].rstrip().endswith((".", "!", "?")) and s.startswith(("Following ", "Also ", "In order to ", "Note:", "NOTE:")):
            flush_para()

        para_buf.append(s)
        if s.endswith((".", "!", "?", ":")) and len(" ".join(para_buf)) > 80:
            # Flush paragraph cleanly at strong sentence ends so separate concepts stay crisp
            nxt_s = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if not nxt_s or nxt_s[0].isupper():
                flush_para()
        i += 1

    flush_para()
    return elements, current_section, current_role, in_toc_block, pending_lead_in


_COPYRIGHT_LEGAL_LINE_RE = re.compile(
    r"^(?:Copyright\s*(?:\(c\)|©)?\s*\d{4}\b.*|©\s*\d{4}\b.*|All\s+rights\s+reserved\.?|Confidential\s*[—\-–]?\s*(?:Property|Do\s+not\s+distribute).*)$",
    re.I,
)
_ABBREV_END_RE = re.compile(r"(?:e\.g|i\.e|etc|vs|fig|no|vol|sec|approx|dr|mr|ms)\.$", re.I)


def _is_copyright_or_legal_line(line: str) -> bool:
    return bool(_COPYRIGHT_LEGAL_LINE_RE.match(line.strip()))


def _stops_list_continuation(prev_line: str, nxt_line: str) -> bool:
    """Stop merging a subsequent line onto a list/tagged item when it begins a separate requirement or legal boilerplate."""
    if _is_copyright_or_legal_line(nxt_line):
        return True
    prev_s = prev_line.rstrip()
    nxt_s = nxt_line.strip()
    if len(prev_s) <= 65 and re.match(
        r"^(?:The\s+(?:system|platform|application|software)|All\s+(?:software|user|public|communications?))\s+(?:shall|must|should)\b",
        nxt_s,
        re.I,
    ):
        return True
    if not prev_s.endswith((".", "!", "?")) or _ABBREV_END_RE.search(prev_s):
        return False
    if re.match(
        r"^(?:It|They|This|These|That|Those|Such|Here|Furthermore|Moreover|Additionally|However|Otherwise|Note)\b",
        nxt_s,
    ):
        return False
    if re.search(r"\b(?:also|additionally|furthermore|in addition)\b", nxt_s, re.I):
        return False
    return bool(
        re.match(
            r"^(?:The\s+(?:system|software|application|platform|product|solution|controller|server|client|database|interface|module|component|service|engine|device|user|administrator|admin|operator|customer|manager|train|portal|api|ui)\b|Users?\s+|Administrators?\s+|Admins?\s+|Operators?\s+|Customers?\s+|Each\s+|Every\s+)",
            nxt_s,
        )
        and re.search(r"\b(?:shall|must|should|will|is\s+required\s+to|has\s+to|needs\s+to)\b", nxt_s, re.I)
    )


def _format_section_path(stack: List[Tuple[int, str]], current: str) -> str:
    if not stack:
        return current
    return " > ".join(t for _, t in stack[-3:])


def _maybe_add_glossary_entry(line: str, glossary: Dict[str, str]) -> None:
    cleaned = re.sub(r"^[\-•◦\*]\s*", "", line).strip()
    sep = ":" if ":" in cleaned else ("-" if " - " in cleaned or re.match(r"^[A-Za-z0-9/]+\s*-", cleaned) else None)
    if not sep:
        return
    parts = cleaned.split(sep, 1)
    term = parts[0].strip()
    defn = parts[1].strip() if len(parts) > 1 else ""
    if 1 < len(term) <= 45 and len(defn) >= 3:
        glossary[term] = defn


def _parse_markdown_table(tbl_lines: List[str]) -> List[List[str]]:
    rows: List[List[str]] = []
    for idx, line in enumerate(tbl_lines):
        if idx == 1 and re.match(r"^\|?[\s:\-]+\|[\s:\-|]+\|?$", line.strip()):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if any(cells):
            rows.append(cells)
    return rows


def _parse_html_table(raw_html: str) -> List[List[str]]:
    rows: List[List[str]] = []
    for tr_m in re.finditer(r"<tr\b[^>]*>(.*?)</tr>", raw_html, re.I | re.S):
        cells: List[str] = []
        for td_m in re.finditer(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr_m.group(1), re.I | re.S):
            cell_txt = re.sub(r"<[^>]+>", " ", td_m.group(1))
            cell_txt = html.unescape(re.sub(r"\s+", " ", cell_txt)).strip()
            cells.append(cell_txt)
        if any(cells):
            rows.append(cells)
    return rows


def _infer_title(elements: List[DocumentElement], fallback: str) -> str:
    for el in elements[:8]:
        if el.element_type == "heading" and el.section_role != "non_requirement_meta":
            if len(el.text) >= 4:
                return el.text
    for el in elements[:6]:
        if el.element_type == "paragraph" and "specification" in el.text.lower() and len(el.text) <= 120:
            return el.text
    return fallback


def _infer_domain_summary(elements: List[DocumentElement], fallback_title: str) -> str:
    snippets: List[str] = []
    for el in elements:
        if el.is_excluded_section:
            continue
        sec_low = el.section.lower()
        if el.element_type in ("paragraph", "list_item") and any(
            k in sec_low for k in ("purpose", "overview", "scope", "introduction", "overall description")
        ):
            if 25 <= len(el.text) <= 500:
                snippets.append(el.text)
                if sum(len(s) for s in snippets) > 450:
                    break
    if snippets:
        return " ".join(snippets)[:550]
    return f"Software Requirements Specification for {fallback_title}."


def build_context_chunks(parsed: ParsedDocument, max_chars: int = 8500) -> List[str]:
    """
    Groups DocumentElements into context-preserving chunks for LLM extraction.
    Ensures section headings, lead-in context, table column headers, and
    [Page N] markers are never separated from their child requirements.
    """
    blocks: List[Tuple[str, str]] = []  # (section, formatted_block)

    for el in parsed.elements:
        if el.is_excluded_section and el.section_role == "non_requirement_meta":
            # Still include Glossary/Definitions in document header, skip TOC/Revision History chunks
            continue
        page_tag = f" [Page {el.page}]" if el.page else ""
        if el.element_type == "heading":
            blocks.append((el.section, f"\n### SECTION: {el.section}{page_tag}"))
        elif el.element_type == "table":
            lines = [f"[Table in Section: {el.section}{page_tag}]"]
            if el.lead_in_context:
                lines.append(f"Context: {el.lead_in_context}")
            if el.table_headers:
                lines.append("| " + " | ".join(el.table_headers) + " |")
                lines.append("| " + " | ".join("---" for _ in el.table_headers) + " |")
            for row in el.table_rows:
                lines.append("| " + " | ".join(row) + " |")
            blocks.append((el.section, "\n".join(lines)))
        elif el.element_type == "list_item":
            parts = [el.text]
            if el.bullet_children:
                parts.extend(f"  {c}" for c in el.bullet_children)
            block_txt = "\n".join(parts)
            if el.lead_in_context and el.lead_in_context not in block_txt:
                blocks.append((el.section, f"[Context: {el.lead_in_context}]{page_tag}\n{block_txt}"))
            else:
                blocks.append((el.section, f"{block_txt}{page_tag}"))
        else:
            blocks.append((el.section, f"{el.text}{page_tag}"))

    if not blocks:
        return []

    chunks: List[str] = []
    cur_lines: List[str] = []
    cur_len = 0
    cur_sec = blocks[0][0]

    for sec, blk in blocks:
        if cur_len + len(blk) + 2 > max_chars and cur_lines:
            chunks.append("\n".join(cur_lines))
            cur_lines = [f"### SECTION (Continued): {sec}"]
            cur_len = len(cur_lines[0])
        cur_lines.append(blk)
        cur_len += len(blk) + 1
        cur_sec = sec

    if cur_lines:
        chunks.append("\n".join(cur_lines))

    return chunks


# ---------------------------------------------------------------------------
# Document Structure, Conventions & Source Normalization Finalizer
# ---------------------------------------------------------------------------


def _infer_element_source_type(el: DocumentElement) -> str:
    if el.element_type == "table":
        return "table"
    if el.element_type == "heading":
        return "heading"
    if el.element_type == "list_item":
        s = el.text.strip()
        if re.match(r"^[•◦\-\*]", s):
            return "bullet"
        if re.match(r"^(?:\(\s*[ivx]+\s*\)|\d+\s*\)\.?|\d+\.)", s, re.I):
            return "numbered_list"
        return "list_item"
    return "paragraph"


def _extract_document_conventions(elements: List[DocumentElement]) -> Dict[str, str]:
    """
    Extracts modal-verb or requirement-phase conventions (e.g. SHALL=Phase 1, SHOULD=Phase 2, MAY=Phase 3)
    declared inside a 'Document Conventions' section or table so downstream extraction preserves phases.
    """
    conventions: Dict[str, str] = {}
    conv_texts: List[str] = []

    for el in elements:
        sec_l = (el.section or "").lower()
        if "convention" in sec_l or "terminology" in sec_l or el.element_type == "table":
            if el.element_type == "table":
                hdr_low = " ".join(c.lower() for c in el.table_headers)
                if "term" in hdr_low and "description" in hdr_low:
                    for row in el.table_rows:
                        if len(row) >= 2:
                            term = row[0].strip().upper()
                            desc = row[1].strip()
                            if term in ("SHALL", "MUST", "SHOULD", "MAY", "TBD", "NOTE") and desc:
                                conventions[term] = desc
                    conv_texts.extend(" ".join(r) for r in el.table_rows)
            elif "convention" in sec_l:
                conv_texts.append(el.text)

    if not conventions and conv_texts:
        joined = "\n".join(conv_texts)
        for modal in ("SHALL", "SHOULD", "MAY", "TBD"):
            m = re.search(rf"\b{modal}\b\s*[:\-–—]?\s*([^\n.]+(?:\.[^.\n]+)?)", joined)
            if m:
                conventions[modal] = m.group(1).strip()

    return conventions


def _build_sections_tree(elements: List[DocumentElement]) -> List[Dict[str, Any]]:
    """Builds a structured JSON-ready hierarchy tree of document sections and element summaries."""
    sections: List[Dict[str, Any]] = []
    seen_order: Dict[str, Dict[str, Any]] = {}

    for el in elements:
        key = el.section_path or el.section or "General Requirements"
        if key not in seen_order:
            m_num = re.match(r"^(\d+(?:\.\d+)*\.?)\s+(.+)$", el.section.strip())
            sec_num = m_num.group(1).rstrip(".") if m_num else ""
            sec_title = m_num.group(2).strip() if m_num else el.section.strip()
            node = {
                "section_number": sec_num,
                "section_title": sec_title,
                "section_path": key,
                "section_role": el.section_role,
                "start_page": el.page,
                "element_count": 0,
                "has_tables": False,
                "content_preview": "",
            }
            seen_order[key] = node
            sections.append(node)
        node = seen_order[key]
        if el.element_type != "heading":
            node["element_count"] += 1
            if el.element_type == "table":
                node["has_tables"] = True
            if not node["content_preview"] and el.text:
                node["content_preview"] = el.text[:200]

    return sections


def _detect_structure_classification(elements: List[DocumentElement]) -> str:
    """
    Classifies an SRS document into:
    - 'structured': predominantly explicit formal IDs (FR-01, NFR-01, etc.)
    - 'mixed_format': mix of formal ID tables/items and prose/bullet requirements
    - 'semi_structured': clear requirement-bearing headings with paragraph/list requirements
    - 'unstructured': free-form prose lacking formal section headings or explicit IDs
    """
    explicit_id_count = 0
    prose_or_bullet_items = 0
    req_headings = 0

    for el in elements:
        if el.is_excluded_section:
            continue
        if el.element_type == "heading" and el.section_role in ("requirement_bearing", "constraint_or_interface"):
            req_headings += 1
        elif el.element_type == "table":
            for r in el.table_rows:
                if r and REQ_ID_START_RE.match(r[0].strip()):
                    explicit_id_count += 1
                elif any(r):
                    prose_or_bullet_items += 1
        elif el.element_type in ("paragraph", "list_item"):
            if REQ_ID_START_RE.match(el.text.strip()):
                explicit_id_count += 1
            else:
                prose_or_bullet_items += 1

    if explicit_id_count >= 10:
        return "mixed_format" if prose_or_bullet_items >= 15 else "structured"
    if explicit_id_count >= 3 and req_headings >= 1:
        return "mixed_format"
    if req_headings >= 1:
        return "semi_structured"
    return "unstructured"


def _finalize_parsed_document(parsed: ParsedDocument) -> ParsedDocument:
    """Populates consistent source_type tags, document conventions, structure tree, and format class."""
    for el in parsed.elements:
        el.source_type = _infer_element_source_type(el)
    parsed.conventions = _extract_document_conventions(parsed.elements)
    parsed.sections_tree = _build_sections_tree(parsed.elements)
    parsed.structure_classification = _detect_structure_classification(parsed.elements)
    return parsed
