"""
tests/test_reference_srs_benchmark.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Permanent regression suite validating the Multi-Stage SRS Extraction Engine against:
- Reference Document A: Online Shopping System (samplesrs4.pdf)
- Reference Document B: AI-Driven Job Matching Platform (samplesrs3.pdf)
- Section-aware Purpose/Scope filtering vs General Constraints preservation
- Old vs New Precision / Recall / F1 evaluation
- Actor-conflict deduplication & graceful OCR fallback
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PKG_DIR = Path(__file__).resolve().parent.parent
if str(PKG_DIR) not in sys.path:
    sys.path.insert(0, str(PKG_DIR))

from srs_evolution.document_parser import DocumentParser, _try_ocr_page_text
from srs_evolution.extraction_benchmark import (
    JMP_CORE_EXPECTED_REQUIREMENTS,
    JMP_FORBIDDEN_NON_REQUIREMENTS,
    OSS_EXPECTED_REQUIREMENTS,
    OSS_FORBIDDEN_NON_REQUIREMENTS,
    compare_old_vs_new_pipeline,
    evaluate_predictions_against_truth,
    legacy_naive_extract,
)
from srs_evolution.extractor import SRSRequirementExtractor, validate_extracted_requirements
from srs_evolution.models import ExtractedRequirement


SAMPLESRS4_CANDIDATES = [
    Path(r"C:/Users/aksha/Downloads/samplesrs4.pdf"),
    Path(r"C:/Users/aksha/.gemini/antigravity/brain/181207b9-9c89-49f1-91bd-79f332964ac2/.user_uploaded/media_1795786855325_39c4d623.pdf"),
]
SAMPLESRS3_PATH = Path(r"C:/Users/aksha/Downloads/samplesrs3.pdf")


def _find_existing_path(candidates) -> Path | None:
    for c in candidates:
        if c.exists():
            return c
    return None


# ---------------------------------------------------------------------------
# 1. Self-Contained Offline Section-Aware & Convention Tests (Always Run)
# ---------------------------------------------------------------------------


def test_section_aware_excludes_purpose_and_scope_while_keeping_constraints():
    """
    Reproduces exact failure cases reported in Online Shopping System SRS:
    - 1.1 Purpose & 1.2 Scope must be contextual only, NOT confirmed FRs.
    - 1.3 Definitions must be glossary only.
    - 2.5 General Constraints must still be evaluated and kept as Non-Functional/Constraint.
    - 3.1.1-3.1.6 & 3.2 requirements (without FR/NFR tags or SHALL) must be extracted.
    """
    oss_md = """
# Software Requirement Specification for Online Shopping System (OSS)

## 1. Introduction
### 1.1 Purpose
The Online Shopping System (OSS) for electronics item shop web application is intended to provide complete solutions for vendors as well as customers.
The administration module will enable a system administrator to approve and reject requests for new shops and maintain various lists of shop categories.

### 1.2 Scope
This system allows the customers to maintain their cart for add or remove the product over the internet.

### 1.3 Definitions
OSS: Online Shopping System
SRS: Software Requirement Specification
GUI: Graphical User Interface

## 2. Overall Description
### 2.5 General Constraints
A full internet connection is required for OSS.

### 2.6 Assumptions and Dependencies
Working of OSS need Internet Connection.

## 3. Specific Requirements
### 3.1 Functional Requirements
#### 3.1.1 Registration
If customer wants to buy the product then he/she must be registered, unregistered user cannot go to the shopping cart.

#### 3.1.2 Login
Customer logins to the system by entering valid user id and password for the shopping.

#### 3.1.3 Changes to Cart
Changes to cart means the customer after login or registration can make order or cancel order of the product from the shopping cart.

#### 3.1.4 Payment
In this system we are dealing the mode of payment by Cash. We will extend this to credit card, debit card etc in the future.

#### 3.1.5 Logout
After ordering or surfing for the product customer has to logout.

#### 3.1.6 Report Generation
After ordering for the product, the system will sent one copy of the bill to the customer's Email-address and another one for the system database.

