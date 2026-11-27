"""
srs_evolution
~~~~~~~~~~~~~
Pipeline 2: Historical SRS Version Comparison & Change Extraction.
Extracts, aligns, and classifies empirical human modifications between Version N and Version N+1,
and semantically evaluates Pipeline-1 proposals against historical evolution ground truth.
"""

from srs_evolution.aligner import RequirementAligner, SRSParser
from srs_evolution.change_classifier import ChangeClassifier
from srs_evolution.document_parser import DocumentElement, DocumentParser, ParsedDocument, build_context_chunks
from srs_evolution.evaluator import EvolutionEvaluator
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
    classify_requirement_type,
    infer_granular_category,
    infer_implementation_phase,
    validate_extracted_requirements,
)
from srs_evolution.models import (
    AlignedRequirementPair,
    AlignmentType,
    AmbiguousStatement,
    BenchmarkSummaryReport,
    ChangeCategory,
    CorrespondenceRating,
    EvolutionBenchmarkResult,
    ExtractedRequirement,
    ExtractionValidationSummary,
    HistoricalChangeRecord,
    QUALITY_REFINEMENT_CATEGORIES,
    RequirementUnit,
    SRSExtractionResult,
)
from srs_evolution.pipeline import HistoricalEvolutionPipeline

__all__ = [
    # Models
    "RequirementUnit",
    "ExtractedRequirement",
    "AmbiguousStatement",
    "ExtractionValidationSummary",
    "SRSExtractionResult",
    "AlignedRequirementPair",
    "AlignmentType",
    "ChangeCategory",
    "CorrespondenceRating",
    "HistoricalChangeRecord",
    "EvolutionBenchmarkResult",
    "BenchmarkSummaryReport",
    "QUALITY_REFINEMENT_CATEGORIES",
    # Modules
    "SRSParser",
    "DocumentElement",
    "DocumentParser",
    "ParsedDocument",
    "build_context_chunks",
    "SRSRequirementExtractor",
    "classify_requirement_type",
    "infer_granular_category",
    "infer_implementation_phase",
    "validate_extracted_requirements",
    "RequirementAligner",
    "ChangeClassifier",
    "EvolutionEvaluator",
    "HistoricalEvolutionPipeline",
]
