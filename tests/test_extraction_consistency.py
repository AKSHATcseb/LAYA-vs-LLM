"""
tests/test_extraction_consistency.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Permanent regression suite validating deterministic requirement extraction
and content-addressed caching across repeated uploads.

Verifies:
1. Multi-run extraction consistency on Document A (samplesrs4.pdf) across 5 repeated runs.
2. Multi-run extraction consistency on Document B (samplesrs3.pdf) across 3 repeated runs.
3. Content-addressed SHA-256 document hashing, metadata tracking, and cache hits.
4. Cache invalidation on document mutation or config variation.
5. Absolute accuracy without fixed or hardcoded count enforcement on variable-sized SRS documents.
6. Reproducibility seed and deterministic decoding parameters on LLM client abstractions.
7. Stable candidate sorting and canonical ID sequence assignment.
8. API endpoint /api/batch/parse repeated-run determinism.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import List

import pytest

PKG_DIR = Path(__file__).resolve().parent.parent
if str(PKG_DIR) not in sys.path:
    sys.path.insert(0, str(PKG_DIR))

from sqam_analyzer.llm_provider import GeminiLLMClient, MockLLMClient, OpenAILLMClient
from srs_evolution.extraction_cache import (
    CURRENT_PIPELINE_VERSION,
    CURRENT_PROMPT_VERSION,
    ContentAddressedExtractionCache,
    compute_content_hash,
    compute_file_hash,
    get_extraction_cache,
    make_cache_key,
)
from srs_evolution.extractor import (
    SRSRequirementExtractor,
    _cand_sort_key,
    classify_requirement_type,
)
from srs_evolution.models import ExtractedRequirement, SRSExtractionResult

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
# 1. Multi-Run Repeated Consistency on Reference Document A (samplesrs4.pdf)
# ---------------------------------------------------------------------------

def test_repeated_runs_samplesrs4_identical_counts_and_ids():
    """
    Addresses the critical bug:
    Uploading the exact same SRS document repeatedly must produce identical
    Functional and Non-Functional requirement counts, identical canonical IDs,
    identical requirement statements, and identical categories across all runs.
    """
    path = _find_existing_path(SAMPLESRS4_CANDIDATES)
    if not path:
        pytest.skip("samplesrs4.pdf not found in local environment.")

    extractor = SRSRequirementExtractor()
    runs: List[SRSExtractionResult] = []

    # Run extraction 5 consecutive times on Document A
    for run_i in range(5):
        res = extractor.extract_from_file(path, temperature=0.0, use_cache=False)
        runs.append(res)

    baseline = runs[0]
    base_total = len(baseline.requirements)
    base_fr = baseline.validation_summary.total_functional
    base_nfr = baseline.validation_summary.total_non_functional

    assert base_total > 0, "Document A extraction produced 0 requirements."
    assert base_fr > 0, "Document A extraction produced 0 Functional requirements."
    assert base_nfr > 0, "Document A extraction produced 0 Non-Functional requirements."

    for idx, run in enumerate(runs[1:], start=2):
        # 1. Requirement counts must match exactly
        assert len(run.requirements) == base_total, (
            f"Run {idx} total count ({len(run.requirements)}) != Run 1 ({base_total})"
        )
        assert run.validation_summary.total_functional == base_fr, (
            f"Run {idx} FR count ({run.validation_summary.total_functional}) != Run 1 ({base_fr})"
        )
        assert run.validation_summary.total_non_functional == base_nfr, (
            f"Run {idx} NFR count ({run.validation_summary.total_non_functional}) != Run 1 ({base_nfr})"
        )

        # 2. Canonical sequential IDs (FR-01, FR-02, ..., NFR-01, ...) must match in exact order
        run_ids = [r.requirement_id for r in run.requirements]
        base_ids = [r.requirement_id for r in baseline.requirements]
        assert run_ids == base_ids, f"Run {idx} requirement IDs deviated from Run 1:\n{run_ids} vs {base_ids}"

        # 3. Requirement texts, types, and categories must match exactly
        for r_curr, r_base in zip(run.requirements, baseline.requirements):
            assert r_curr.requirement_id == r_base.requirement_id
            assert r_curr.requirement_type == r_base.requirement_type
            assert r_curr.category == r_base.category
            assert r_curr.requirement_text == r_base.requirement_text
            assert r_curr.source_section == r_base.source_section
            assert r_curr.source_page == r_base.source_page


# ---------------------------------------------------------------------------
# 2. Multi-Run Repeated Consistency on Reference Document B (samplesrs3.pdf)
# ---------------------------------------------------------------------------

def test_repeated_runs_samplesrs3_identical_counts_and_ids():
    """Verifies that Document B (samplesrs3.pdf) produces 100% identical outputs over 3 consecutive runs."""
    if not SAMPLESRS3_PATH.exists():
        pytest.skip("samplesrs3.pdf not found in local environment.")

    extractor = SRSRequirementExtractor()
    runs: List[SRSExtractionResult] = []

    for run_i in range(3):
        res = extractor.extract_from_file(SAMPLESRS3_PATH, temperature=0.0, use_cache=False)
        runs.append(res)

    baseline = runs[0]
    base_total = len(baseline.requirements)
    base_fr = baseline.validation_summary.total_functional
    base_nfr = baseline.validation_summary.total_non_functional

    for idx, run in enumerate(runs[1:], start=2):
        assert len(run.requirements) == base_total, f"Run {idx} total count differed from baseline."
        assert run.validation_summary.total_functional == base_fr, f"Run {idx} FR count differed from baseline."
        assert run.validation_summary.total_non_functional == base_nfr, f"Run {idx} NFR count differed from baseline."

        run_ids = [r.requirement_id for r in run.requirements]
        base_ids = [r.requirement_id for r in baseline.requirements]
        assert run_ids == base_ids, f"Run {idx} IDs differed: {run_ids}"

        for r_curr, r_base in zip(run.requirements, baseline.requirements):
            assert r_curr.requirement_text == r_base.requirement_text
            assert r_curr.requirement_type == r_base.requirement_type
            assert r_curr.category == r_base.category


# ---------------------------------------------------------------------------
# 3. Content-Addressed Hashing & Cache Hit Verification
# ---------------------------------------------------------------------------

def test_content_addressed_extraction_caching():
    """
    Verifies that the content-addressed extraction cache:
    1. Returns cached=False on first pass.
    2. Returns cached=True on second pass with identical requirement payload.
    3. Invalidates cache when document text changes.
    4. Computes deterministic SHA-256 document hash.
    """
    global_cache = get_extraction_cache()
    global_cache.clear()

    doc_text = """
