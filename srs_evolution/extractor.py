"""
srs_evolution.extractor
~~~~~~~~~~~~~~~~~~~~~~~
Two-Pass Software Requirement Extraction, Validation & Classification Engine.

Implements:
- Pass 1 (Initial Extraction): Extracts explicitly stated requirements from
  prose paragraphs, numbered/bullet lists, and structured tables across PDF,
  DOCX, Markdown, and text documents without keyword-only bias.
- Pass 2 (Validation & Completeness): Eliminates non-requirement prose
  (background, definitions, assumptions, rationales, TOC, legal boilerplate),
  guards against hallucination via document evidence verification, flags
  ambiguous statements separately, removes duplicates, and classifies each
  requirement into Functional vs Non-Functional based on semantic meaning.
- Supports both Live LLM Two-Pass Extraction (Gemini/OpenAI/LangChain) and
  high-precision Deterministic Two-Pass Extraction for offline/mock operation.
"""

from __future__ import annotations

import difflib
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from sqam_analyzer.llm_provider import BaseLLMClient, MockLLMClient, extract_json_from_response
from srs_evolution.document_parser import (
    DocumentElement,
    DocumentParser,
    ParsedDocument,
    REQ_ID_START_RE,
    TOC_LINE_RE,
    build_context_chunks,
    normalize_text,
)
from srs_evolution.extraction_cache import (
    CURRENT_PIPELINE_VERSION,
    CURRENT_PROMPT_VERSION,
    compute_content_hash,
    compute_file_hash,
    get_extraction_cache,
    make_cache_key,
)
from srs_evolution.models import (
    AmbiguousStatement,
    ExtractedRequirement,
    ExtractionValidationSummary,
    SRSExtractionResult,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Strict LLM Prompts (Two-Pass Extraction Protocol)
# ---------------------------------------------------------------------------

EXTRACTION_PASS1_SYSTEM_PROMPT = """You are an expert Software Requirements Analyst specializing in Software Requirements Specification (SRS) document analysis under ISO/IEC/IEEE 29148:2018.

Your task is to extract ALL explicitly stated software requirements from the provided SRS document chunk without missing, modifying, inventing, or assuming any requirements.

### STRICT EXTRACTION RULES
1. Extract ONLY requirements explicitly supported by the provided text/tables. Never invent, extrapolate, or synthesize unstated requirements or numeric SLA targets.
2. Preserve the original requirement text and meaning faithfully (clean only obvious PDF line-wrap hyphenation/spacing artifacts). Include child bullets attached to a colon-ended requirement as part of that complete requirement.
3. Do NOT split a single cohesive requirement into artificial pieces, and do NOT merge distinct independent requirements (or separate rows of a requirements table) into one item.
4. Distinguish ACTUAL REQUIREMENTS vs NON-REQUIREMENTS based on meaning and context:
   - EXTRACT: Functional behaviors/features, business/validation rules, user/admin interactions, report/notification generation, system/software/hardware/communication constraints, performance/latency/throughput/capacity SLAs, security/privacy, availability/reliability, usability, maintainability/compatibility/portability requirements — INCLUDING inside tables and EVEN IF words like 'shall', 'must', 'should', or 'will' are absent (e.g., "System displays an error", "Customer ID is required", "Processor: Dual Core", "24X7 availability").
   - EXCLUDE (do NOT extract as requirements):
     * Project background, motivation, or audience descriptions ("This document is meant to...", "This product is aimed toward someone who...")
     * Objectives/descriptions with no specific system obligation ("The current deliverable aims to...")
     * Definitions, glossary entries, acronyms, references, revision history, document approval, TOC entries, document conventions ("SHALL refers to a mandatory requirement...")
     * Contextual introductory prose unless an explicit formal requirement obligation sits outside contextual overview (e.g., Purpose, Scope, Project Overview, Intended Audience, User Characteristics, Background)
     * Pure assumptions that impose no system behavior ("It is assumed that...")
     * Explanatory/textbook prose ("A DFD is considered...", "A rectangle represents...", "Rationale: ...")
     * Unbounded future roadmap notes ("We will extend this to credit card in the future")
     * Diagram node/edge labels or bare keyword lists without obligations (place bare quality-attribute keyword lists in "ambiguous_statements").
5. Classify every extracted requirement accurately by meaning (NOT merely by a single keyword or section title):
   - "requirement_type": EITHER "Functional" OR "Non-Functional"
   - "category": Granular category ("Functional", "Non-Functional", "Interface", "Data", "Security", "Performance", "Constraint")
   - "Functional": Describes WHAT the system must do (features, registration, login/auth workflow, cart, payment processing, notifications, CRUD, validation errors, UI navigation behaviors).
   - "Non-Functional": Describes HOW WELL the system performs or operational/technical/quality constraints under which it operates (Performance/latency/concurrency/speed, Security/encryption/confidentiality, Availability/reliability/uptime, Usability/accessibility, Maintainability/extensibility/service architecture, Compatibility/cross-browser/multi-platform, Software/Hardware/Network/Environment constraints like Windows 7, PHP server, Dual Core, 2GB RAM, LAN/WAN, full internet required).
6. Preserve explicit requirement IDs or subsection numbers in "original_id" when present (e.g., "FR-01", "NFR-01", "IR-01", "DR-01", "SR-01", "SYS-ML-REQ1", "OSR-001", "F4.02", "T1"), otherwise null. Preserve implementation phase keywords (SHALL -> Phase 1, SHOULD -> Phase 2, MAY -> Phase 3+) in "implementation_phase" instead of discarding SHOULD/MAY statements.
7. Record exact "source_section", integer "source_page" (if "[Page N]" appears), "source_type" ("paragraph", "table", "bullet", "numbered_list", "list_item"), and a verbatim "evidence_text" quote from the chunk.
8. Avoid duplicate extraction within the chunk, while keeping distinct actors/roles separate (e.g., job seeker profile vs employer company profile).

Return ONLY valid JSON matching the exact schema below."""

EXTRACTION_PASS1_USER_TEMPLATE = """Analyze the following SRS document context and chunk and perform Pass 1 requirement extraction.

### DOCUMENT METADATA
Document Title: {doc_title}
Domain Context Summary: {domain_summary}

### DOCUMENT CHUNK (WITH SECTION HEADINGS, TABLES, AND [Page N] MARKERS)
{chunk_text}

### OUTPUT SCHEMA (STRICT JSON)
{{
  "requirements": [
    {{
      "requirement_id": "FR-01",
      "original_id": "2.1",
      "requirement_text": "<Original requirement statement preserving meaning>",
      "requirement_type": "Functional",
      "sub_type": "<Core Functionality | Validation | Performance | Security | Availability | Usability | Maintainability | Compatibility | Constraint | Interface>",
      "source_section": "<Exact section heading>",
      "source_page": 4,
      "confidence": 0.98,
      "evidence_text": "<Exact supporting quote from the chunk above>"
    }}
  ],
  "ambiguous_statements": [
    {{
      "text": "<Uncertain or incomplete statement, e.g. bare quality keyword list>",
      "reason": "<Why it is ambiguous or lacks explicit obligation>",
      "source_section": "<Section heading>",
      "source_page": 5
    }}
  ]
}}"""

EXTRACTION_PASS2_SYSTEM_PROMPT = """You are performing PASS 2 VALIDATION AND COMPLETENESS AUDIT on extracted SRS requirements.

Given the SRS context and the Pass 1 extracted requirements list (with their indexes), audit EVERY item strictly:
1. Identify any items that are FALSE POSITIVES (project background, general descriptions, definitions, assumptions without obligations, textbook/diagram explanations, revision/process notes, future-scope wishes, bare labels) -> list their indexes in "remove_indices".
2. Identify any items whose "requirement_type" ("Functional" vs "Non-Functional") is misclassified -> list corrections in "reclassify" (only "Functional" or "Non-Functional").
3. Identify exact or semantic DUPLICATES among extracted items -> list redundant duplicate indexes in "duplicate_indices".
4. Identify any explicitly supported requirements in the summary/candidates that were missed -> optionally note them.

Do NOT invent requirements. Return ONLY strict JSON."""

EXTRACTION_PASS2_USER_TEMPLATE = """Perform Pass 2 Validation on these {count} candidate extracted requirements from "{doc_title}".

### EXTRACTED CANDIDATES
{candidates_json}

### OUTPUT FORMAT (STRICT JSON)
{{
  "remove_indices": [0],
  "duplicate_indices": [],
  "reclassify": [
    {{"index": 3, "requirement_type": "Non-Functional", "reason": "Specifies peak-time performance SLA"}}
  ],
  "completeness_notes": "<Brief validation assessment>"
}}"""


# ---------------------------------------------------------------------------
# Filter & Classification Patterns
# ---------------------------------------------------------------------------

BOILERPLATE_PHRASES = (
    "this document is meant to",
    "this document will be used by",
    "this document contains",
    "this deliverable aims",
    "the current deliverable",
    "this section provides requirement overview",
    "this section specifies",
    "this section describes",
    "this section refines",
    "in this section, we will",
    "in this section we will",
    "is intended to provide complete solutions",
    "is a research prototype that provides",
    "builds on the reference architecture",
    "this standard specifies",
    "following is a list of",
    "the following table",
    "following features/modules will be available",
    "various functional modules that can be implemented",
    "following non-functional requirements will be",
    "various interfaces for the product could be",
    "hardware requirements for",
    "the two parties are",
    "it is a way of representing",
    "a dfd is",
    "a rectangle represents",
    "a directed line represents",
    "an oval represents",
    "an open ended rectangle represents",
    "the points at which data is transformed",
    "for this purpose, significant work will be put",
    "in the present document",
    "modal verbs terminology",
    "all rights reserved",
    "copyright",
    "no guarantee or warranty",
    "licensed under",
    "co-funded by",
    "shall be liable",
    "in no event shall",
    "partner type 1",
    "changes to the srs",
    "any change made to the srs",
    "once approved changed will be made",
    "to conclude, we refine",
    "based on a hazard analysis",
    "two co-design sessions",
    "agile and ucd are iterative",
    "this product aimed toward a person",
    "this system provides an easy solution for customers to buy",
    "this proposed system can be used by any",
    "user should be familiar with the terms",
    "principles and techniques of user centred design",
    "are detailed below",
    "these services are to be considered as a minimum set",
    "railways may implement additional",
    "we will extend this to",
    "in future versions",
    "not prioritized in",
    "our priorities influence",
    "may not have adequate computer knowledge",
    "sender communication channel",
    "in addition to this, there is no defined structure",
    "puts their organization",
    "they currently distribute",
)

FUTURE_OR_COMMENTARY_START_RE = re.compile(
    r"^(?:rationale\s*:|note\s*:|example\s*:|for example\s*:|i\.e\.|e\.g\.|appendix\b|figure\s+\d+|table\s+\d+)",
    re.I,
)

META_SUBJECT_RE = re.compile(
    r"^(?:this\s+(?:document|section|report|deliverable|specification|table|diagram|subsection|chapter|release|study)|"
    r"these\s+(?:requirements|specifications|constraints|features|standards)\s+(?:define|specify|describe|outline|apply)|"
    r"the\s+(?:following|above|below|current|present)\s+(?:table|diagram|figure|section|document|deliverable)|"
    r"(?:two|three|four|the)\s+(?:principle|principal)\s+actors|"
    r"organizations\s+will\s+sometimes|"
    r"our\s+solution\s+to|"
    r"it\s+is\s+assumed\s+that|"
    r"we\s+(?:develop|expect|consider|recommend|have\s+confirmed|will\s+extend))",
    re.I,
)

# Explicit strong normative indicators & implicit requirement action/constraint cues
STRONG_NORMATIVE_RE = re.compile(
    r"\b(?:shall|shall not|must|must not|is required|are required|cannot|can't|not allowed|"
    r"has to|have to|needs to|required for|will require)\b",
    re.I,
)

CAPABILITY_OR_OBLIGATION_RE = re.compile(
    r"\b(?:enables|allows|provides|supports|restricts|prevents|ensures|maintains|requires|"
    r"(?:system|application|software|module|user|customer|admin(?:istrator)?|manager|platform|employer|job\s+seeker|server|api)\s+(?:enable|allow|provide|support|restrict|prevent|ensure|maintain|require|store|send|generate|validate|verify|authenticate|encrypt|route|transfer|login|logout)|"
    r"displays?\s+an?\s+error|shows?\s+an?\s+error|sends|sent\s+one|generates|validates|verifies|"
    r"authenticates|encrypts|stores|logs?\s*in|logins\s+to|has\s+to\s+logout|routes|transfers|"
    r"approves\s+and\s+rejects|can\s+(?:view|add|edit|delete|transfer|make|cancel|download|print|invite|modify|remove)|"
    r"dealing\s+(?:the\s+)?mode\s+of\s+payment|"
    r"will\s+(?:work\s+on|be\s+(?:opened|sent|based|able|highly\s+desirable|compatible|validated))|"
    r"should\s+(?:support|be\s+connected|allow|provide|not\s+exceed|maintain|issue)|"
    r"exist\s+in\s+database|no\s+active\b.*\baccounts?)\b",
    re.I,
)

QUANTITATIVE_NFR_RE = re.compile(
    r"\b(?:\d+\s*(?:ms|milliseconds?|seconds?|s\b|minutes?|hours?|%|fps|hz|gb|mb|tb|kb|m\b|cm\b|users?|concurrent)|"
    r"24\s*[x\*×]\s*7|peak\s+time|acceptable\s+speed|maximum\s+number\s+of\s+uploads|secure\s+access|confidential|encrypt(?:ion|ed)?|"
    r"(?:system\s+|99(?:\.\d+)?%?\s*|24x7\s*|high\s+)availability|uptime|downtime|latency|response\s+time|throughput|upload\s+speed|"
    r"scalab(?:le|ility)|reliab(?:le|ility)|maintainab(?:le|ility)|portab(?:le|ility)|"
    r"extensib(?:le|ility)|service[\-\s]based\s+architecture|client[\-\s]server\s+architecture|"
    r"intuitive\s+and\s+easy|easy\s+to\s+understand|wcag|iso\s*\d+|"
    r"(?:operating\s+system|processor|ram|hard\s+disk|nic)\s*:|"
    r"windows\s*\d+|java\s+development|php\s+application|browser|lan\s+or\s+wan|"
    r"internet\s+connection|multi[\-\s]platform|plug[\-\s]?ins?\s+shall\s+be\s+usable)\b",
    re.I,
)

# Functional behavior indicators (for meaning-based FR vs NFR separation)
FUNCTIONAL_CUES_RE = re.compile(
    r"\b(?:register|registration|login|logins|log\s*in|logout|log\s*out|credentials|password\s+reset|"
    r"shopping\s+cart|add\s+or\s+remove|make\s+order|cancel\s+order|purchase|buy\s+(?:the\s+)?product|"
    r"setup\s+online\s+shops|browse\s+through|approve\s+and\s+reject|lists?\s+of\s+shop\s+category|"
    r"mode\s+of\s+payment|payment\s+by\s+cash|send\s+(?:one\s+)?copy\s+of\s+(?:the\s+)?bill|report|"
    r"dashboards?|analytics|insights?\s+on|generate\s+alerts?|track\s+(?:matching|system|technical|usage)|"
    r"displays?\s+(?:an?\s+)?error|shows?\s+(?:an?\s+)?error|feedback|gesture|recognized|"
    r"save\s+the\s+logged\s+data|connect\s+at\s+a\s+time|allows?\s+(?:up\s+to|users?|administrators?|managers?|customers?)|"
    r"view\s+balance|transfer\s+funds|mini[\-\s]statement|customized[\-\s]statement|"
    r"add\s+a\s+new\s+customer|edit\s+account|delete\s+(?:account|customer)|deposit|withdraw|"
    r"(?:de)?activate\s+.*?\baccounts?|manage\s+user\s+accounts?|user\s+accounts?|"
    r"dropdown|search|auto[\-\s]fill|download|export|print|save\s+as\s+pdf|emergency\s+braking|"
    r"identify\s+pedestrians|reject\s+false\s+positive|redirect|login\s+page|registration\s+form|"
    r"screen\s+displaying|shopping\s+cart\s+will\s+be\s+opened|"
    r"cannot\s+be\s+blank|are\s+not\s+allowed|first\s+character\s+cannot|is\s+required)\b",
    re.I,
)

# Non-functional quality / constraint indicators (strong HOW-WELL / CONSTRAINT meaning)
NON_FUNCTIONAL_SPEC_RE = re.compile(
    r"\b(?:within\s+\d+(?:\.\d+)?\s*(?:ms|milliseconds?|seconds?|s\b|minutes?|cm\b|meters?|m\b)|"
    r"at\s+(?:least|most)\s+\d+\s*(?:fps|hz|%)|"
    r"(?:not\s+exceed|no\s+more\s+than|at\s+or\s+better\s+than)\s+\d+|"
    r"\d+(?:\.\d+)?\s*%|24\s*[x\*×]\s*7|uptime|(?:system\s+|99(?:\.\d+)?%?\s*|24x7\s*|high\s+)availability|concurrent\s+users?|"
    r"response\s+time|latency|throughput|acceptable\s+speed|peak\s+time|sampling\s+frequency|inference\s+speed|"
    r"encrypt(?:ion|ed|s)?|tls|ssl|sha[\-\s]?256|aes|confidential\s+data|secure\s+access|data\s+privacy|password\s+polic|lock\s+accounts?|"
    r"reversib(?:le|ility)|fault\s+toleran|mean\s+time\s+to\s+failure|mtbf|data\s+isolation|sla\s+violations?|"
    r"service[\-\s]based\s+architecture|client[\-\s]server\s+architecture|multi[\-\s]platform|"
    r"extensib|scalab|maintainab|portab|reusab|compatib|"
    r"commonly\s+used\s+browser|firefox|chrome|\bie\b|"
    r"intuitive\s+and\s+easy|easy\s+to\s+understand|wcag|usability|"
    r"operating\s+system|windows\s*7|java\s+development|php\s+application|"
    r"processor\s*:|ram\s*:|hard\s+disk\s*:|nic\s*:|dual\s+core|320\s*gb|2\s*gb|"
    r"lan\s+or\s+wan|internet\s+connection\s+is\s+required|full\s+internet\s+connection|"
    r"connections\s+to\s+the\s+servers\s+will\s+be\s+based)\b",
    re.I,
)

CONSTRAINT_LEADING_RE = re.compile(
    r"^(?:in\s+\d+%|for\s+pedestrians\s+within|communication\s+between|the\s+speed\s+at\s+which|"
    r"code\s+written\s+for|the\s+false\s+negative|the\s+false\s+positive|hardware\s+requirements|"
    r"operating\s+system|processor|ram|hard\s+disk|nic|a\s+full\s+internet\s+connection|"
    r"this\s+system\s+will\s+work\s+on|it\s+will\s+require\s+an\s+internet\s+server|"
    r"the\s+system\s+should\s+support\s+some\s+commonly\s+used\s+browser)",
    re.I,
)


def classify_requirement_type(
    text: str,
    section: str = "",
    lead_in: str = "",
) -> Tuple[str, str]:
    """
    Classifies a requirement by semantic meaning into ("Functional" | "Non-Functional", sub_type).
    Does NOT blindly rely on section titles or single keywords.
    """
    t = text.strip()
    t_low = t.lower()
    sec_low = (section or "").lower()

    # Clean explicit prefix for inspection
    body = re.sub(r"^(?:[\*\-\[\(•◦]+\s*)*(?:[A-Z]{1,5}(?:[-_][A-Z0-9]+)*[-_]?\d+[A-Za-z0-9\.]*|[FT]\d+(?:\.\d+)*|\(\s*[ivx]+\s*\)|\d+\s*\)\.?|\d+\.)\s*[:\-–—]?\s*", "", t, flags=re.I)
    body_low = body.lower()

    # Check strong Non-Functional semantics first when primary focus is HOW WELL / CONSTRAINT
    nfr_matches = NON_FUNCTIONAL_SPEC_RE.findall(body_low)
    func_matches = FUNCTIONAL_CUES_RE.findall(body_low)

    # Identify fine NFR subtype cleanly using word boundaries (avoid substring bugs like "sha" in "shall" or "ms" in "norms")
    def infer_nfr_subtype() -> str:
        if re.search(r"\b(?:within\s+\d+|ms|milliseconds?|seconds?|speed|latency|concurrent|peak\s+time|fps|hz|throughput|accuracy|response\s+time|scalab)\b", body_low) or "%" in body_low:
            if not re.search(r"\b(?:security|encrypt|24x7|uptime|availab)\b", body_low):
                return "Performance"
        if re.search(r"\b(?:encrypt|confidential|secure\s+access|sha[- ]?\d*|tls|ssl|privacy|security|mfa|multi-factor|password\s+polic|firewall|audit\s+trail|compliance|regulatory)\b", body_low):
            return "Security"
        if re.search(r"\b(?:24\s*[x\*×]\s*7|uptime|availability|availab|fault\s*toleran|recover|disaster|backup|reversib|airborne|injury|safety)\b", body_low):
            return "Availability" if re.search(r"\b(?:24|availab|uptime)\b", body_low) else "Reliability/Safety"
        if re.search(r"\b(?:intuitive|easy\s+to|wcag|usability|accessibility|disabilit|multilingual|arabic|english|cultural|hijri|political|neutral)\b", body_low):
            return "Usability"
        if re.search(r"\b(?:architecture|extensib|plug-?in|maintainab|portab|reusab|documentation|diagnostic|health\s+check)\b", body_low):
            return "Maintainability"
        if re.search(r"\b(?:browser|chrome|firefox|\bie\b|multi-?platform|compatib|operating\s+system|windows|java|php|postgresql|mysql|linux|docker)\b", body_low):
            return "Compatibility/Platform"
        if re.search(r"\b(?:processor|ram|hard\s+disk|nic|lan\s+or\s+wan|internet\s+connection|client-server|must\s+run|must\s+comply)\b", body_low):
            return "Constraint"
        return "Quality Attribute"

    # Special case: pure security/encryption statements without behavioral auth feature focus
    if re.search(r"\b(?:encrypt|aes|tls|ssl|confidential\s+data|secure\s+access)\b", body_low) and not re.search(r"\b(?:authenticate\s+users?|log\s*in|register)\b", body_low):
        return "Non-Functional", "Security"

    # Special case: hardware / software / comms platform & technical constraints
    if re.match(r"^(?:operating\s+system|processor|ram|hard\s+disk|nic)\s*:", body_low):
        return "Non-Functional", "Constraint"
    if re.search(
        r"\b(?:must|shall|should)\s+(?:run|operate|be\s+(?:hosted|deployed|built|written|implemented)|execute)\s+(?:on|under|using|with|in)\b"
        r".*\b(?:postgresql|mysql|mariadb|oracle|sql\s*server|sqlite|mongodb|redis|linux|ubuntu|windows|macos|docker|kubernetes|aws|gcp|azure|python|java|node\.?js|php|\.net)\b",
        body_low,
    ):
        return "Non-Functional", "Constraint"
    if re.search(r"\b(?:client-server\s+architecture|run\s+php\s+application|commonly\s+used\s+browser|lan\s+or\s+wan|windows\s*7|java\s+development|full\s+internet\s+connection|24\s*[x\*]\s*7\s+availability|24x7\s+times|uptime|concurrent\s+users|response\s+time)\b", body_low):
        return "Non-Functional", infer_nfr_subtype()

    # Explicit field validation rules (e.g. T1..T110 / F1..F49) -> Functional (Data Input / Validation)
    if re.search(r"\b(?:displays?\s+an?\s+error|shows?\s+an?\s+error|cannot\s+be\s+blank|are\s+not\s+allowed|first\s+character\s+cannot|is\s+required)\b", body_low) and not nfr_matches:
        return "Functional", "Validation"

    # Quantitative SLA / performance / rate / error-rate targets when sentence specifies HOW WELL
    if nfr_matches and (len(func_matches) == 0 or CONSTRAINT_LEADING_RE.match(body_low) or "performance" in sec_low or "non-functional" in sec_low or "nonfunctional" in sec_low or "quality" in sec_low or "safety" in sec_low or "design constraints" in sec_low or "robustness" in sec_low):
        # Distinguish "The system shall respond within 2 seconds" (pure latency SLA) or "verify credentials within 250ms" vs "selects buy button then cart screen opens"
        if any(k in body_low for k in ("cart", "buy button", "bill", "login page", "registration form")):
            return "Functional", "Interface"
        return "Non-Functional", infer_nfr_subtype()

    # Pure response latency / concurrency statements even in generic sections
    if re.search(r"\bshall\s+(?:respond|complete|execute|process\s+(?:within|under))\b.*\b\d+(?:\.\d+)?\s*(?:ms|milliseconds?|seconds?)\b", body_low) or re.search(r"\bsupport\s+[\d,]+\s+concurrent\s+users\b", body_low) or re.search(r"\bmaintain\s+\d+(?:\.\d+)?%\s+availability\b", body_low):
        return "Non-Functional", infer_nfr_subtype()

    # Section-level tie-breaker ONLY when no clear functional interaction cues exist
    nfr_sec_cues = (
        "non-functional", "nonfunctional", "performance", "security", "safety",
        "quality", "constraints", "hardware interface", "software interface",
        "communication interface", "communications interface", "reliability",
        "availability", "maintainability", "portability", "usability",
        "accessibility", "compliance", "cultural", "political", "operational",
        "throughput", "scalability", "response time", "fault tolerance",
        "disaster recovery", "backup", "documentation",
    )
    if not func_matches and any(k in sec_low for k in nfr_sec_cues):
        return "Non-Functional", infer_nfr_subtype()

    if any(k in body_low for k in ("intuitive", "easy to understand", "wcag", "user-friendly", "flexible service based architecture", "better component design", "acceptable speed")):
        return "Non-Functional", infer_nfr_subtype()

    if func_matches:
        return "Functional", ("Interface" if "interface" in sec_low or "screen" in body_low or "page" in body_low or "form" in body_low else "Core Functionality")

    if any(k in sec_low for k in nfr_sec_cues):
        return "Non-Functional", infer_nfr_subtype()

    return "Functional", "Core Functionality"


# ---------------------------------------------------------------------------
# Deduplication & Evidence Grounding Helpers
# ---------------------------------------------------------------------------

def _norm_for_cmp(text: str) -> str:
    """Normalizes text to lowercase alphanumeric tokens stripping IDs/numbering prefixes."""
    s = re.sub(r"^(?:[\*\-\[\(•◦]+\s*)*(?:[A-Z]{1,6}(?:[-_][A-Z0-9]+)*[-_]?\d+[A-Za-z0-9\.]*|[FT]\d+(?:\.\d+)*|\(\s*[ivx]+\s*\)|\d+\s*\)\.?|\d+\.)\s*[:\-–—]?\s*", "", text.strip(), flags=re.I)
    s = re.sub(r"[^a-z0-9\s]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def _cand_sort_key(item: Dict[str, Any]) -> Tuple[int, int, str]:
    """
    Deterministic sort key for requirement candidates before canonical ID assignment.
    Stably orders candidates by: (page, source_order, normalized_body).
    Preserves exact chronological document flow while guaranteeing determinism.
    """
    page_val = item.get("page")
    page_int = int(page_val) if page_val is not None else 999999
    order_val = item.get("source_order")
    order_int = int(order_val) if order_val is not None else 999999
    norm_txt = _norm_for_cmp(str(item.get("text") or ""))
    return (page_int, order_int, norm_txt)


def _text_similarity(a: str, b: str) -> float:
    na, nb = _norm_for_cmp(a), _norm_for_cmp(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = set(na.split()), set(nb.split())
    jacc = len(ta & tb) / max(1, len(ta | tb))
    if jacc < 0.65:
        return jacc
    seq = difflib.SequenceMatcher(None, na, nb).ratio()
    return max(jacc, seq)


def _section_specificity_score(section: str, orig_id: Optional[str]) -> int:
    """Scores specificity so body sections win over overview/intro duplicates during dedup."""
    sec_low = (section or "").lower()
    score = 0
    if orig_id:
        score += 3
    if any(k in sec_low for k in ("3.", "4.", "5.", "6.", "specific", "functional", "non-functional", "performance", "interface", "technical", "safety", "security", "table")):
        score += 4
    if any(k in sec_low for k in ("overall description", "overview", "introduction")):
        score -= 2
    return score


def _clean_original_id(raw_id: Optional[str]) -> Optional[str]:
    if not raw_id:
        return None
    cleaned = raw_id.strip().rstrip(" .:-–—]")
    return cleaned or None


def infer_implementation_phase(
    text: str,
    conventions: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    """
    Detects RFC/IEEE requirement level / implementation phase without dropping
    SHOULD or MAY requirements (e.g., Phase 1 SHALL, Phase 2 SHOULD, Phase 3+ MAY).
    """
    conv = conventions or {}
    if re.search(r"\b(?:SHALL\s+NOT|SHALL)\b", text) or re.search(r"\bmust\b", text, re.I):
        if "SHALL" in conv:
            desc = conv["SHALL"]
            m_p = re.search(r"(Phase\s*\d+)", desc, re.I)
            return f"{m_p.group(1).title()} (SHALL)" if m_p else "Phase 1 (SHALL)"
        if re.search(r"\bSHALL\b", text):
            return "Phase 1 (SHALL)"
    if re.search(r"\bSHOULD\b", text):
        if "SHOULD" in conv:
            desc = conv["SHOULD"]
            m_p = re.search(r"(Phase\s*\d+)", desc, re.I)
            return f"{m_p.group(1).title()} (SHOULD)" if m_p else "Phase 2 (SHOULD)"
        return "Phase 2 (SHOULD)"
    if re.search(r"\bMAY\b", text):
        if "MAY" in conv:
            desc = conv["MAY"]
            m_p = re.search(r"(Phase\s*\d+(?:\s+or\s+later|\+)?)", desc, re.I)
            return f"{m_p.group(1).capitalize()} (MAY)" if m_p else "Phase 3+ (MAY)"
        return "Phase 3+ (MAY)"
    if re.search(r"\bshall\b", text, re.I):
        return "Mandatory (shall)"
    if re.search(r"\bshould\b", text, re.I):
        return "Recommended (should)"
    return None


def infer_granular_category(req_type: str, sub_type: Optional[str], section: str = "") -> str:
    """Maps a requirement into granular categories while maintaining FR/NFR compatibility."""
    sub_l = (sub_type or "").lower()
    sec_l = (section or "").lower()
    if "interface" in sub_l or "external interface" in sec_l or "interface requirement" in sec_l:
        return "Interface"
    if "security" in sub_l or "privacy" in sub_l or "security" in sec_l:
        return "Security"
    if "performance" in sub_l or "scalab" in sub_l or "throughput" in sub_l or "response time" in sec_l:
        return "Performance"
    if "data" in sec_l and req_type == "Non-Functional":
        return "Data"
    if "constraint" in sub_l or "compatibility" in sub_l or "constraint" in sec_l:
        return "Constraint"
    return req_type


_DISTINCT_ENTITY_GROUPS = [
    {"job seeker", "job seekers", "candidate", "candidates", "applicant", "applicants"},
    {"employer", "employers", "company", "recruiter", "recruiters"},
    {"administrator", "administrators", "admin", "admins"},
    {"customer", "customers", "buyer", "buyers"},
    {"vendor", "vendors", "seller", "sellers", "merchant", "merchants"},
    {"external job site", "external job sites", "third-party job", "job portal"},
]


def _actors_or_targets_conflict(text_a: str, text_b: str) -> bool:
    """
    Prevents merging distinct functional requirements that differ in primary actor,
    role, or numeric threshold (e.g., job seeker profiles vs employer profiles).
    """
    al, bl = text_a.lower(), text_b.lower()
    for group in _DISTINCT_ENTITY_GROUPS:
        a_in = any(term in al for term in group)
        b_in = any(term in bl for term in group)
        if a_in != b_in:
            # Verify they aren't simply restating same requirement across complementary roles only when OTHER group appears in counterpart
            other_in_a = any(t in al for og in _DISTINCT_ENTITY_GROUPS if og is not group for t in og)
            other_in_b = any(t in bl for og in _DISTINCT_ENTITY_GROUPS if og is not group for t in og)
            if other_in_a or other_in_b:
                return True
    nums_a = re.findall(r"\b\d+(?:\.\d+)?\b", al)
    nums_b = re.findall(r"\b\d+(?:\.\d+)?\b", bl)
    if nums_a and nums_b and nums_a != nums_b:
        return True
    return False


def validate_extracted_requirements(
    requirements: List[ExtractedRequirement],
) -> Tuple[List[ExtractedRequirement], List[ExtractedRequirement]]:
    """
    Pre-storage / pre-response validation gate checking that every confirmed requirement
    has non-empty grounded text, valid classification, complete non-heading body, and source traceability.
    Returns (validated_requirements, rejected_requirements).
    """
    valid: List[ExtractedRequirement] = []
    rejected: List[ExtractedRequirement] = []
    for req in requirements:
        txt = (req.requirement_text or "").strip()
        sec = (req.source_section or "").strip()
        if not txt or len(txt) < 6 or not sec:
            req_copy = req.model_copy(update={"validation_status": "rejected", "validation_notes": "Empty text or missing source section"})
            rejected.append(req_copy)
            continue
        if req.requirement_type not in ("Functional", "Non-Functional"):
            req_copy = req.model_copy(update={"validation_status": "rejected", "validation_notes": "Invalid requirement_type"})
            rejected.append(req_copy)
            continue
        valid.append(req.model_copy(update={"validation_status": "verified"}))
    return valid, rejected


def _verify_evidence_in_document(req_text: str, evidence_text: Optional[str], doc_norm_lower: str, doc_tokens: set) -> Tuple[bool, float]:
    """
    Verifies an LLM-extracted requirement is grounded in actual document text
    to prevent hallucination or fabrication.
    """
    probe = _norm_for_cmp(evidence_text or req_text)
    if not probe or len(probe) < 8:
        return False, 0.0

    # Check exact normalized substring match
    if probe in doc_norm_lower:
        return True, 1.0

    # Check 5-word n-gram overlap / content token containment
    words = [w for w in probe.split() if len(w) > 2]
    if not words:
        words = probe.split()
    if not words:
        return False, 0.0

    matched = sum(1 for w in words if w in doc_tokens)
    containment = matched / len(words)
    return containment >= 0.60, containment


# ---------------------------------------------------------------------------
# Main Two-Pass Extractor
# ---------------------------------------------------------------------------

class SRSRequirementExtractor:
    """
    Unified Two-Pass Requirement Extractor supporting:
    - Deterministic Two-Pass Mode (zero external API keys required; fast & exact)
    - Live LLM Two-Pass Mode (Gemini / OpenAI / LangChain with grounding validation)
    """

    def __init__(self, llm_client: Optional[BaseLLMClient] = None):
        self.llm_client = llm_client
        self.doc_parser = DocumentParser()

    def extract_from_file(
        self,
        file_path: Union[str, Path],
        temperature: float = 0.0,
        use_cache: bool = True,
    ) -> SRSExtractionResult:
        doc_hash = compute_file_hash(file_path)
        parsed = self.doc_parser.parse_file(Path(file_path))
        return self.extract_from_parsed(
            parsed,
            temperature=temperature,
            use_cache=use_cache,
            doc_hash=doc_hash,
        )

    def extract_from_text(
        self,
        text: str,
        title: str = "Software Requirements Specification",
        source_format: str = "text",
        temperature: float = 0.0,
        use_cache: bool = True,
    ) -> SRSExtractionResult:
        doc_hash = compute_content_hash(text)
        parsed = self.doc_parser.parse_text(text, title=title, source_format=source_format)
        return self.extract_from_parsed(
            parsed,
            temperature=temperature,
            use_cache=use_cache,
            doc_hash=doc_hash,
        )

    def extract_from_parsed(
        self,
        parsed: ParsedDocument,
        temperature: float = 0.0,
        use_cache: bool = True,
        doc_hash: Optional[str] = None,
    ) -> SRSExtractionResult:
        effective_hash = doc_hash or compute_content_hash(parsed.combined_normalized_text or parsed.title)
        use_llm = (
            self.llm_client is not None
            and not isinstance(self.llm_client, MockLLMClient)
        )
        model_name = (
            getattr(self.llm_client, "model_name", "llm_client")
            if use_llm
            else "deterministic_two_pass"
        )
        extraction_config = {
            "temperature": 0.0 if not use_llm else temperature,
            "seed": 42,
            "max_chars": 8500,
        }
        cache_key = make_cache_key(
            document_hash=effective_hash,
            model_name=model_name,
            model_version=getattr(self.llm_client, "model_version", "v1") if use_llm else "v1",
            prompt_version=CURRENT_PROMPT_VERSION,
            pipeline_version=CURRENT_PIPELINE_VERSION,
            extraction_config=extraction_config,
        )

        cache = get_extraction_cache()
        if use_cache:
            hit = cache.get(cache_key)
            if hit is not None:
                cached_res, meta = hit
                res_dict = cached_res.model_dump()
                res_copy = SRSExtractionResult.model_validate(res_dict)
                meta_copy = dict(meta)
                meta_copy["cached"] = True
                meta_copy["cached_at"] = meta.get("cached_at", time.time())
                res_copy.extraction_metadata = meta_copy
                if res_copy.validation_summary:
                    res_copy.validation_summary.extraction_metadata = meta_copy
                return res_copy

        if use_llm:
            result = self._extract_with_llm_two_pass(
                parsed,
                temperature=temperature,
                doc_hash=effective_hash,
                model_name=model_name,
                extraction_config=extraction_config,
            )
        else:
            result = self._extract_deterministic_two_pass(
                parsed,
                doc_hash=effective_hash,
                model_name=model_name,
                extraction_config=extraction_config,
            )

        if use_cache:
            meta = result.extraction_metadata or {
                "document_hash": effective_hash,
                "model_name": model_name,
                "model_version": "v1",
                "prompt_version": CURRENT_PROMPT_VERSION,
                "pipeline_version": CURRENT_PIPELINE_VERSION,
                "extraction_configuration": extraction_config,
                "total_chunks": 1,
                "processed_chunks": 1,
                "functional_requirement_count": result.validation_summary.total_functional if result.validation_summary else 0,
                "non_functional_requirement_count": result.validation_summary.total_non_functional if result.validation_summary else 0,
                "cached": False,
                "cached_at": time.time(),
            }
            cache.put(cache_key, result, meta)

        return result

    # -----------------------------------------------------------------------
    # Deterministic Two-Pass Extraction Pipeline
    # -----------------------------------------------------------------------

    def _extract_deterministic_two_pass(
        self,
        parsed: ParsedDocument,
        doc_hash: Optional[str] = None,
        model_name: str = "deterministic_two_pass",
        extraction_config: Optional[Dict[str, Any]] = None,
    ) -> SRSExtractionResult:
        """
        Multi-Stage Two-Pass Extraction Pipeline:
        - Pass 1: Adaptive candidate extraction from paragraphs, lists, and tables.
        - Pass 2: Section-aware filtering (blocks contextual Purpose/Scope prose),
                  semantic validation, ambiguity flagging, actor-safe dedup,
                  FR/NFR classification, phase extraction, and pre-storage gate.
        """
        raw_candidates: List[Dict[str, Any]] = []
        ambiguous: List[AmbiguousStatement] = []
        doc_struct_type = getattr(parsed, "structure_classification", "semi_structured") or "semi_structured"
        strategy = (
            "identifier_first_structured"
            if doc_struct_type in ("structured", "mixed_format")
            else ("section_aware_semi_structured" if doc_struct_type == "semi_structured" else "prose_unstructured")
        )

        # === PASS 1: Initial Structural & Semantic Candidate Extraction ===
        for el in parsed.elements:
            if el.element_type == "heading":
                continue

            # Skip explicitly non-requirement meta sections unless an explicit REQ tag is present
            has_tag_anywhere = bool(REQ_ID_START_RE.match(el.text.strip()))
            if el.is_excluded_section and not has_tag_anywhere:
                continue
            if el.section_role == "non_requirement_meta" and not has_tag_anywhere:
                continue

            if el.element_type == "table":
                self._pass1_extract_from_table(el, raw_candidates, ambiguous)
            elif el.element_type == "list_item":
                self._pass1_extract_from_list_item(el, raw_candidates, ambiguous)
            else:
                self._pass1_extract_from_paragraph(el, raw_candidates, ambiguous)

        # === PASS 2: Section-Aware Validation, False-Positive Filtering & Dedup ===
        for idx, cand in enumerate(raw_candidates):
            cand.setdefault("source_order", idx)
        validated_candidates: List[Dict[str, Any]] = []
        unsupported_filtered = 0

        for cand in raw_candidates:
            txt = cand["text"].strip()
            sec = cand["section"]
            sec_role = cand.get("section_role", "general")
            orig_id = cand.get("original_id")
            is_table = cand.get("from_table", False)

            ok, reason_or_ambig = self._pass2_validate_candidate(
                txt=txt,
                section=sec,
                section_role=sec_role,
                orig_id=orig_id,
                from_table=is_table,
                has_children=cand.get("has_children", False),
                doc_structure_type=doc_struct_type,
            )
            if ok:
                validated_candidates.append(cand)
            else:
                if reason_or_ambig == "ambiguous":
                    ambiguous.append(
                        AmbiguousStatement(
                            text=txt,
                            reason="Unclear system obligation or bare quality/interface label requiring elaboration.",
                            source_section=sec,
                            source_page=cand.get("page"),
                        )
                    )
                else:
                    unsupported_filtered += 1

        # Deduplicate exact & near-duplicate overlapping statements (preserving distinct roles/entities)
        deduped, dup_count = self._deduplicate_candidates(validated_candidates)
        ambig_deduped = self._deduplicate_ambiguous(ambiguous)

        # Stably sort candidates before canonical ID assignment to ensure deterministic ordering
        deduped.sort(key=_cand_sort_key)

        # Build verified requirements with semantic type, category, source_type, and implementation phase
        extracted: List[ExtractedRequirement] = []
        fr_idx = 0
        nfr_idx = 0
        conventions = getattr(parsed, "conventions", {}) or {}
        for item in deduped:
            sec_for_cls = item.get("section_path") or item["section"]
            req_type, sub_type = classify_requirement_type(
                item["text"],
                section=sec_for_cls,
                lead_in=item.get("lead_in", ""),
            )
            orig_id = _clean_original_id(item.get("original_id"))
            if req_type == "Non-Functional":
                nfr_idx += 1
                canonical_id = f"NFR-{nfr_idx:02d}"
            else:
                fr_idx += 1
                canonical_id = f"FR-{fr_idx:02d}"

            conf = self._estimate_confidence(item["text"], orig_id, item["section_role"], item.get("from_table", False))
            phase = infer_implementation_phase(item["text"], conventions)
            cat = infer_granular_category(req_type, sub_type, sec_for_cls)
            extracted.append(
                ExtractedRequirement(
                    requirement_id=canonical_id,
                    original_id=orig_id,
                    requirement_text=item["text"],
                    requirement_type=req_type,
                    category=cat,
                    sub_type=sub_type,
                    source_section=item["section"],
                    source_page=item.get("page"),
                    source_type=item.get("source_type", "table" if item.get("from_table") else "paragraph"),
                    implementation_phase=phase,
                    confidence=conf,
                    validation_status="verified",
                    evidence_text=item["text"],
                )
            )

        det_meta = {
            "document_hash": doc_hash or compute_content_hash(parsed.combined_normalized_text or parsed.title),
            "model_name": model_name,
            "model_version": "v1",
            "prompt_version": CURRENT_PROMPT_VERSION,
            "pipeline_version": CURRENT_PIPELINE_VERSION,
            "extraction_configuration": extraction_config or {"temperature": 0.0, "seed": 42},
            "total_chunks": 1,
            "processed_chunks": 1,
            "functional_requirement_count": fr_idx,
            "non_functional_requirement_count": nfr_idx,
            "cached": False,
            "cached_at": time.time(),
        }

        return self._build_final_extraction_result(
            parsed=parsed,
            extracted=extracted,
            ambig_deduped=ambig_deduped,
            total_candidates=len(raw_candidates),
            unsupported_filtered=unsupported_filtered,
            dup_count=dup_count,
            pass2_additions=0,
            reclassified_count=0,
            extraction_mode="deterministic_two_pass",
            strategy=strategy,
            extraction_metadata=det_meta,
        )

    def _pass1_extract_from_list_item(
        self,
        el: DocumentElement,
        out: List[Dict[str, Any]],
        ambiguous: List[AmbiguousStatement],
    ) -> None:
        raw = el.text.strip()
        if not raw:
            return

        # Reconstruct parent + bullet children cleanly so requirements ending in ':' are NEVER truncated
        full_text = raw
        if el.bullet_children:
            joined_children = "; ".join(re.sub(r"^[•◦\-\*]\s*", "", c).strip() for c in el.bullet_children if c.strip())
            if joined_children:
                full_text = f"{raw} {joined_children}"

        # Extract optional explicit ID tag from start
        orig_id, body_after_id = _extract_leading_id(full_text)
        # Preserve clean statement text (keep leading tag if part of ID-less bullet? Strip bullet marker only)
        clean_txt = re.sub(r"^[•◦\-\*]\s*", "", body_after_id if orig_id else full_text).strip()
        clean_txt = re.sub(r"\s+", " ", clean_txt)

        # Clean PDF-glued trailing section lead-in / meta commentary (e.g. "future extension.Non-Functional Requirements define...")
        if not el.bullet_children:
            clean_txt = re.sub(
                r"(?<=[.!?])\s*(?:Non-Functional Requirements define system properties.*|Various other .*?:)\s*$",
                "",
                clean_txt,
                flags=re.I,
            ).strip()
            # If the list item ends with an unattached trailing sentence ending in ':', keep only before the trailing lead-in
            if clean_txt.endswith(":") and ". " in clean_txt[:-1]:
                m_split = re.match(r"^(.+?[.!?])\s+[^.!?]+:\s*$", clean_txt)
                if m_split:
                    clean_txt = m_split.group(1).strip()

        out.append({
            "original_id": _clean_original_id(orig_id),
            "text": clean_txt,
            "section": el.section,
            "section_path": el.section_path,
            "section_role": el.section_role,
            "page": el.page,
            "source_type": el.source_type or "list_item",
            "lead_in": el.lead_in_context or "",
            "from_table": False,
            "has_children": bool(el.bullet_children),
        })

    def _pass1_extract_from_paragraph(
        self,
        el: DocumentElement,
        out: List[Dict[str, Any]],
        ambiguous: List[AmbiguousStatement],
    ) -> None:
        txt = re.sub(r"\s+", " ", el.text).strip()
        if not txt or len(txt) < 12:
            return
        # Skip entire explanatory/commentary paragraphs before sentence splitting so trailing sentences
        # don't escape commentary filtering
        if FUTURE_OR_COMMENTARY_START_RE.match(txt) and not REQ_ID_START_RE.match(txt):
            return

        # Check for colon-ended intro followed immediately by inline enumerated items "(i)...(ii)..."
        if re.search(r":\s*\(\s*i\s*\)\s+", txt, re.I):
            parts = re.split(r"(?=\(\s*[ivx]+\s*\)\s+)", txt, flags=re.I)
            for p in parts:
                ps = p.strip()
                if not ps or ps.endswith(":"):
                    continue
                # Strip accidental trailing non-req sentence like "Non-Functional Requirements define..."
                ps = re.sub(r"\s+Non-Functional Requirements define system properties.*$", "", ps, flags=re.I).strip()
                out.append({
                    "original_id": None,
                    "text": ps,
                    "section": el.section,
                    "section_role": el.section_role,
                    "page": el.page,
                    "lead_in": el.lead_in_context or "",
                    "from_table": False,
                    "has_children": False,
                })
            return

        # Check if paragraph starts with an explicit requirement ID (keep multi-sentence body together if cohesive!)
        orig_id, body_after_id = _extract_leading_id(txt)
        if orig_id:
            # Check if multiple explicit IDs concatenated inside same paragraph (e.g. without newlines)
            split_by_ids = re.split(
                r"(?=(?:^|\s)(?:(?:REQ|SYS|SAF|SEC|PERF|FUNC|NFR|FR|SR|IR|CR|BR|PR|SQR|EVA|DEM|REC|OSR|UC)[-_][A-Z0-9\-_]*\d+[A-Za-z0-9\.]*|[FT]\d+(?:\.\d+)*)(?:\s*[:\-–—]|\s+[A-Z]))",
                txt,
            )
            if len([s for s in split_by_ids if s.strip()]) > 1:
                for chunk in split_by_ids:
                    cs = chunk.strip()
                    if not cs:
                        continue
                    cid, cbody = _extract_leading_id(cs)
                    out.append({
                        "original_id": cid,
                        "text": cbody if cid else cs,
                        "section": el.section,
                        "section_role": el.section_role,
                        "page": el.page,
                        "lead_in": el.lead_in_context or "",
                        "from_table": False,
                        "has_children": False,
                    })
                return

            out.append({
                "original_id": orig_id,
                "text": body_after_id,
                "section": el.section,
                "section_role": el.section_role,
                "page": el.page,
                "lead_in": el.lead_in_context or "",
                "from_table": False,
                "has_children": False,
            })
            return

        # Check for single leaf requirement subsection (e.g. 3.1.1 Registration, 3.1.4 Payment, 2.4.5 Processing Limitations)
        # Split sentences cleanly respecting abbreviations ("e.g.", "i.e.", "etc.", "v1.1", "Ms.", "Mr.")
        sentences = _smart_sentence_split(txt)
        if not sentences:
            return

        for s in sentences:
            s_clean = s.strip()
            if not s_clean:
                continue
            sid, sbody = _extract_leading_id(s_clean)
            out.append({
                "original_id": sid,
                "text": sbody if sid else s_clean,
                "section": el.section,
                "section_role": el.section_role,
                "page": el.page,
                "lead_in": el.lead_in_context or "",
                "from_table": False,
                "has_children": False,
            })

    def _pass1_extract_from_table(
        self,
        el: DocumentElement,
        out: List[Dict[str, Any]],
        ambiguous: List[AmbiguousStatement],
    ) -> None:
        headers = [h.strip() for h in (el.table_headers or [])]
        headers_low = [h.lower() for h in headers]
        rows = el.table_rows or []
        if not rows:
            return

        # Detect column roles dynamically (prioritize ID exact/id headers first, NEVER let desc_col collide with id_col)
        id_col = next(
            (idx for idx, h in enumerate(headers_low) if h in ("id", "req id", "req_id", "requirement id", "no", "no.") or ("id" in h and "description" not in h)),
            None,
        )
        desc_col = next(
            (idx for idx, h in enumerate(headers_low) if idx != id_col and any(k in h for k in ("description", "requirement text", "statement", "specification", "teleservice"))),
            None,
        )
        if desc_col is None:
            desc_col = next(
                (idx for idx, h in enumerate(headers_low) if idx != id_col and "requirement" in h),
                None,
            )
        module_col = next(
            (idx for idx, h in enumerate(headers_low) if any(k in h for k in ("module", "feature", "category", "exercise"))),
            None,
        )
        role_col = next(
            (idx for idx, h in enumerate(headers_low) if "role" in h),
            None,
        )

        # Skip workshop quote tables if purely interview quotes ("User statement" in 8/Attachment_0) — or treat carefully:
        if any("user statement" in h for h in headers_low):
            return

        # Skip 2-column menu/list-only tables where 2nd column is completely empty across rows (e.g. Guru99 top box)
        non_empty_cols = sum(1 for c_idx in range(len(headers)) if any(c_idx < len(r) and r[c_idx].strip() for r in rows))
        if non_empty_cols <= 1:
            return

        for row in rows:
            if not any(c.strip() for c in row):
                continue

            # Case 1: Formal ID + Description table (e.g. 3_ONEM: Requirement ID | Description | Release)
            if id_col is not None and desc_col is not None and desc_col < len(row):
                raw_id = row[id_col].strip() if id_col < len(row) else ""
                desc = row[desc_col].strip()
                if not desc or len(desc) < 12:
                    continue
                # Extract genuine ID from noisy ID cell like "OSR-003 See REQ-2015-0626R01"
                clean_id = None
                if raw_id:
                    m_id = REQ_ID_START_RE.match(raw_id)
                    clean_id = m_id.group(1) if m_id else (raw_id if len(raw_id) <= 24 and " " not in raw_id else None)
                out.append({
                    "original_id": _clean_original_id(clean_id),
                    "text": desc,
                    "section": el.section,
                    "section_path": el.section_path,
                    "section_role": el.section_role,
                    "page": el.page,
                    "source_type": "table",
                    "lead_in": el.lead_in_context or "",
                    "from_table": True,
                    "has_children": False,
                })
                continue

            # Case 2: Module/Feature + Description table (e.g. Guru99: Module Name | Applicable Roles | Description)
            if desc_col is not None and desc_col < len(row):
                mod_name = row[module_col].strip() if (module_col is not None and module_col < len(row)) else ""
                desc_cell = row[desc_col].strip()
                if not desc_cell or len(desc_cell) < 15:
                    continue
                # Split multiple role-prefixed clauses inside one cell cleanly ("Customer: ... Manager: ...")
                role_parts = re.split(r"(?=\b(?:Customer|Manager|Administrator|Admin|User|Operator)\s*:)", desc_cell)
                sec_name = f"{el.section} - {mod_name}" if mod_name else el.section
                if len([p for p in role_parts if p.strip()]) >= 2:
                    for rp in role_parts:
                        rps = rp.strip()
                        if len(rps) >= 15 and not rps.endswith(":"):
                            out.append({
                                "original_id": None,
                                "text": rps,
                                "section": sec_name,
                                "section_role": "requirement_bearing",
                                "page": el.page,
                                "lead_in": mod_name,
                                "from_table": True,
                                "has_children": False,
                            })
                else:
                    out.append({
                        "original_id": None,
                        "text": desc_cell,
                        "section": sec_name,
                        "section_role": "requirement_bearing" if mod_name else el.section_role,
                        "page": el.page,
                        "lead_in": mod_name,
                        "from_table": True,
                        "has_children": False,
                    })
                continue

            # Case 3: Headerless / ID-in-col0 two+ column table (e.g. T1 | Customer Id - Customer ID is required)
            row_joined = " ".join(c.strip() for c in row if c.strip())
            if len(row_joined) >= 15:
                rid, rbody = _extract_leading_id(row_joined)
                if rid or STRONG_NORMATIVE_RE.search(row_joined) or CAPABILITY_OR_OBLIGATION_RE.search(row_joined):
                    out.append({
                        "original_id": rid,
                        "text": rbody if rid else row_joined,
                        "section": el.section,
                        "section_role": el.section_role,
                        "page": el.page,
                        "lead_in": el.lead_in_context or "",
                        "from_table": True,
                        "has_children": False,
                    })

    def _pass2_validate_candidate(
        self,
        txt: str,
        section: str,
        section_role: str,
        orig_id: Optional[str],
        from_table: bool,
        has_children: bool,
        doc_structure_type: str = "semi_structured",
    ) -> Tuple[bool, str]:
        """
        Determines whether a candidate is a genuine requirement, non-requirement false
        positive, or ambiguous statement using section-aware semantic validation.
        Returns (keep_as_requirement: bool, status_reason: str).
        """
        s = re.sub(r"\s+", " ", txt).strip()
        if not s:
            return False, "empty"

        # Clean leading enumeration markers only for semantic checks
        s_body = re.sub(r"^(?:\(\s*[ivx]+\s*\)|\d+\s*\)\.?|\d+\.)\s*", "", s, flags=re.I).strip()
        low = s_body.lower()
        sec_low = (section or "").lower()

        # 1. Hard reject: TOC, URLs, pure punctuation, diagram symbols, commentary prefixes
        if TOC_LINE_RE.search(s):
            return False, "toc"
        if FUTURE_OR_COMMENTARY_START_RE.match(s_body):
            return False, "commentary"
        if META_SUBJECT_RE.match(s_body) and not orig_id:
            return False, "meta_prose"
        if any(bp in low for bp in BOILERPLATE_PHRASES) and not orig_id:
            return False, "boilerplate"
        if s.rstrip("* ").endswith(":") and not has_children:
            return False, "incomplete_leadin"

        alpha_words = [w for w in s_body.split() if re.search(r"[A-Za-z]", w)]

        # Reject numbered section sub-headers that look like list items (e.g. "1) Technical Constraints", "2) Server Infrastructure")
        if re.match(r"^\d+\)\s+[A-Z][A-Za-z\s/&\-]+$", s) and len(alpha_words) <= 5 and not re.search(r"\b(?:shall|must|should|required)\b", low):
            return False, "category_label"

        # 1b. Allow short concrete interface/hardware/platform specs BEFORE uppercase checks (e.g. "RAM:2 GB")!
        is_concrete_spec_kv = bool(re.match(r"^(?:operating\s+system|processor|ram|hard\s+disk|nic)\s*:", low)) or "java development toolkit" in low
        is_ui_screen_item = (
            "interface requirement" in sec_low
            and re.match(r"^\d+\s*\)\.", s)
            and 2 <= len(alpha_words) <= 25
        )
        if is_concrete_spec_kv or is_ui_screen_item:
            return True, "valid_interface_or_constraint"

        # Reject bare diagram tokens, legal all-caps blocks, or E-R uppercase field lists
        if s_body.isupper() and len(s_body) < 120 and not orig_id:
            return False, "diagram_or_legal_caps"
        if any(k in sec_low for k in ("diagram", "context analysis", "e-r ", "er diagram", "change management")):
            if not orig_id:
                return False, "design_diagram_or_process"

        # Bare quality attribute keyword(s) in Non-Functional section (e.g. "•Security", "Reliability, Availability, Maintainability, Portability.")
        bare_parts = [p.strip() for p in re.split(r"[,;/&\s]+|\band\b|\bor\b", low.rstrip(". ")) if p.strip()]
        _quality_nouns = {
            "security", "reliability", "maintainability", "portability", "extensibility",
            "reusability", "compatibility", "availability", "scalability", "usability",
            "performance", "efficiency", "correctness", "safety", "privacy", "testability",
            "interoperability", "modifiability", "robustness", "resource", "utilization",
        }
        if 1 <= len(bare_parts) <= 8 and all(w in _quality_nouns for w in bare_parts):
            return False, "ambiguous"

        # 3. Minimum viable text length (allows short concrete items like "(ii) 24X7 availability.")
        if len(s_body) < 15 and not orig_id:
            return False, "too_short"

        # Check bare 24x7 availability or similar short quantitative NFR
        if re.search(r"\b24\s*[x\*×]\s*7\s+availab", low):
            return True, "valid_short_nfr"

        # 4. Require semantic signal: explicit ID OR normative/capability/quantitative indicator
        has_norm = bool(STRONG_NORMATIVE_RE.search(s_body))
        has_cap = bool(CAPABILITY_OR_OBLIGATION_RE.search(s_body))
        has_quant_nfr = bool(QUANTITATIVE_NFR_RE.search(s_body))
        has_subj = bool(re.search(r"\b(?:system|application|software|module|server|oss|smirk|frog|onem2m|user|customer|administrator|admin|manager|client|vendor|patient|driver|component|interface|account|password|customer\s+id|description|data|connection|files?|uploads?|payments?|cart|platform|employer|job\s+seeker)\b", low))

        if orig_id:
            if len(alpha_words) < 3:
                return False, "ambiguous"
            return True, "valid_explicit_id"

        if from_table and (has_norm or has_cap or has_quant_nfr):
            return True, "valid_table_row"

        # Section-Aware Rule: Contextual intro sections (Purpose, Scope, Overview, Product Perspective,
        # Intended Audience, User Characteristics, Background) provide context — NOT confirmed requirements
        # unless the document itself is completely unstructured prose lacking formal requirement sections.
        if section_role in ("contextual_intro", "narrative_intro"):
            if doc_structure_type != "unstructured":
                return False, "contextual_intro_section"
            if any(k in sec_low for k in ("assumption", "overview", "perspective", "user char", "actor", "problem statement", "existing system", "current system", "background", "motivation", "overall description", "product scope", "solution vision", "project vision", "intended audience")):
                return False, "non_req_narrative_section"
            if has_norm and has_subj:
                return True, "valid_unstructured_intro_obligation"
            return False, "intro_background"

        # Constraint / Operating Environment / External Interface sections: evaluate semantically!
        # Require explicit obligation/constraint/modal/protocol requirement; reject passive environment descriptions & bare component names.
        if section_role == "constraint_or_interface":
            is_env_desc = any(k in sec_low for k in ("operating environment", "technical environment", "user environment"))
            if is_env_desc:
                if has_norm or is_concrete_spec_kv:
                    return True, "valid_environment_constraint"
                return False, "descriptive_operating_environment"
            if has_norm or is_concrete_spec_kv or is_ui_screen_item or re.search(r"\bshould\s+(?:be\s+connected|support|not\s+exceed|provide|maintain)\b", low):
                return True, "valid_constraint_or_interface"
            if has_quant_nfr and (has_subj or has_cap or re.search(r"\b(?:support|work\s+on|require|implement|based\s+on)\b", low)):
                return True, "valid_constraint_or_interface"
            return False, "descriptive_environment_or_label"

        # In requirement-bearing sections, validate genuine obligation or specification (reject pure prose descriptions)
        if section_role == "requirement_bearing":
            if has_norm or has_cap or has_quant_nfr:
                if not re.match(r"^(?:this\s+section|in\s+this\s+mode\s+the\s+user\s+may)", low):
                    return True, "valid_req_section"
            if s_body[0].islower() and not re.match(r"^(?:e\.g\.|i\.e\.)", s_body):
                return False, "fragment"
            return False, "no_obligation"

        # General / unknown sections: require both normative/capability/constraint signal AND system/user subject
        if (has_norm or has_quant_nfr or (has_cap and has_subj)) and len(alpha_words) >= 4:
            if s_body[0].islower():
                return False, "fragment"
            return True, "valid_general"

        return False, "no_signal"

    def _deduplicate_candidates(
        self,
        candidates: List[Dict[str, Any]],
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        Removes exact and near-identical semantic duplicates while never merging
        distinct IDs or requirements involving different domain actors/targets/thresholds.
        """
        kept: List[Dict[str, Any]] = []
        removed = 0

        for cand in candidates:
            dup_idx: Optional[int] = None
            for i, prev in enumerate(kept):
                cand_id = cand.get("original_id")
                prev_id = prev.get("original_id")
                if cand_id and prev_id and cand_id.upper() != prev_id.upper():
                    continue
                sim = _text_similarity(cand["text"], prev["text"])
                if sim < 0.86:
                    continue
                # Guard: never falsely dedup distinct actors ("job seeker" vs "employer") or numeric thresholds unless nearly verbatim
                if sim < 0.96 and _actors_or_targets_conflict(cand["text"], prev["text"]):
                    continue
                dup_idx = i
                break

            if dup_idx is None:
                kept.append(cand)
            else:
                removed += 1
                prev = kept[dup_idx]
                prev_score = _section_specificity_score(prev["section"], prev.get("original_id"))
                cand_score = _section_specificity_score(cand["section"], cand.get("original_id"))
                if cand_score > prev_score or (cand_score == prev_score and len(cand["text"]) > len(prev["text"])):
                    kept[dup_idx] = cand

        return kept, removed

    def _deduplicate_ambiguous(self, items: List[AmbiguousStatement]) -> List[AmbiguousStatement]:
        """Consolidates consecutive bare quality keyword bullets into clean ambiguous statements."""
        if not items:
            return []
        out: List[AmbiguousStatement] = []
        bare_kw_buf: List[AmbiguousStatement] = []

        def flush_bare() -> None:
            if not bare_kw_buf:
                return
            if len(bare_kw_buf) == 1:
                out.append(bare_kw_buf[0])
            else:
                joined = ", ".join(b.text.lstrip("•◦-* ").strip() for b in bare_kw_buf)
                out.append(
                    AmbiguousStatement(
                        text=joined,
                        reason="Bare quality attribute keywords listed without specific system obligations, thresholds, or verifiable criteria.",
                        source_section=bare_kw_buf[0].source_section,
                        source_page=bare_kw_buf[0].source_page,
                    )
                )
            bare_kw_buf.clear()

        for it in items:
            words = it.text.lstrip("•◦-* ").strip().split()
            if len(words) <= 2:
                if bare_kw_buf and bare_kw_buf[-1].source_section != it.source_section:
                    flush_bare()
                bare_kw_buf.append(it)
            else:
                flush_bare()
                if not any(_text_similarity(it.text, prev.text) >= 0.90 for prev in out):
                    out.append(it)
        flush_bare()
        return out

    def _estimate_confidence(
        self,
        text: str,
        orig_id: Optional[str],
        section_role: str,
        from_table: bool,
    ) -> float:
        conf = 0.78
        if orig_id:
            conf += 0.12
        if STRONG_NORMATIVE_RE.search(text):
            conf += 0.06
        if section_role == "requirement_bearing" or from_table:
            conf += 0.04
        return round(min(0.99, conf), 2)

    # -----------------------------------------------------------------------
    # Live LLM Two-Pass Extraction Pipeline
    # -----------------------------------------------------------------------

    def _extract_chunk_fallback(
        self,
        chunk_text: str,
        parsed: ParsedDocument,
    ) -> List[Dict[str, Any]]:
        """Recovers candidates from a specific chunk deterministically if LLM fails on it."""
        det = self._extract_deterministic_two_pass(parsed)
        norm_chunk = _norm_for_cmp(chunk_text)
        recovered: List[Dict[str, Any]] = []
        for req in det.requirements:
            norm_r = _norm_for_cmp(req.requirement_text)
            if norm_r and (norm_r in norm_chunk or _text_similarity(req.requirement_text, chunk_text) > 0.6):
                recovered.append({
                    "original_id": req.original_id,
                    "text": req.requirement_text,
                    "req_type": req.requirement_type,
                    "sub_type": req.sub_type,
                    "section": req.source_section,
                    "section_role": "requirement_bearing",
                    "page": req.source_page,
                    "confidence": req.confidence,
                    "evidence_text": req.evidence_text or req.requirement_text,
                })
        return recovered

    def _extract_with_llm_two_pass(
        self,
        parsed: ParsedDocument,
        temperature: float = 0.0,
        doc_hash: Optional[str] = None,
        model_name: str = "llm_client",
        extraction_config: Optional[Dict[str, Any]] = None,
    ) -> SRSExtractionResult:
        """
        Executes true LLM Two-Pass Extraction & Validation:
        - Pass 1: Context-preserving chunk-by-chunk LLM extraction (strict JSON).
        - Pass 2: Grounding verification (anti-hallucination), deterministic gap
                  cross-check (anti-missed requirements), LLM Pass 2 validation &
                  reclassification audit, and semantic deduplication.
        """
        chunks = build_context_chunks(parsed, max_chars=8500)
        if not chunks:
            return self._extract_deterministic_two_pass(
                parsed,
                doc_hash=doc_hash,
                model_name=model_name,
                extraction_config=extraction_config,
            )

        doc_norm_lower = _norm_for_cmp(parsed.combined_normalized_text)
        doc_tokens = set(doc_norm_lower.split())

        pass1_items: List[Dict[str, Any]] = []
        pass1_ambiguous: List[AmbiguousStatement] = []
        unsupported_filtered = 0
        total_chunks = len(chunks)
        processed_chunks = 0

        # === PASS 1: Chunked LLM Contextual Extraction ===
        for c_idx, chunk in enumerate(chunks, start=1):
            prompt = EXTRACTION_PASS1_USER_TEMPLATE.format(
                doc_title=parsed.title,
                domain_summary=parsed.domain_summary or f"Software Requirements Specification for {parsed.title}",
                chunk_text=chunk,
            )
            try:
                raw_resp = self.llm_client.generate_text(
                    system_prompt=EXTRACTION_PASS1_SYSTEM_PROMPT,
                    user_prompt=prompt,
                    temperature=temperature,
                    max_tokens=8192,
                    seed=42,
                )
                data = extract_json_from_response(raw_resp)
                reqs_list = data.get("requirements", []) if isinstance(data, dict) else []
                ambig_list = data.get("ambiguous_statements", []) if isinstance(data, dict) else []

                for r in reqs_list:
                    if not isinstance(r, dict):
                        continue
                    r_text = normalize_text(str(r.get("requirement_text", ""))).strip()
                    if not r_text or len(r_text) < 8:
                        continue
                    ev = normalize_text(str(r.get("evidence_text") or "")).strip() or None
                    grounded, overlap = _verify_evidence_in_document(r_text, ev, doc_norm_lower, doc_tokens)
                    if not grounded:
                        logger.warning("Filtered ungrounded LLM extraction (overlap=%.2f): %s", overlap, r_text[:80])
                        unsupported_filtered += 1
                        continue

                    raw_type = str(r.get("requirement_type", "Functional")).strip().lower()
                    req_type = "Non-Functional" if ("non" in raw_type or raw_type == "nfr") else "Functional"
                    src_sec = str(r.get("source_section") or "General Requirements").strip()
                    src_page = r.get("source_page")
                    try:
                        src_page = int(src_page) if src_page is not None else None
                    except (TypeError, ValueError):
                        src_page = None
                    try:
                        conf = max(0.0, min(1.0, float(r.get("confidence", 0.9))))
                    except (TypeError, ValueError):
                        conf = 0.9

                    pass1_items.append({
                        "original_id": (str(r.get("original_id")).strip() if r.get("original_id") else None),
                        "text": r_text,
                        "req_type": req_type,
                        "sub_type": (str(r.get("sub_type")).strip() if r.get("sub_type") else None),
                        "section": src_sec,
                        "section_role": "general",
                        "page": src_page,
                        "confidence": conf,
                        "evidence_text": ev or r_text,
                    })

                for a in ambig_list:
                    if isinstance(a, dict) and a.get("text"):
                        sp = a.get("source_page")
                        try:
                            sp = int(sp) if sp is not None else None
                        except (TypeError, ValueError):
                            sp = None
                        pass1_ambiguous.append(
                            AmbiguousStatement(
                                text=normalize_text(str(a["text"])).strip(),
                                reason=str(a.get("reason", "Ambiguous statement.")).strip(),
                                source_section=str(a.get("source_section") or "").strip() or None,
                                source_page=sp,
                            )
                        )
                processed_chunks += 1
            except Exception as exc:
                logger.warning("LLM extraction failed on chunk %d/%d (%s); recovering chunk candidates deterministically.", c_idx, total_chunks, exc)
                chunk_recovered = self._extract_chunk_fallback(chunk, parsed)
                pass1_items.extend(chunk_recovered)
                processed_chunks += 1

        if not pass1_items:
            return self._extract_deterministic_two_pass(
                parsed,
                doc_hash=doc_hash,
                model_name=model_name,
                extraction_config=extraction_config,
            )

        for idx, it in enumerate(pass1_items):
            it.setdefault("source_order", idx)

        # === PASS 2A: Full LLM Validation & Reclassification Audit (batched) ===
        reclassified_count = 0
        batch_size = 60
        for b_start in range(0, len(pass1_items), batch_size):
            b_end = min(b_start + batch_size, len(pass1_items))
            audit_slice = pass1_items[b_start:b_end]
            try:
                audit_payload = [
                    {
                        "index": b_start + idx,
                        "original_id": it.get("original_id"),
                        "requirement_type": it["req_type"],
                        "source_section": it["section"],
                        "requirement_text": it["text"],
                    }
                    for idx, it in enumerate(audit_slice)
                ]
                p2_prompt = EXTRACTION_PASS2_USER_TEMPLATE.format(
                    count=len(audit_payload),
                    doc_title=parsed.title,
                    candidates_json=json.dumps(audit_payload, indent=2),
                )
                p2_raw = self.llm_client.generate_text(
                    system_prompt=EXTRACTION_PASS2_SYSTEM_PROMPT,
                    user_prompt=p2_prompt,
                    temperature=0.0,
                    max_tokens=4096,
                    seed=42,
                )
                p2_data = extract_json_from_response(p2_raw)
                remove_idxs = set(int(x) for x in p2_data.get("remove_indices", []) if isinstance(x, int) or str(x).isdigit())
                dup_idxs = set(int(x) for x in p2_data.get("duplicate_indices", []) if isinstance(x, int) or str(x).isdigit())

                for rc in p2_data.get("reclassify", []):
                    if isinstance(rc, dict) and "index" in rc:
                        try:
                            ridx = int(rc["index"])
                            if 0 <= ridx < len(pass1_items):
                                new_t = "Non-Functional" if "non" in str(rc.get("requirement_type", "")).lower() else "Functional"
                                if pass1_items[ridx]["req_type"] != new_t:
                                    pass1_items[ridx]["req_type"] = new_t
                                    reclassified_count += 1
                        except (TypeError, ValueError):
                            pass

                drop_all = remove_idxs | dup_idxs
                if drop_all:
                    pass1_items = [it for i, it in enumerate(pass1_items) if i not in drop_all]
                    unsupported_filtered += len(remove_idxs)
            except Exception as exc:
                logger.warning("LLM Pass 2 audit call failed on batch %d..%d (%s); continuing.", b_start, b_end, exc)

        # === PASS 2B: Deterministic Completeness Gap-Check & Dedup ===
        det_res = self._extract_deterministic_two_pass(
            parsed,
            doc_hash=doc_hash,
            model_name=model_name,
            extraction_config=extraction_config,
        )
        pass2_additions = 0
        for dr in det_res.requirements:
            # Recover explicit tagged requirements or high-confidence requirements missed by LLM
            already_covered = any(
                (dr.original_id and ex.get("original_id") and dr.original_id.upper() == ex["original_id"].upper())
                or _norm_for_cmp(dr.requirement_text) == _norm_for_cmp(ex["text"])
                or _text_similarity(dr.requirement_text, ex["text"]) >= 0.75
                for ex in pass1_items
            )
            if not already_covered and (dr.original_id or dr.confidence >= 0.88):
                pass1_items.append({
                    "original_id": dr.original_id,
                    "text": dr.requirement_text,
                    "req_type": dr.requirement_type,
                    "sub_type": dr.sub_type,
                    "section": dr.source_section,
                    "section_role": "requirement_bearing",
                    "page": dr.source_page,
                    "confidence": dr.confidence,
                    "evidence_text": dr.requirement_text,
                })
                pass2_additions += 1

        # Semantic Deduplication
        deduped, dup_count = self._deduplicate_candidates(pass1_items)

        # Deterministic sorting before canonical sequential ID assignment
        deduped.sort(key=_cand_sort_key)

        # Final meaning-based classification authority & sequential ID assignment
        final_reqs: List[ExtractedRequirement] = []
        fr_idx = 0
        nfr_idx = 0
        conventions = getattr(parsed, "conventions", {}) or {}
        for item in deduped:
            # Deterministic semantic classifier is the authoritative ground truth for type
            det_rtype, det_sub = classify_requirement_type(item["text"], section=item["section"])
            rtype = det_rtype
            if not item.get("sub_type"):
                item["sub_type"] = det_sub
            orig_id = _clean_original_id(item.get("original_id"))
            if rtype == "Non-Functional":
                nfr_idx += 1
                cid = f"NFR-{nfr_idx:02d}"
            else:
                fr_idx += 1
                cid = f"FR-{fr_idx:02d}"
            phase = infer_implementation_phase(item["text"], conventions)
            cat = infer_granular_category(rtype, item.get("sub_type"), item["section"])
            final_reqs.append(
                ExtractedRequirement(
                    requirement_id=cid,
                    original_id=orig_id,
                    requirement_text=item["text"],
                    requirement_type=rtype,
                    category=cat,
                    sub_type=item.get("sub_type"),
                    source_section=item["section"],
                    source_page=item.get("page"),
                    source_type=item.get("source_type", "paragraph"),
                    implementation_phase=phase,
                    confidence=round(float(item.get("confidence", 0.9)), 2),
                    validation_status="verified",
                    evidence_text=item.get("evidence_text") or item["text"],
                )
            )

        ambig_deduped = self._deduplicate_ambiguous(pass1_ambiguous or det_res.ambiguous_statements)
        llm_meta = {
            "document_hash": doc_hash or compute_content_hash(parsed.combined_normalized_text or parsed.title),
            "model_name": model_name,
            "model_version": getattr(self.llm_client, "model_version", "v1") if self.llm_client else "v1",
            "prompt_version": CURRENT_PROMPT_VERSION,
            "pipeline_version": CURRENT_PIPELINE_VERSION,
            "extraction_configuration": extraction_config or {"temperature": temperature, "seed": 42},
            "total_chunks": total_chunks,
            "processed_chunks": processed_chunks,
            "functional_requirement_count": fr_idx,
            "non_functional_requirement_count": nfr_idx,
            "cached": False,
            "cached_at": time.time(),
        }

        return self._build_final_extraction_result(
            parsed=parsed,
            extracted=final_reqs,
            ambig_deduped=ambig_deduped,
            total_candidates=len(pass1_items) + unsupported_filtered + dup_count,
            unsupported_filtered=unsupported_filtered,
            dup_count=dup_count,
            pass2_additions=pass2_additions,
            reclassified_count=reclassified_count,
            extraction_mode="llm_two_pass",
            strategy=f"llm_contextual_{getattr(parsed, 'structure_classification', 'semi_structured')}",
            extraction_metadata=llm_meta,
        )

    def _build_final_extraction_result(
        self,
        parsed: ParsedDocument,
        extracted: List[ExtractedRequirement],
        ambig_deduped: List[AmbiguousStatement],
        total_candidates: int,
        unsupported_filtered: int,
        dup_count: int,
        pass2_additions: int,
        reclassified_count: int,
        extraction_mode: str,
        strategy: str,
        extraction_metadata: Optional[Dict[str, Any]] = None,
    ) -> SRSExtractionResult:
        """Applies final pre-storage validation gate and builds traceability + quality report."""
        validated_reqs, gate_rejected = validate_extracted_requirements(extracted)
        total_rejected = unsupported_filtered + len(gate_rejected)

        cat_counts: Dict[str, int] = {}
        phase_counts: Dict[str, int] = {}
        missing_source_count = 0
        fr_count = 0
        nfr_count = 0

        for r in validated_reqs:
            if r.requirement_type == "Non-Functional":
                nfr_count += 1
            else:
                fr_count += 1
            cat_counts[r.category] = cat_counts.get(r.category, 0) + 1
            p_key = r.implementation_phase or "Unspecified"
            phase_counts[p_key] = phase_counts.get(p_key, 0) + 1
            if not r.source_section or r.source_section == "General Requirements":
                if parsed.source_format == "pdf":
                    missing_source_count += 1

        other_cat_count = sum(
            cnt for k, cnt in cat_counts.items() if k not in ("Functional", "Non-Functional")
        )

        notes: List[str] = []
        if parsed.source_format == "pdf":
            if any(
                "diagram" in el.section.lower() or "analysis models" in el.section.lower()
                for el in parsed.elements
            ):
                notes.append("Document contains visual diagram appendices (Use Case/DFD/ER); graphical-only nodes cannot be reliably extracted without diagram labels.")
        if getattr(parsed, "ocr_status", "not_needed") == "unavailable_graceful":
            notes.append("Scanned image-only pages detected without a local OCR engine; skipped non-extractable images gracefully.")
        elif getattr(parsed, "ocr_pages", []):
            notes.append(f"Applied OCR recovery on scanned PDF page(s): {parsed.ocr_pages}.")
        if ambig_deduped:
            notes.append(f"Flagged {len(ambig_deduped)} ambiguous or underspecified statements separately.")

        status = "Requires Manual Review" if (ambig_deduped or getattr(parsed, "ocr_status", "not_needed") == "unavailable_graceful") else "Verified"
        conventions = getattr(parsed, "conventions", {}) or {}
        sections_tree = getattr(parsed, "sections_tree", []) or []
        doc_struct_payload = {
            "document_name": parsed.title,
            "structure_type": getattr(parsed, "structure_classification", "semi_structured"),
            "conventions": conventions,
            "sections": sections_tree,
        }

        return SRSExtractionResult(
            document_title=parsed.title,
            requirements=validated_reqs,
            ambiguous_statements=ambig_deduped,
            validation_summary=ExtractionValidationSummary(
                total_functional=fr_count,
                total_non_functional=nfr_count,
                total_other_categories=other_cat_count,
                total_extracted=len(validated_reqs),
                total_candidates=max(total_candidates, len(validated_reqs) + total_rejected + dup_count),
                total_rejected=total_rejected,
                total_ambiguous=len(ambig_deduped),
                duplicates_removed=dup_count,
                unsupported_filtered=unsupported_filtered,
                pass2_additions=pass2_additions,
                reclassified_count=reclassified_count,
                missing_source_count=missing_source_count,
                document_structure_type=getattr(parsed, "structure_classification", "semi_structured"),
                extraction_strategy=strategy,
                extraction_mode=extraction_mode,
                completeness_status=status,
                category_breakdown=cat_counts,
                phase_breakdown=phase_counts,
                ocr_status=getattr(parsed, "ocr_status", "not_needed"),
                ocr_pages=getattr(parsed, "ocr_pages", []),
                notes=notes,
                extraction_metadata=extraction_metadata,
            ),
            domain_summary=parsed.domain_summary,
            glossary=parsed.glossary,
            surrounding_requirements=[f"{r.requirement_id}: {r.requirement_text}" for r in validated_reqs[:15]],
            document_structure=doc_struct_payload,
            conventions=conventions,
            extraction_metadata=extraction_metadata,
        )


# ---------------------------------------------------------------------------
# Text Splitting & ID Helpers
# ---------------------------------------------------------------------------

def _extract_leading_id(text: str) -> Tuple[Optional[str], str]:
    """
    Extracts an explicit requirement tag from the start of a statement without
    misclassifying inline prose cross-references (e.g., 'SYS-ML-REQ2 motivates...').
    Returns (original_id_or_None, remaining_or_full_text).
    """
    s = text.strip()
    m = REQ_ID_START_RE.match(s)
    if m:
        tag = m.group(1).upper()
        sep_slice = s[len(m.group(0)) - 1:]
        raw_after = s[m.end():]
        rest = raw_after.lstrip(" :.-–—]*").strip()
        # Reject lowercase prose cross-references ("SYS-ML-REQ2 motivates ...", "SYS-ML-REQ1 uses ...")
        # when there is NO explicit delimiter (:, -, ], )) immediately separating ID from body!
        delim_segment = s[s.find(tag) + len(tag):m.end()]
        has_explicit_delim = any(ch in delim_segment for ch in (":", "-", "–", "—", ")", "]"))
        if not has_explicit_delim and rest and rest[0].islower():
            return None, s
        if rest and len(rest) >= 8:
            return tag, rest
        return tag, s
    return None, s


def _smart_sentence_split(text: str) -> List[str]:
    """
    Splits prose into sentences while protecting abbreviations ('e.g.', 'i.e.',
    'etc.', 'vs.', 'Mr.', 'v1.1', 'No.') and decimal/version numbers.
    """
    protected = text
    abbr_replacements = [
        (r"\be\.g\.", "e_g_DOT"),
        (r"\bi\.e\.", "i_e_DOT"),
        (r"\betc\.", "etc_DOT"),
        (r"\bvs\.", "vs_DOT"),
        (r"\bMr\.", "Mr_DOT"),
        (r"\bMs\.", "Ms_DOT"),
        (r"\bDr\.", "Dr_DOT"),
        (r"\bNo\.", "No_DOT"),
        (r"\bv(\d+)\.", r"v\1_DOT"),
    ]
    for pat, repl in abbr_replacements:
        protected = re.sub(pat, repl, protected)

    # Split at genuine sentence boundaries (. ! ?) followed by Capital or Tag/Digit, even without space if PDF missed space ("Cash.We", "internet.It")
    parts = re.split(r"(?<=[.!?])(?:\s+|(?=[A-Z]))(?=[A-Z0-9\-\*\(])", protected)

    restored: List[str] = []
    for p in parts:
        val = p
        val = val.replace("e_g_DOT", "e.g.").replace("i_e_DOT", "i.e.").replace("etc_DOT", "etc.").replace("vs_DOT", "vs.").replace("Mr_DOT", "Mr.").replace("Ms_DOT", "Ms.").replace("Dr_DOT", "Dr.").replace("No_DOT", "No.")
        val = re.sub(r"\bv(\d+)_DOT", r"v\1.", val)
        val = val.strip()
        if val:
            restored.append(val)
    return restored