### 3.2 Non-Functional Requirements
(i) Secure access to consumer's confidential data.
(ii) 24X7 availability.
(iii) Better component design to get better performance at peak time.
(iv) Flexible service based architecture will be highly desirable for future extension.
"""
    ext = SRSRequirementExtractor()
    result = ext.extract_from_text(oss_md, title="Online Shopping System", source_format="markdown")

    texts = [r.requirement_text.lower() for r in result.requirements]
    sections = [r.source_section.lower() for r in result.requirements]

    # Assert Purpose, Scope, Definitions, Assumptions NEVER leak as requirements
    assert not any("administration module will enable" in t for t in texts)
    assert not any("allows the customers to maintain their cart" in t for t in texts)
    assert not any("graphical user interface" in t for t in texts)
    assert not any("purpose" in s or "scope" in s or "definitions" in s for s in sections)

    # Assert General Constraints kept and classified as Non-Functional
    con = next(r for r in result.requirements if "full internet connection" in r.requirement_text.lower())
    assert con.requirement_type == "Non-Functional"

    # Assert ALL 6 functional modules from 3.1 are extracted as Functional
    for phrase in (
        "must be registered",
        "customer logins",
        "changes to cart",
        "mode of payment by cash",
        "customer has to logout",
        "one copy of the bill",
    ):
        match = next((r for r in result.requirements if phrase in r.requirement_text.lower()), None)
        assert match is not None, f"Missing functional requirement matching '{phrase}'"
        assert match.requirement_type == "Functional"

    # Assert ALL 4 non-functional statements in 3.2 are extracted as Non-Functional
    for phrase in ("confidential data", "24x7 availability", "better component design", "flexible service based architecture"):
        match = next((r for r in result.requirements if phrase in r.requirement_text.lower()), None)
        assert match is not None, f"Missing NFR matching '{phrase}'"
        assert match.requirement_type == "Non-Functional"

    # Verify New vs Old Precision/Recall improvement on contextual noise
    parsed = DocumentParser().parse_text(oss_md, title="OSS", source_format="markdown")
    old_res = legacy_naive_extract(parsed)
    assert any("administration module will enable" in r["text"].lower() for r in old_res)


def test_structured_srs_preserves_phase_conventions_ids_and_distinct_actors():
    """
    Validates Document B behaviors offline:
    - Conventions table (SHALL=Phase 1, SHOULD=Phase 2, MAY=Phase 3) is parsed into metadata
      and NEVER leaked as requirement rows.
    - Requirements tables preserve FR/NFR/IR/DR/SR identifiers & phase metadata.
    - Similar actor requirements (job seekers vs employers) are NOT falsely deduped.
    """
    jmp_md = """
# AI-Driven Job Matching Platform SRS

## 1. Introduction
### 1.1 Purpose
This Software Requirements Specification (SRS) document provides a comprehensive description of the AI-Driven Job Matching Platform.

### 1.2 Document Conventions
| Term | Description |
|---|---|
| SHALL | Refers to a mandatory requirement that must be fulfilled during Phase 1 of platform development. |
| SHOULD | Indicates a requirement that will take place in phase 2 of development. |
| MAY | Refers to a requirement anticipated for Phase 3 or subsequent phases. |

## 3. System Features and Functional Requirements
### 3.1 User Management
| ID | Requirement |
|---|---|
| FR-01 | The system SHALL allow job seekers to edit their profiles. |
| FR-02 | The system SHALL allow employers to edit their company profiles. |
| FR-23 | The system SHOULD issue a unique API key or token to each partner. |
| FR-99 | The system MAY support predictive career path modeling in future releases. |

## 4. External Interface Requirements
| ID | Requirement |
|---|---|
| IR-01 | The system SHALL expose RESTful JSON APIs for external job portals. |
| SR-01 | The platform SHALL encrypt all API credentials with TLS 1.3 and SHA-256 hashing. |
| DR-01 | The database SHALL retain audit logs for at least 3 years. |

