"""
tests/test_extraction_pipeline.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Comprehensive unit and regression tests for the improved SRS document parser
and Two-Pass Requirement Extraction pipeline across PDF, DOCX, Markdown, Text,
and Live LLM two-pass modes.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from typing import List

import pytest

PKG_DIR = Path(__file__).resolve().parent.parent
if str(PKG_DIR) not in sys.path:
    sys.path.insert(0, str(PKG_DIR))

from sqam_analyzer.llm_provider import BaseLLMClient
from srs_evolution.document_parser import DocumentParser
from srs_evolution.extractor import SRSRequirementExtractor, classify_requirement_type


SRS_VERSIONS_DIR = PKG_DIR / "srs doc versions"


class _StubLiveLLMClient(BaseLLMClient):
    """
    Deterministic live-LLM simulator (does NOT inherit MockLLMClient)
    to exercise Pass 1 contextual extraction, evidence grounding,
    Pass 2 audit (remove/reclassify), and Pass 2B deterministic recovery.
    """

    def __init__(self, pass1_payload: dict, pass2_payload: dict):
        self.pass1_payload = pass1_payload
        self.pass2_payload = pass2_payload
        self.calls: List[dict] = []

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        seed: Optional[int] = 42,
        **kwargs: Any,
    ) -> str:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "seed": seed,
            }
        )
        if "PASS 2" in system_prompt.upper() or "PASS 2" in user_prompt.upper() or "candidates_json" in system_prompt.lower() or "CANDIDATE EXTRACTED REQUIREMENTS" in user_prompt:
            return json.dumps(self.pass2_payload)
        return json.dumps(self.pass1_payload)


# ---------------------------------------------------------------------------
# 1. Semantic FR vs NFR Classification Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,misleading_section,expected_type",
    [
        # Functional requirements (WHAT the system does)
        ("The system shall allow users to register.", "Non-Functional Requirements", "Functional"),
        ("The system shall authenticate users using their credentials.", "Quality Constraints", "Functional"),
        ("The system shall generate a monthly report.", "Performance Specifications", "Functional"),
        ("The system shall allow administrators to manage user accounts.", "General Constraints", "Functional"),
        # Non-Functional requirements (HOW WELL it performs / constraints)
        ("The system shall respond within 2 seconds.", "Functional Requirements", "Non-Functional"),
        ("The system shall encrypt sensitive user information.", "Functional Requirements", "Non-Functional"),
        ("The system shall support 1,000 concurrent users.", "System Features", "Non-Functional"),
        ("The system shall maintain 99.9% availability.", "Functional Features", "Non-Functional"),
        # Constraints & Compatibility under generic headings
        ("The backend database must run on PostgreSQL 15 or newer.", "3. System Behavior", "Non-Functional"),
        ("When a status request is received via the communication interface, the system shall provide the current operational status within 5 seconds.", "3.1 Status Commands", "Non-Functional"),
    ],
)
def test_semantic_fr_nfr_classification_ignores_misleading_headings(text, misleading_section, expected_type):
    req_type, _sub_type = classify_requirement_type(text, section=misleading_section)
    assert req_type == expected_type


# ---------------------------------------------------------------------------
# 2. DOCX Extraction (Headings, Tables, Nested Bullets, Non-Reqs)
# ---------------------------------------------------------------------------


def test_docx_extraction_preserves_tables_nested_bullets_and_filters_noise():
    docx = pytest.importorskip("docx")

    doc = docx.Document()
    doc.add_heading("Smart Clinic Appointment System SRS", level=1)
    doc.add_heading("1. Introduction", level=2)
    doc.add_paragraph(
        "This document describes the background and high-level vision for modernizing outpatient scheduling."
    )
    doc.add_heading("1.3 Definitions and Acronyms", level=2)
    doc.add_paragraph("EHR: Electronic Health Record used to maintain patient medical histories.")

    # Revision history metadata table (must be skipped)
    meta_tbl = doc.add_table(rows=2, cols=3)
    meta_tbl.rows[0].cells[0].text = "Version"
    meta_tbl.rows[0].cells[1].text = "Date"
    meta_tbl.rows[0].cells[2].text = "Author"
    meta_tbl.rows[1].cells[0].text = "1.0"
    meta_tbl.rows[1].cells[1].text = "2026-01-10"
    meta_tbl.rows[1].cells[2].text = "Architect"

    doc.add_heading("3. Specific Requirements", level=2)
    doc.add_paragraph("FR-01: The system shall support exporting patient records in multiple formats, including:")
    doc.add_paragraph("CSV for spreadsheet auditing", style="List Bullet")
    doc.add_paragraph("PDF for patient discharge summaries", style="List Bullet")

    # Requirements table mixing FR and NFR
    req_tbl = doc.add_table(rows=4, cols=3)
    req_tbl.rows[0].cells[0].text = "Req ID"
    req_tbl.rows[0].cells[1].text = "Requirement Description"
    req_tbl.rows[0].cells[2].text = "Notes"

    req_tbl.rows[1].cells[0].text = "CLN-FR-02"
    req_tbl.rows[1].cells[1].text = "The system shall send SMS appointment reminders 24 hours before the visit."
    req_tbl.rows[1].cells[2].text = "Notification module"

    req_tbl.rows[2].cells[0].text = "CLN-NFR-01"
    req_tbl.rows[2].cells[1].text = "All API endpoints shall respond in under 500 ms for 95% of requests."
    req_tbl.rows[2].cells[2].text = "Latency SLA"

    req_tbl.rows[3].cells[0].text = "CLN-NFR-02"
    req_tbl.rows[3].cells[1].text = "The platform shall encrypt sensitive patient health data using AES-256 at rest."
    req_tbl.rows[3].cells[2].text = "Security"

    # Hardware/Software constraint in plain section
    doc.add_heading("4. Operating Constraints", level=2)
    doc.add_paragraph("The web application shall support Chromium 120+ and Firefox 122+ browsers.")

    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        doc.save(str(tmp_path))
        extractor = SRSRequirementExtractor()
        result = extractor.extract_from_file(tmp_path)

        texts = [r.requirement_text for r in result.requirements]
        orig_ids = [r.original_id for r in result.requirements]

        # Glossary & background intro & revision table must NOT become requirements
        assert not any("Electronic Health Record" in t for t in texts)
        assert not any("high-level vision" in t for t in texts)
        assert not any("Architect" in t for t in texts)

        # Glossary should be captured into context
        assert "EHR" in result.glossary

        # Nested colon + bullet requirement preserved intact without losing bullets
        fr01 = next(r for r in result.requirements if r.original_id == "FR-01")
        assert "CSV" in fr01.requirement_text and "PDF" in fr01.requirement_text
        assert fr01.requirement_type == "Functional"

        # Table rows extracted & accurately classified
        assert "CLN-FR-02" in orig_ids
        assert "CLN-NFR-01" in orig_ids
        assert "CLN-NFR-02" in orig_ids

        by_orig = {r.original_id: r for r in result.requirements if r.original_id}
        assert by_orig["CLN-FR-02"].requirement_type == "Functional"
        assert by_orig["CLN-NFR-01"].requirement_type == "Non-Functional"
        assert by_orig["CLN-NFR-02"].requirement_type == "Non-Functional"

        # Operating constraint captured
        assert any("Chromium 120+" in t for t in texts)
        con_req = next(r for r in result.requirements if "Chromium 120+" in r.requirement_text)
        assert con_req.requirement_type == "Non-Functional"
    finally:
        tmp_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# 3. Completeness, Filtering, Abbreviations, Ambiguity & Deduplication
# ---------------------------------------------------------------------------


def test_deterministic_two_pass_filtering_abbreviations_dedup_and_ambiguous():
    srs_text = """