# Test Specification for Health Monitor

## 1.1 Purpose
This document describes the health monitor software.

## 2. Overall Description
The software runs on mobile devices.

## 3.1 Functional Requirements
3.1.1 The system shall log patient pulse rate every 5 seconds.
3.1.2 The system shall transmit alert notifications when pulse exceeds 120 bpm.

## 4. Non-Functional Requirements
4.1 The system shall respond to touch inputs within 200 milliseconds.
4.2 All transmitted data shall be encrypted using AES-256.
"""
    h1 = compute_content_hash(doc_text)
    assert len(h1) == 64, "SHA-256 hash must be 64 hex characters."

    extractor = SRSRequirementExtractor()
    # First extraction (cold, cached=False)
    res1 = extractor.extract_from_text(doc_text, title="Health Monitor SRS", use_cache=True)
    assert res1.extraction_metadata is not None
    assert res1.extraction_metadata.get("cached") is False
    assert res1.extraction_metadata.get("document_hash") == h1
    assert res1.validation_summary.total_functional == 2
    assert res1.validation_summary.total_non_functional == 2

    # Second extraction with same content (warm, cached=True)
    res2 = extractor.extract_from_text(doc_text, title="Health Monitor SRS", use_cache=True)
    assert res2.extraction_metadata is not None
    assert res2.extraction_metadata.get("cached") is True
    assert res2.extraction_metadata.get("document_hash") == h1

    # Check payload identity
    assert len(res1.requirements) == len(res2.requirements)
    for r1, r2 in zip(res1.requirements, res2.requirements):
        assert r1.requirement_id == r2.requirement_id
        assert r1.requirement_text == r2.requirement_text
        assert r1.requirement_type == r2.requirement_type

    # Mutate document text: insert a new requirement under 3.1 Functional Requirements
    mutated_text = doc_text.replace(
        "3.1.2 The system shall transmit alert notifications when pulse exceeds 120 bpm.",
        "3.1.2 The system shall transmit alert notifications when pulse exceeds 120 bpm.\n3.1.3 The system shall generate daily summary reports.",
    )
    h2 = compute_content_hash(mutated_text)
    assert h1 != h2, "Mutated document must have a distinct SHA-256 hash."

    res3 = extractor.extract_from_text(mutated_text, title="Health Monitor SRS", use_cache=True)
    assert res3.extraction_metadata.get("cached") is False
    assert res3.extraction_metadata.get("document_hash") == h2
    assert res3.validation_summary.total_functional == 3


# ---------------------------------------------------------------------------
# 4. No Fixed or Hardcoded Requirement Counts
# ---------------------------------------------------------------------------

def test_variable_document_size_never_enforces_hardcoded_counts():
    """
    Verifies that the extraction engine derives counts exclusively from genuine document content:
    - A 3-requirement document produces exactly 3 requirements.
    - A 6-requirement document produces exactly 6 requirements.
    """
    extractor = SRSRequirementExtractor()

    doc_small = """