## 6.5 Appendix B: Issues List
1) Hosting Decision: Final decision on hosting approach (on-premises, cloud, or hybrid).
"""
    ext = SRSRequirementExtractor()
    res = ext.extract_from_text(jmp_md, title="AI-Driven Job Matching Platform", source_format="markdown")

    assert "SHALL" in res.conventions
    assert "SHOULD" in res.conventions
    assert "MAY" in res.conventions

    by_orig = {r.original_id: r for r in res.requirements if r.original_id}
    assert {"FR-01", "FR-02", "FR-23", "FR-99", "IR-01", "SR-01", "DR-01"}.issubset(by_orig.keys())

    # Neither job seeker nor employer profile requirement was dropped by dedup
    assert "job seekers" in by_orig["FR-01"].requirement_text.lower()
    assert "employers" in by_orig["FR-02"].requirement_text.lower()
    assert res.validation_summary.duplicates_removed == 0

    # Phases preserved across SHALL, SHOULD, and MAY
    assert "Phase 1" in (by_orig["FR-01"].implementation_phase or "")
    assert "Phase 2" in (by_orig["FR-23"].implementation_phase or "")
    assert "Phase 3" in (by_orig["FR-99"].implementation_phase or "")

    # Conventions & Issues appendix must NOT leak
    texts = [r.requirement_text.lower() for r in res.requirements]
    assert not any("refers to a mandatory requirement" in t for t in texts)
    assert not any("final decision on hosting" in t for t in texts)
    assert not any("comprehensive description" in t for t in texts)


def test_pre_storage_validator_and_graceful_ocr_fallback():
    reqs = [
        ExtractedRequirement(
            requirement_id="FR-01",
            requirement_text="The system shall authenticate users via OAuth2.",
            requirement_type="Functional",
            source_section="3.1 Login",
            source_page=2,
        ),
        ExtractedRequirement(
            requirement_id="FR-02",
            requirement_text="bad",
            requirement_type="Functional",
            source_section="",
            source_page=1,
        ),
    ]
    valid, rejected = validate_extracted_requirements(reqs)
    assert len(valid) == 1
    assert valid[0].validation_status == "verified"
    assert len(rejected) == 1
    assert rejected[0].validation_status == "rejected"

    # Simulated scanned page failing pixmap/OCR degrades cleanly without raising
    fake_page = SimpleNamespace(get_pixmap=lambda **_kw: (_ for _ in ()).throw(RuntimeError("No image")))
    txt, status = _try_ocr_page_text(fake_page)
    assert txt == ""
    assert status == "unavailable_graceful"


# ---------------------------------------------------------------------------
# 2. Full Reference PDF Regression & Precision/Recall/F1 Benchmarks
# ---------------------------------------------------------------------------


def test_benchmark_document_a_online_shopping_system_pdf():
    p4 = _find_existing_path(SAMPLESRS4_CANDIDATES)
    if not p4:
        pytest.skip("samplesrs4.pdf not found in local fixtures")

    comparison = compare_old_vs_new_pipeline(
        file_path=p4,
        benchmark_name="Document A: Online Shopping System (samplesrs4.pdf)",
        expected_specs=OSS_EXPECTED_REQUIREMENTS,
        forbidden_patterns=OSS_FORBIDDEN_NON_REQUIREMENTS,
    )
    old_m = comparison["old_pipeline"]
    new_m = comparison["new_pipeline"]

    # Must extract 100% of verified OSS requirements with ZERO forbidden leaks
    assert new_m.recall == 1.0, f"Missed OSS items: {new_m.missed_keys}"
    assert new_m.precision >= 0.95
    assert not new_m.forbidden_leaks, f"Forbidden non-requirements leaked: {new_m.forbidden_leaks}"

    # Must measurably beat old baseline on Precision, Recall, F1, and Forbidden Leaks
    assert new_m.precision > old_m.precision
    assert new_m.recall >= old_m.recall
    assert new_m.f1_score > old_m.f1_score
    assert len(old_m.forbidden_leaks) > 0


def test_benchmark_document_b_job_matching_platform_pdf():
    if not SAMPLESRS3_PATH.exists():
        pytest.skip("samplesrs3.pdf not found in Downloads")

    ext = SRSRequirementExtractor()
    result = ext.extract_from_file(SAMPLESRS3_PATH)

    # Check ID preservation across all 50 pages
    fr_origs = {r.original_id for r in result.requirements if r.original_id and r.original_id.startswith("FR-")}
    nfr_origs = {r.original_id for r in result.requirements if r.original_id and r.original_id.startswith("NFR-")}
    # 172 non-empty FR rows (FR-47 and FR-48 are empty in source PDF) and 162 NFR rows
    assert len(fr_origs) == 172
    assert len(nfr_origs) == 162

    # Check multi-line sub-bullet completeness on FR-03
    fr03 = next(r for r in result.requirements if r.original_id == "FR-03")
    assert "Level 1:" in fr03.requirement_text and "Level 2:" in fr03.requirement_text and "Level 3" in fr03.requirement_text

    # Check Phase 2 SHOULD preservation (count >= 45)
    phase2 = [r for r in result.requirements if r.implementation_phase and "Phase 2" in r.implementation_phase]
    assert len(phase2) >= 45

    # Compare Precision / Recall / F1 against legacy baseline
    parsed = DocumentParser().parse_file(SAMPLESRS3_PATH)
    old_m = evaluate_predictions_against_truth(
        benchmark_name="Document B: AI-Driven Job Matching Platform",
        pipeline_name="Legacy Naive Extractor",
        predicted_records=legacy_naive_extract(parsed),
        expected_specs=JMP_CORE_EXPECTED_REQUIREMENTS,
        forbidden_patterns=JMP_FORBIDDEN_NON_REQUIREMENTS,
    )
    new_m = evaluate_predictions_against_truth(
        benchmark_name="Document B: AI-Driven Job Matching Platform",
        pipeline_name="Multi-Stage Section-Aware Extractor",
        predicted_records=[r.model_dump() for r in result.requirements],
        expected_specs=JMP_CORE_EXPECTED_REQUIREMENTS,
        forbidden_patterns=JMP_FORBIDDEN_NON_REQUIREMENTS,
    )

    assert not new_m.forbidden_leaks, f"Forbidden non-requirements leaked: {new_m.forbidden_leaks}"
    assert new_m.recall == 1.0, f"Missed core items: {new_m.missed_keys}"
    assert new_m.precision > old_m.precision
    assert new_m.f1_score > old_m.f1_score
    assert len(old_m.forbidden_leaks) >= 3
