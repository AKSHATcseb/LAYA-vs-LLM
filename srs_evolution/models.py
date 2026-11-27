"""
srs_evolution.models
~~~~~~~~~~~~~~~~~~~~
Pydantic data models for Pipeline 2: Historical SRS Version Comparison & Change Extraction.
Provides schemas for requirement parsing, cross-version alignment, change taxonomy classification,
and Pipeline-1 semantic correspondence evaluation.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class AlignmentType(str, Enum):
    """Method by which requirements across versions were aligned."""
    IDENTICAL_ID = "identical_id"        # Direct match by requirement identifier/tag
    SEMANTIC_MATCH = "semantic_match"    # Aligned via cosine/vector similarity (renamed/renumbered)
    ADDED = "added"                      # Requirement introduced in Version N+1 only
    DELETED = "deleted"                  # Requirement deprecated/removed in Version N


class ChangeCategory(str, Enum):
    """
    Empirical change taxonomy distinguishing quality refinements from
    stakeholder scope shifts and superficial edits.
    """
    UNCHANGED = "UNCHANGED"
    EDITORIAL_TEXTUAL = "EDITORIAL_TEXTUAL"
    AMBIGUITY_REDUCTION = "AMBIGUITY_REDUCTION"
    COMPLETENESS_IMPROVEMENT = "COMPLETENESS_IMPROVEMENT"
    CONSTRAINT_REFINEMENT = "CONSTRAINT_REFINEMENT"
    CONSISTENCY_CORRECTION = "CONSISTENCY_CORRECTION"
    REQUIREMENT_ADDED = "REQUIREMENT_ADDED"
    REQUIREMENT_DELETED = "REQUIREMENT_DELETED"
    FUNCTIONAL_SCOPE_CHANGE = "FUNCTIONAL_SCOPE_CHANGE"


class CorrespondenceRating(str, Enum):
    """
    Three-way semantic correspondence evaluation between Pipeline-1 proposals
    and actual historical human changes in Version N+1.
    """
    MATCHED = "MATCHED"                    # System independently surfaced and resolved what stakeholders actually fixed
    PARTIALLY_MATCHED = "PARTIALLY_MATCHED"# System flagged the correct flaw area but proposed an alternate resolution
    NOT_MATCHED = "NOT_MATCHED"            # System suggestion has no counterpart in Version N+1 evolution


# ---------------------------------------------------------------------------
# Requirement Unit & Alignment Models
# ---------------------------------------------------------------------------

class RequirementUnit(BaseModel):
    """A discrete requirement statement extracted from an SRS document."""
    req_id: str = Field(..., description="Extracted requirement tag or synthetic ID (e.g. 'REQ-101', 'SYS-SAF-1')")
    text: str = Field(..., description="The normative requirement statement body")
    section: Optional[str] = Field(default=None, description="Section heading or feature module")
    version: str = Field(default="N", description="Document version identifier (e.g. 'v1.1', 'v3.0')")
    line_number: Optional[int] = Field(default=None, description="Line offset in source document")
    raw_header: Optional[str] = Field(default=None, description="Raw heading or bullet prefix if present")
    is_synthetic: bool = Field(
        default=False,
        description="True if requirement ID was synthetically generated (untagged requirement); False if explicit in document"
    )
    req_type: str = Field(default="Functional", description="Classification: 'Functional' or 'Non-Functional'")
    sub_type: Optional[str] = Field(default=None, description="Semantic subtype (e.g. 'Performance', 'Security', 'Constraint')")
    original_id: Optional[str] = Field(default=None, description="Original explicit ID/numbering from document if present")
    source_page: Optional[int] = Field(default=None, description="1-based page number if available")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Extraction confidence score")
    requirement_id: Optional[str] = Field(default=None, description="Canonical sequential ID (e.g. 'FR-01', 'NFR-01')")


class ExtractedRequirement(BaseModel):
    """Strict extracted requirement record adhering to structured SRS extraction schema."""
    requirement_id: str = Field(..., description="Assigned application ID (e.g. 'FR-01', 'NFR-01')")
    original_id: Optional[str] = Field(default=None, description="Original ID or subsection number in SRS if explicitly present")
    requirement_text: str = Field(..., description="Original requirement statement preserving exact meaning")
    requirement_type: str = Field(..., description="Top-level compatibility type: 'Functional' or 'Non-Functional'")
    category: str = Field(
        default="Functional",
        description="Granular semantic category ('Functional', 'Non-Functional', 'Interface', 'Data', 'Security', 'Performance', 'Constraint', 'Other')",
    )
    sub_type: Optional[str] = Field(default=None, description="Semantic subtype (e.g. 'Performance', 'Security', 'Constraint', 'Interface')")
    source_section: str = Field(default="General Requirements", description="Section heading where requirement was found")
    source_page: Optional[int] = Field(default=None, description="1-based page number if known")
    source_type: str = Field(default="paragraph", description="Structural source ('paragraph', 'table', 'list_item', 'bullet', 'numbered_list')")
    implementation_phase: Optional[str] = Field(
        default=None,
        description="Extracted phase convention (e.g. 'Phase 1 (SHALL)', 'Phase 2 (SHOULD)', 'Phase 3+ (MAY)')",
    )
    confidence: float = Field(default=0.9, ge=0.0, le=1.0, description="Heuristic alignment quality score (0.0 to 1.0)")
    validation_status: str = Field(default="verified", description="'verified', 'ambiguous', or 'rejected'")
    validation_notes: Optional[str] = Field(default=None, description="Validation or rejection rationale if applicable")
    evidence_text: Optional[str] = Field(default=None, description="Exact supporting verbatim excerpt from the document")


class AmbiguousStatement(BaseModel):
    """Statement flagged during Pass 2 because it lacks clear obligation/specification criteria."""
    text: str
    reason: str
    source_section: Optional[str] = None
    source_page: Optional[int] = None


class ExtractionValidationSummary(BaseModel):
    """Multi-stage verification, completeness, and quality-check summary."""
    total_functional: int = 0
    total_non_functional: int = 0
    total_other_categories: int = 0
    total_extracted: int = 0
    total_candidates: int = 0
    total_rejected: int = 0
    total_ambiguous: int = 0
    duplicates_removed: int = 0
    unsupported_filtered: int = 0
    pass2_additions: int = 0
    reclassified_count: int = 0
    missing_source_count: int = 0
    document_structure_type: str = "semi_structured"
    extraction_strategy: str = "section_aware_adaptive"
    extraction_mode: str = "deterministic_two_pass"
    completeness_status: str = "Verified"
    category_breakdown: Dict[str, int] = Field(default_factory=dict)
    phase_breakdown: Dict[str, int] = Field(default_factory=dict)
    confidence_note: str = (
        "Confidence values represent heuristic alignment and structural support indicators, "
        "not calibrated mathematical probabilities."
    )
    ocr_status: str = "not_needed"
    ocr_pages: List[int] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)
    extraction_metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Deterministic hash, model version, prompt version, and chunk tracking metadata",
    )


class SRSExtractionResult(BaseModel):
    """Complete multi-stage extraction output including structure tree, quality report, and SRS context."""
    document_title: str = "Software Requirements Specification"
    requirements: List[ExtractedRequirement] = Field(default_factory=list)
    ambiguous_statements: List[AmbiguousStatement] = Field(default_factory=list)
    validation_summary: ExtractionValidationSummary = Field(default_factory=ExtractionValidationSummary)
    domain_summary: str = ""
    glossary: Dict[str, str] = Field(default_factory=dict)
    surrounding_requirements: List[str] = Field(default_factory=list)
    document_structure: Optional[Dict[str, Any]] = Field(default=None, description="Hierarchical section structure representation")
    conventions: Dict[str, str] = Field(default_factory=dict, description="Extracted document conventions e.g. SHALL/SHOULD/MAY")
    extraction_metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Deterministic cache and provenance tracking metadata (document_hash, model, chunk count, etc.)",
    )


class AlignedRequirementPair(BaseModel):
    """A pair of aligned requirements representing evolution from Version N to Version N+1."""
    req_id_v1: Optional[str] = Field(default=None, description="Requirement ID in Version N (None if newly added)")
    req_id_v2: Optional[str] = Field(default=None, description="Requirement ID in Version N+1 (None if deleted)")
    text_v1: Optional[str] = Field(default=None, description="Statement in Version N")
    text_v2: Optional[str] = Field(default=None, description="Statement in Version N+1")
    section_v1: Optional[str] = None
    section_v2: Optional[str] = None
    alignment_confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Similarity score / confidence")
    alignment_type: AlignmentType = Field(default=AlignmentType.IDENTICAL_ID)


# ---------------------------------------------------------------------------
# Change Classification Models
# ---------------------------------------------------------------------------

QUALITY_REFINEMENT_CATEGORIES = {
    ChangeCategory.AMBIGUITY_REDUCTION,
    ChangeCategory.COMPLETENESS_IMPROVEMENT,
    ChangeCategory.CONSTRAINT_REFINEMENT,
    ChangeCategory.CONSISTENCY_CORRECTION,
}


class HistoricalChangeRecord(BaseModel):
    """Structured record of the empirical change observed between Version N and Version N+1."""
    req_id: str = Field(..., description="Primary requirement identifier (v1 ID, or v2 if newly added)")
    req_id_v_n: Optional[str] = None
    req_id_v_n1: Optional[str] = None
    text_v_n: Optional[str] = None
    text_v_n1: Optional[str] = None
    change_category: ChangeCategory = Field(..., description="Taxonomy classification of the change")
    summary_of_change: str = Field(..., description="Concise explanation of what was modified")
    detailed_diff: Optional[str] = Field(default=None, description="Word or phrase-level diff")
    is_quality_refinement: bool = Field(
        default=False,
        description="True if change represents an ISO 29148 quality repair; False if scope change/editorial/addition/deletion"
    )
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


# ---------------------------------------------------------------------------
# Correspondence Benchmark Evaluation Models
# ---------------------------------------------------------------------------

class EvolutionBenchmarkResult(BaseModel):
    """
    Comparison record mapping Pipeline-1 analyzer suggestions against
    the ground-truth historical evolution observed in Version N+1.
    """
    req_id: str
    original_v_n_text: str
    layer1_defects_flagged: List[str] = Field(default_factory=list)
    layer3_refinement_text: Optional[str] = None
    v_next_actual_text: Optional[str] = None
    historical_change_category: ChangeCategory
    correspondence_rating: CorrespondenceRating
    explanation: str = Field(..., description="Chain-of-thought rationale explaining the match rating")
    is_true_positive_prediction: bool = Field(
        default=False,
        description="True if Pipeline-1 successfully anticipated a historical quality refinement"
    )


class BenchmarkSummaryReport(BaseModel):
    """Aggregate evaluation metrics across the historical evolution dataset."""
    total_aligned_pairs: int = 0
    unchanged_count: int = 0
    editorial_count: int = 0
    quality_refinements_count: int = 0
    scope_changes_count: int = 0
    added_count: int = 0
    deleted_count: int = 0
    
    # Active Proposal Correspondence Metrics (comparing Pipeline-1 proposed refinements vs Final SRS Release)
    total_active_proposals: int = Field(0, description="Total requirements where Pipeline-1 proposed a refinement")
    proposals_matched: int = 0
    proposals_partial: int = 0
    proposals_not_matched: int = 0

    proposal_strict_match_rate: float = Field(0.0, description="Strict match rate over active proposals only (matched / proposals)")
    proposal_combined_match_rate: float = Field(0.0, description="Combined match rate over active proposals only ((matched + partial) / proposals)")
    quality_refinement_recall: float = Field(0.0, description="Recall: proportion of Final SRS quality refinements anticipated by Pipeline-1")
    quality_refinement_precision: float = Field(0.0, description="Precision: proportion of Pipeline-1 proposals matching Final SRS quality refinements")
    overall_evolutionary_agreement: float = Field(0.0, description="Specification-wide agreement across all pairs including true-negative unchanged requirements")

    # Backward compatibility fields
    match_rate: float = Field(0.0, description="Combined match rate over active proposals")
    strict_match_rate: float = Field(0.0, description="Strict match rate over active proposals")
    quality_prediction_precision: float = Field(
        0.0,
        description="Proportion of Pipeline-1 refinements corresponding to genuine quality refinements in Final SRS"
    )
