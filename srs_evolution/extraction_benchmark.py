"""
srs_evolution.extraction_benchmark
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Manually validated Ground-Truth Benchmark Dataset and Precision/Recall/F1
Evaluator for SRS Requirement Extraction pipelines.

Includes ground-truth expectations & forbidden non-requirements for:
- Document A: Online Shopping System SRS (samplesrs4.pdf)
- Document B: AI-Driven Job Matching Platform SRS (samplesrs3.pdf)
Plus side-by-side comparison between legacy naive modal/line extraction
and the upgraded Multi-Stage Section-Aware Extraction Engine.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from srs_evolution.document_parser import DocumentParser, ParsedDocument
from srs_evolution.extractor import SRSRequirementExtractor


@dataclass
class ExpectedRequirementSpec:
    """Single manually validated expected requirement target in a reference SRS."""
    key: str
    phrases: Tuple[str, ...]
    expected_type: str  # "Functional" or "Non-Functional"
    expected_original_id: Optional[str] = None
    expected_phase: Optional[str] = None
    section_hint: Optional[str] = None


@dataclass
class PrecisionRecallMetrics:
    """Standard Information Extraction evaluation scores."""
    benchmark_name: str
    pipeline_name: str
    true_positives: int
    false_positives: int
    false_negatives: int
    total_extracted: int
    total_actual: int
    precision: float
    recall: float
    f1_score: float
    forbidden_leaks: List[str] = field(default_factory=list)
    missed_keys: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Manually Validated Ground Truth: Document A (Online Shopping System)
# ---------------------------------------------------------------------------

OSS_EXPECTED_REQUIREMENTS: List[ExpectedRequirementSpec] = [
    ExpectedRequirementSpec("OSS-CON-1", ("full internet connection is required",), "Non-Functional", section_hint="2.5"),
    ExpectedRequirementSpec("OSS-FR-1", ("must be registered", "unregistered user"), "Functional", section_hint="3.1.1"),
    ExpectedRequirementSpec("OSS-FR-2", ("customer logins", "valid user id and password"), "Functional", section_hint="3.1.2"),
    ExpectedRequirementSpec("OSS-FR-3", ("changes to cart", "make order or cancel order"), "Functional", section_hint="3.1.3"),
    ExpectedRequirementSpec("OSS-FR-4", ("mode of payment by cash",), "Functional", section_hint="3.1.4"),
    ExpectedRequirementSpec("OSS-FR-5", ("customer has to logout",), "Functional", section_hint="3.1.5"),
    ExpectedRequirementSpec("OSS-FR-6", ("one copy of the bill", "email-address"), "Functional", section_hint="3.1.6"),
    ExpectedRequirementSpec("OSS-NFR-1", ("secure access to consumer", "confidential data"), "Non-Functional", section_hint="3.2"),
    ExpectedRequirementSpec("OSS-NFR-2", ("24x7 availability",), "Non-Functional", section_hint="3.2"),
    ExpectedRequirementSpec("OSS-NFR-3", ("better component design", "peak time"), "Non-Functional", section_hint="3.2"),
    ExpectedRequirementSpec("OSS-NFR-4", ("flexible service based architecture",), "Non-Functional", section_hint="3.2"),
    ExpectedRequirementSpec("OSS-PERF-1", ("acceptable speed", "maximum number of uploads"), "Non-Functional", section_hint="3.3"),
    ExpectedRequirementSpec("OSS-PERF-2", ("connections to the servers", "24x7 times"), "Non-Functional", section_hint="3.3"),
    ExpectedRequirementSpec("OSS-TECH-1", ("client-server architecture",), "Non-Functional", section_hint="3.4"),
    ExpectedRequirementSpec("OSS-TECH-2", ("run php application",), "Non-Functional", section_hint="3.4"),
    ExpectedRequirementSpec("OSS-TECH-3", ("commonly used browser",), "Non-Functional", section_hint="3.4"),
    ExpectedRequirementSpec("OSS-UI-1", ("login page",), "Functional", section_hint="4."),
    ExpectedRequirementSpec("OSS-UI-2", ("registration form",), "Functional", section_hint="4."),
    ExpectedRequirementSpec("OSS-UI-3", ("screen displaying information about product",), "Functional", section_hint="4."),
    ExpectedRequirementSpec("OSS-UI-4", ("select the buy button", "shopping cart will be opened"), "Functional", section_hint="4."),
    ExpectedRequirementSpec("OSS-UI-5", ("sent", "copyof the bill", "email"), "Functional", section_hint="4."),
    ExpectedRequirementSpec("OSS-SW-1", ("operating system", "windows7"), "Non-Functional", section_hint="Software Interface"),
    ExpectedRequirementSpec("OSS-SW-2", ("java development toolkit",), "Non-Functional", section_hint="Software Interface"),
    ExpectedRequirementSpec("OSS-HW-1", ("processor", "dual core"), "Non-Functional", section_hint="Hardware Interface"),
    ExpectedRequirementSpec("OSS-HW-2", ("ram", "2 gb"), "Non-Functional", section_hint="Hardware Interface"),
    ExpectedRequirementSpec("OSS-HW-3", ("hard disk", "320 gb"), "Non-Functional", section_hint="Hardware Interface"),
    ExpectedRequirementSpec("OSS-HW-4", ("nic", "each party"), "Non-Functional", section_hint="Hardware Interface"),
    ExpectedRequirementSpec("OSS-COM-1", ("connected by lan or wan",), "Non-Functional", section_hint="Communication Interfaces"),
]

OSS_FORBIDDEN_NON_REQUIREMENTS: List[Tuple[str, str]] = [
    ("Purpose_Intro_Admin", "administration module will enable a system administrator"),
    ("Purpose_Intro_Vendors", "enable vendors to setup online shops"),
    ("Scope_Intro_Cart", "allows the customer’s to maintain their cart for add or remove"),
    ("Scope_Intro_Cart_Alt", "allows the customers to maintain their cart"),
    ("Definitions_OSS", "online shopping system (for electronics"),
    ("Overview_Naive", "used by any naïve users"),
    ("DFD_Explanation", "a dfd is considered as an abstract"),
    ("Actor_Summary", "principle actors are customer and administrator"),
    ("Diagram_Token_Sender", "sender communication channel"),
    ("Assumption_Dup", "working of oss need internet connection"),
]


# ---------------------------------------------------------------------------
# Manually Validated Core Ground Truth Sample: Document B (Job Matching SRS)
# ---------------------------------------------------------------------------

JMP_CORE_EXPECTED_REQUIREMENTS: List[ExpectedRequirementSpec] = [
    ExpectedRequirementSpec("JMP-FR-01", ("self-registration process for job seekers",), "Functional", expected_original_id="FR-01", expected_phase="Phase 1"),
    ExpectedRequirementSpec("JMP-FR-03", ("multi-level onboarding process", "level 1:", "level 2:", "level 3"), "Functional", expected_original_id="FR-03"),
    ExpectedRequirementSpec("JMP-FR-23", ("unique api key or token", "ip whitelisting"), "Functional", expected_original_id="FR-23", expected_phase="Phase 2"),
    ExpectedRequirementSpec("JMP-FR-49", ("secure authentication mechanisms", "multi-factor authentication"), "Functional", expected_original_id="FR-49"),
    ExpectedRequirementSpec("JMP-FR-85", ("personalized job recommendations",), "Functional", expected_original_id="FR-85"),
    ExpectedRequirementSpec("JMP-FR-129", ("track matching algorithm performance",), "Functional", expected_original_id="FR-129"),
    ExpectedRequirementSpec("JMP-FR-174", ("multimedia help content",), "Functional", expected_original_id="FR-174"),
    ExpectedRequirementSpec("JMP-NFR-01", ("page load times of less than 3 seconds",), "Non-Functional", expected_original_id="NFR-01"),
    ExpectedRequirementSpec("JMP-NFR-22", ("multi-factor authentication for administrative accounts",), "Non-Functional", expected_original_id="NFR-22"),
    ExpectedRequirementSpec("JMP-NFR-35", ("separate environments for development", "data isolation"), "Non-Functional", expected_original_id="NFR-35"),
    ExpectedRequirementSpec("JMP-NFR-54", ("high availability architecture", "single points of failure"), "Non-Functional", expected_original_id="NFR-54"),
    ExpectedRequirementSpec("JMP-NFR-131", ("escalation procedures for sla violations",), "Non-Functional", expected_original_id="NFR-131"),
    ExpectedRequirementSpec("JMP-NFR-162", ("equitable access for users across all palestinian territories",), "Non-Functional", expected_original_id="NFR-162"),
    ExpectedRequirementSpec("JMP-CON-1", ("integrate with existing mol and pef systems",), "Non-Functional"),
    ExpectedRequirementSpec("JMP-CON-2", ("comply with palestinian data privacy",), "Non-Functional"),
    ExpectedRequirementSpec("JMP-MIG-1", ("migration of existing data from mol and pef systems",), "Functional"),
]

JMP_FORBIDDEN_NON_REQUIREMENTS: List[Tuple[str, str]] = [
    ("Convention_SHALL", "refers to a mandatory requirement that must be fulfilled during phase 1"),
    ("Convention_SHOULD", "indicates a requirement that will take place in phase 2"),
    ("Convention_MAY", "refers to a requirement anticipated for phase 3"),
    ("Purpose_Doc", "this software requirements specification (srs) document provides a comprehensive description"),
    ("Stakeholder_Row", "officials who will review and approve the requirements"),
    ("Assumptions_Sec", "mol and pef will provide timely access to existing systems"),
    ("Issues_Appendix", "final decision on hosting approach (on-premises"),
    ("Section5_Intro", "these requirements define the quality attributes and constraints"),
]


def legacy_naive_extract(parsed: ParsedDocument) -> List[Dict[str, Any]]:
    """
    Reproduces the pre-fix naive sentence-splitting & modal-keyword extraction behavior
    (ignores section hierarchy, extracts Purpose/Scope/Conventions as requirements,
    misses modal-less requirements, and drops un-tabled IDs) for baseline benchmarking.
    """
    results: List[Dict[str, Any]] = []
    seen = set()
    full_txt = parsed.combined_normalized_text
    sentences = re.split(r"(?<=[.!?])\s+|\n+", full_txt)
    for idx, sent in enumerate(sentences, start=1):
        s = re.sub(r"\s+", " ", sent).strip()
        if len(s) < 20 or len(s) > 450:
            continue
        if re.search(r"\b(?:shall|must|should|will|enable|allows)\b", s, re.I):
            norm = re.sub(r"[^a-z0-9\s]", "", s.lower()).strip()
            if norm not in seen:
                seen.add(norm)
                results.append({
                    "req_id": f"LEGACY-{idx}",
                    "text": s,
                    "req_type": "Non-Functional" if re.search(r"\b(?:24x7|latency|seconds?|ms|encrypt)\b", s, re.I) else "Functional",
                })
    return results


def _normalize_probe(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def evaluate_predictions_against_truth(
    benchmark_name: str,
    pipeline_name: str,
    predicted_records: Sequence[Dict[str, Any]],
    expected_specs: Sequence[ExpectedRequirementSpec],
    forbidden_patterns: Sequence[Tuple[str, str]],
) -> PrecisionRecallMetrics:
    """
    Computes exact Precision, Recall, F1 Score, and Forbidden False-Positive Leaks
    for a requirement extractor output against a manually verified dataset.
    """
    matched_expected_indices: Set[int] = set()
    matched_pred_indices: Set[int] = set()
    forbidden_leaks: List[str] = []

    pred_norms = [_normalize_probe(p.get("requirement_text") or p.get("text") or "") for p in predicted_records]

    # Check false positives matching known non-requirement statements
    for label, fpat in forbidden_patterns:
        f_low = fpat.lower()
        if any(f_low in pn for pn in pred_norms):
            forbidden_leaks.append(label)

    # Match predictions to ground-truth requirements
    for e_idx, spec in enumerate(expected_specs):
        for p_idx, (rec, pn) in enumerate(zip(predicted_records, pred_norms)):
            if all(ph.lower() in pn for ph in spec.phrases):
                if spec.expected_original_id:
                    rec_orig = (rec.get("original_id") or "").upper()
                    # Prefer exact ID match when expected_original_id is specified
                    if rec_orig == spec.expected_original_id.upper() or p_idx not in matched_pred_indices:
                        matched_expected_indices.add(e_idx)
                        matched_pred_indices.add(p_idx)
                        break
                else:
                    matched_expected_indices.add(e_idx)
                    matched_pred_indices.add(p_idx)
                    break

    tp = len(matched_expected_indices)
    fn = len(expected_specs) - tp

    # Precision over total predictions: count distinct ground-truth hits OR legitimate extra validated items not matching forbidden leaks.
    # For strict comparative benchmarking on closed-ground-truth OSS (all actual reqs enumerated in OSS_EXPECTED_REQUIREMENTS),
    # FP is every predicted item not matching a ground-truth item!
    # For open/sampled ground-truth cores (like JMP_CORE_EXPECTED_REQUIREMENTS), FP reflects forbidden leaks + duplicates of core.
    is_closed_set = len(expected_specs) >= 25
    if is_closed_set:
        fp = max(0, len(predicted_records) - len(matched_pred_indices))
        total_eval = len(predicted_records)
    else:
        fp = len(forbidden_leaks)
        total_eval = tp + fp

    precision = round(tp / total_eval, 4) if total_eval > 0 else 0.0
    recall = round(tp / len(expected_specs), 4) if expected_specs else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) > 0 else 0.0

    missed = [spec.key for idx, spec in enumerate(expected_specs) if idx not in matched_expected_indices]

    return PrecisionRecallMetrics(
        benchmark_name=benchmark_name,
        pipeline_name=pipeline_name,
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        total_extracted=len(predicted_records),
        total_actual=len(expected_specs),
        precision=precision,
        recall=recall,
        f1_score=f1,
        forbidden_leaks=forbidden_leaks,
        missed_keys=missed,
    )


def compare_old_vs_new_pipeline(
    file_path: Path,
    benchmark_name: str,
    expected_specs: Sequence[ExpectedRequirementSpec],
    forbidden_patterns: Sequence[Tuple[str, str]],
) -> Dict[str, PrecisionRecallMetrics]:
    """Runs both legacy baseline extraction and improved Multi-Stage extractor on the same SRS."""
    parser = DocumentParser()
    parsed = parser.parse_file(file_path)

    old_preds = legacy_naive_extract(parsed)
    new_result = SRSRequirementExtractor().extract_from_parsed(parsed)
    new_preds = [r.model_dump() for r in new_result.requirements]

    return {
        "old_pipeline": evaluate_predictions_against_truth(
            benchmark_name=benchmark_name,
            pipeline_name="Legacy Naive Extractor",
            predicted_records=old_preds,
            expected_specs=expected_specs,
            forbidden_patterns=forbidden_patterns,
        ),
        "new_pipeline": evaluate_predictions_against_truth(
            benchmark_name=benchmark_name,
            pipeline_name="Multi-Stage Section-Aware Extractor",
            predicted_records=new_preds,
            expected_specs=expected_specs,
            forbidden_patterns=forbidden_patterns,
        ),
    }