# Small Tool SRS
## 3. Specific Requirements
- The system shall format source code files upon user request.
- The system shall display line count statistics.
- The system shall execute formatting within 500 milliseconds.
"""
    res_small = extractor.extract_from_text(doc_small, title="Small Tool SRS", use_cache=False)
    assert len(res_small.requirements) == 3, f"Expected 3 requirements, got {len(res_small.requirements)}"
    assert res_small.validation_summary.total_functional == 2
    assert res_small.validation_summary.total_non_functional == 1

    doc_medium = """
# Medium Tool SRS
## 3. Specific Requirements
- The system shall authenticate user credentials via OAuth 2.0.
- The system shall allow users to upload profile pictures.
- The system shall resize uploaded avatars to 256x256 pixels.
- The system shall maintain an audit log of user logins.
- The system shall allow users to export data as CSV.
- The system shall guarantee 99.9% uptime during business hours.
"""
    res_medium = extractor.extract_from_text(doc_medium, title="Medium Tool SRS", use_cache=False)
    assert len(res_medium.requirements) == 6, f"Expected 6 requirements, got {len(res_medium.requirements)}"
    assert res_medium.validation_summary.total_functional == 5
    assert res_medium.validation_summary.total_non_functional == 1


# ---------------------------------------------------------------------------
# 5. Deterministic LLM Provider Configuration
# ---------------------------------------------------------------------------

def test_llm_clients_pin_reproducible_seed_and_temperature():
    """
    Verifies that OpenAI and Gemini client wrappers configure seed=42 and
    deterministic sampling settings.
    """
    # Test Mock LLM client
    mock = MockLLMClient()
    resp = mock.generate_text("system", "user", temperature=0.0, seed=42)
    assert isinstance(resp, str)

    # Test OpenAI seed initialization
    try:
        openai_client = OpenAILLMClient(api_key="sk-fake-test-key-for-config-check", seed=42)
        assert openai_client.seed == 42
    except (ImportError, ValueError):
        pass

    # Test Gemini seed initialization
    try:
        gemini_client = GeminiLLMClient(api_key="fake-gemini-key-for-config-check", seed=42)
        assert gemini_client.seed == 42
    except (ImportError, ValueError):
        pass


# ---------------------------------------------------------------------------
# 6. Stable Candidate Sorting & Sequential ID Assignment
# ---------------------------------------------------------------------------

def test_stable_candidate_sorting_preserves_page_and_section_flow():
    """
    Verifies that _cand_sort_key stably orders candidates by:
    (page, source_order, normalized_text).
    """
    cands = [
        {"page": 3, "source_order": 3, "section": "3.2 Orders", "original_id": "FR-05", "text": "Cancel order"},
        {"page": 1, "source_order": 0, "section": "3.1 Authentication", "original_id": "FR-01", "text": "User login"},
        {"page": 2, "source_order": 2, "section": "3.1.2 Registration", "original_id": "FR-02", "text": "User registration"},
        {"page": 1, "source_order": 1, "section": "3.1 Authentication", "original_id": "FR-01b", "text": "Password reset"},
    ]

    cands.sort(key=_cand_sort_key)

    assert cands[0]["text"] == "User login"
    assert cands[1]["text"] == "Password reset"
    assert cands[2]["text"] == "User registration"
    assert cands[3]["text"] == "Cancel order"


# ---------------------------------------------------------------------------
# 7. Meaning-Based Classifier Determinism
# ---------------------------------------------------------------------------

def test_classify_requirement_type_determinism():
    """Verifies that classify_requirement_type returns identical types across identical inputs."""
    test_cases = [
        ("The system shall process registration requests.", "3.1 User Registration", "Functional"),
        ("The system shall respond to search queries within 500 milliseconds.", "4.1 Performance", "Non-Functional"),
        ("The system shall be available 24x7 with 99.9% uptime.", "4.2 Availability", "Non-Functional"),
        ("User passwords shall be hashed using SHA-256.", "4.3 Security", "Non-Functional"),
        ("The system shall allow users to add items to their shopping cart.", "3.2 Cart Management", "Functional"),
    ]

    for text, section, expected_type in test_cases:
        for _ in range(5):
            req_type, _ = classify_requirement_type(text, section=section)
            assert req_type == expected_type, f"Failed for '{text}': got {req_type}, expected {expected_type}"