# Autonomous Dispatch Platform SRS

## Table of Contents
1. Introduction .......................... 1
2. Functional Requirements ............... 2

## 1.1 Background and Objectives
The dispatch project aims to modernize fleet logistics across metropolitan zones.
This system is intended to provide a unified portal for regional managers.

## 1.3 Definitions
SLA: Service Level Agreement defining maximum response latency.

## 1.4 Assumptions
It is assumed that drivers carry GPS-enabled mobile phones with active cellular service.

## 3. Functional Requirements
REQ-DSP-01: The system shall export dispatch manifests in structured formats (e.g., CSV, JSON, and PDF) on operator request.
REQ-DSP-02: When an ambulance enters a geofence, the dispatcher UI shall highlight the vehicle status within 1 second.
Rationale: Fast visual feedback avoids dispatching duplicate emergency units.
For example, an operator may inspect live telemetry streams during peak hours.

## 3.1 Duplicate Repeat Section
The system shall export dispatch manifests in structured formats (e.g., CSV, JSON, and PDF) on operator request.

## 4. Non-Functional Requirements
Reliability, Availability, Maintainability, Portability.
"""
    extractor = SRSRequirementExtractor()
    result = extractor.extract_from_text(srs_text, title="Autonomous Dispatch SRS", source_format="markdown")

    texts = [r.requirement_text for r in result.requirements]

    # Exactly 2 real requirements should survive (duplicates & non-requirements stripped)
    assert result.validation_summary.total_extracted == 2
    assert result.validation_summary.duplicates_removed >= 1

    # Abbreviations "e.g., CSV, JSON, and PDF" did NOT split mid-sentence
    dsp01 = next(r for r in result.requirements if r.original_id == "REQ-DSP-01")
    assert "e.g., CSV, JSON, and PDF" in dsp01.requirement_text
    assert dsp01.requirement_type == "Functional"
    assert dsp01.requirement_id == "FR-01"

    # REQ-DSP-02 correctly classified as Non-Functional despite section "3. Functional Requirements"
    dsp02 = next(r for r in result.requirements if r.original_id == "REQ-DSP-02")
    assert dsp02.requirement_type == "Non-Functional"
    assert dsp02.requirement_id == "NFR-01"

    # Non-requirements excluded
    for forbidden in ("modernize fleet logistics", "SLA:", "assumed that drivers", "Rationale:", "For example"):
        assert not any(forbidden in t for t in texts)

    # Bare quality attribute keyword list flagged as ambiguous instead of false positive or silent drop
    assert any("Reliability, Availability" in a.text for a in result.ambiguous_statements)


# ---------------------------------------------------------------------------
# 4. Live LLM Two-Pass Extraction, Anti-Hallucination & Audit Validation
# ---------------------------------------------------------------------------


def test_live_llm_two_pass_grounding_audit_and_deterministic_gap_recovery():
    doc_text = """
# Payment Gateway SRS

## 3. Core Requirements
REQ-PAY-01: The system shall validate cardholder CVV and expiration date before authorizing transactions.
REQ-PAY-02: The payment API shall process authorization requests within 300 milliseconds under normal load.
REQ-MISSED-99: Administrators must be able to revoke compromised API keys immediately.
"""
    # Simulate an imperfect LLM Pass 1:
    # - Extracts REQ-PAY-01 (good)
    # - Extracts REQ-PAY-02 misclassified as Functional (to be fixed in Pass 2!)
    # - Hallucinates a fake blockchain requirement with zero grounding in doc_text (filtered!)
    # - Misses REQ-MISSED-99 completely (recovered in Pass 2B deterministic gap check!)
    pass1_json = {
        "requirements": [
            {
                "requirement_id": "FR-01",
                "original_id": "REQ-PAY-01",
                "requirement_text": "The system shall validate cardholder CVV and expiration date before authorizing transactions.",
                "requirement_type": "Functional",
                "sub_type": "Core Functionality",
                "source_section": "3. Core Requirements",
                "source_page": 1,
                "confidence": 0.96,
                "evidence_text": "The system shall validate cardholder CVV and expiration date before authorizing transactions.",
            },
            {
                "requirement_id": "FR-02",
                "original_id": "REQ-PAY-02",
                "requirement_text": "The payment API shall process authorization requests within 300 milliseconds under normal load.",
                "requirement_type": "Functional",
                "sub_type": "Performance",
                "source_section": "3. Core Requirements",
                "source_page": 1,
                "confidence": 0.94,
                "evidence_text": "The payment API shall process authorization requests within 300 milliseconds under normal load.",
            },
            {
                "requirement_id": "FR-99",
                "original_id": None,
                "requirement_text": "The gateway shall settle cryptocurrency invoices over Solana mainnet blocks.",
                "requirement_type": "Functional",
                "sub_type": "Core Functionality",
                "source_section": "3. Core Requirements",
                "source_page": 1,
                "confidence": 0.70,
                "evidence_text": "settle cryptocurrency invoices over Solana mainnet blocks",
            },
        ],
        "ambiguous_statements": [],
    }
    pass2_json = {
        "remove_indices": [],
        "duplicate_indices": [],
        "reclassify": [
            {
                "index": 1,
                "requirement_type": "Non-Functional",
                "reason": "300 milliseconds latency constraint describes system performance.",
            }
        ],
        "completeness_notes": "Reclassified REQ-PAY-02 to Non-Functional.",
    }

    stub_llm = _StubLiveLLMClient(pass1_json, pass2_json)
    extractor = SRSRequirementExtractor(llm_client=stub_llm)
    result = extractor.extract_from_text(doc_text, title="Payment Gateway SRS", source_format="markdown", use_cache=False)

    # Verified two LLM calls executed with high token limits
    assert len(stub_llm.calls) == 2
    assert stub_llm.calls[0]["max_tokens"] == 8192
    assert stub_llm.calls[1]["max_tokens"] == 4096

    assert result.validation_summary.extraction_mode == "llm_two_pass"
    # Hallucinated Solana requirement filtered out by evidence grounding
    assert result.validation_summary.unsupported_filtered >= 1
    assert not any("Solana" in r.requirement_text for r in result.requirements)

    # Pass 2 audit reclassified REQ-PAY-02 to Non-Functional
    assert result.validation_summary.reclassified_count == 1
    by_orig = {r.original_id: r for r in result.requirements}
    assert by_orig["REQ-PAY-01"].requirement_type == "Functional"
    assert by_orig["REQ-PAY-02"].requirement_type == "Non-Functional"

    # Pass 2B recovered REQ-MISSED-99 skipped by LLM Pass 1
    assert "REQ-MISSED-99" in by_orig
    assert result.validation_summary.pass2_additions >= 1


# ---------------------------------------------------------------------------
# 5. Real Workspace SRS Dataset Regression Tests (Skipped if Data Absent)
# ---------------------------------------------------------------------------


def test_real_dataset_3_onem_multipage_pdf_tables():
    pdf_path = SRS_VERSIONS_DIR / "3_ONEM" / "TS-0002-Requirements-V5_1_0_CL.pdf"
    if not pdf_path.exists():
        pytest.skip("3_ONEM sample PDF not present")

    t0 = time.perf_counter()
    result = SRSRequirementExtractor().extract_from_file(pdf_path)
    elapsed = time.perf_counter() - t0

    assert elapsed < 15.0, f"PDF parsing took too long ({elapsed:.2f}s)"
    assert result.validation_summary.total_extracted >= 150
    assert result.validation_summary.total_functional > 50
    assert result.validation_summary.total_non_functional > 10


def test_real_dataset_15_modal_less_table_ids_not_lost_or_deduped():
    pdf_path = SRS_VERSIONS_DIR / "15" / "SRS_v1.pdf"
    if not pdf_path.exists():
        pytest.skip("15/SRS_v1.pdf not present")

    result = SRSRequirementExtractor().extract_from_file(pdf_path)
    orig_ids = {r.original_id for r in result.requirements if r.original_id}

    assert result.validation_summary.total_extracted >= 80
    # Distinct table IDs like F1..F10 must remain separate and not falsely merged
    assert {"F1", "F2", "F3", "F4"}.issubset(orig_ids)


def test_real_dataset_2_smirk_markdown_html_tables():
    md_path = SRS_VERSIONS_DIR / "2_SMIRK" / "System Requirements Specification (3).md"
    if not md_path.exists():
        pytest.skip("2_SMIRK Markdown SRS not present")

    result = SRSRequirementExtractor().extract_from_file(md_path)
    orig_ids = {r.original_id for r in result.requirements if r.original_id}

    assert result.validation_summary.total_extracted >= 13
    assert {"SYS-SAF-REQ1", "SYS-ML-REQ1", "SYS-ML-REQ2", "SYS-PER-REQ1", "SYS-ROB-REQ1"}.issubset(orig_ids)
    assert result.validation_summary.total_functional >= 5
    assert result.validation_summary.total_non_functional >= 5
