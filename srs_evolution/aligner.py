"""
srs_evolution.aligner
~~~~~~~~~~~~~~~~~~~~~
Ingestion, parsing, and alignment engine for comparing chronological SRS versions.
Extracts requirement units from PDF, Markdown, and text documents, and aligns them across
Version N and Version N+1 using explicit ID matching, TF-IDF cosine similarity, and
token overlap heuristics.
"""

from __future__ import annotations

import math
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

try:
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    _HAS_SKLEARN = True
except ImportError:
    np = None  # type: ignore
    TfidfVectorizer = None  # type: ignore
    cosine_similarity = None  # type: ignore
    _HAS_SKLEARN = False

from srs_evolution.document_parser import DocumentParser, detect_heading
from srs_evolution.extractor import SRSRequirementExtractor
from srs_evolution.models import (
    AlignedRequirementPair,
    AlignmentType,
    RequirementUnit,
    SRSExtractionResult,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Regular Expressions for Requirement Identification
# ---------------------------------------------------------------------------

# Common SRS tag patterns: REQ-01, SYS-SAF-REQ1, SYS-ML-REQ1, FR-12, OSR-001, F4.02, T1, etc.
REQ_TAG_PATTERN = re.compile(
    r"(?:^|[\s\*\-\[\(])"
    r"("
    r"(?:REQ|SYS|SAF|SEC|PERF|FUNC|NFR|FR|SR|IR|CR|BR|PR|SQR|EVA|DEM|REC|OSR|UC|TR)"
    r"(?:[-_][A-Z0-9]+){0,3}[-_]?\d+[a-zA-Z0-9\.]*"
    r"|"
    r"[FT]\d+(?:\.\d+)*"
    r")"
    r"(?:[:\]\)\*\s-]|$)",
    re.IGNORECASE,
)


class SRSParser:
    """
    Parses SRS documents (PDF, DOCX, Markdown, or raw text) into structured
    RequirementUnit objects using the unified Two-Pass DocumentParser + SRSRequirementExtractor.
    """

    def __init__(self, doc_prefix: str = "REQ", llm_client=None):
        self.doc_prefix = doc_prefix
        self.llm_client = llm_client
        self.doc_parser = DocumentParser()
        self.extractor = SRSRequirementExtractor(llm_client=llm_client)

    def match_heading(self, line: str) -> Optional[str]:
        """Detects whether a line is a structural section heading."""
        res = detect_heading(line)
        return res[1] if res else None

    def extract_srs(
        self,
        source: Union[str, Path],
        llm_client=None,
        temperature: float = 0.0,
    ) -> SRSExtractionResult:
        """
        Runs the full Two-Pass SRS extraction pipeline and returns SRSExtractionResult
        (including FR/NFR classification, validation summary, ambiguous statements, and SRS context).
        """
        extractor = self.extractor if llm_client is None else SRSRequirementExtractor(llm_client=llm_client)
        is_file_path = isinstance(source, Path) or (
            isinstance(source, str)
            and "\n" not in source
            and source.lower().endswith((".pdf", ".docx", ".md", ".markdown", ".txt"))
            and Path(source).exists()
        )
        if is_file_path:
            return extractor.extract_from_file(Path(source), temperature=temperature)
        return extractor.extract_from_text(str(source), temperature=temperature)

    def parse_document(
        self,
        source: Union[str, Path],
        version_label: str = "N",
        llm_client=None,
    ) -> List[RequirementUnit]:
        """
        Parses a document file (.pdf, .docx, .md, .txt) or raw text string into RequirementUnits.
        """
        extraction = self.extract_srs(source, llm_client=llm_client)
        return self._to_requirement_units(extraction, version_label=version_label)

    def _read_file(self, file_path: Path) -> str:
        """Reads normalized text from PDF, DOCX, Markdown, or plain text."""
        parsed = self.doc_parser.parse_file(file_path)
        return parsed.combined_normalized_text

    def parse_text(
        self,
        text: str,
        version_label: str = "N",
        llm_client=None,
    ) -> List[RequirementUnit]:
        """
        Extracts discrete requirement units from raw text/Markdown using the unified two-pass extractor.
        """
        extractor = self.extractor if llm_client is None else SRSRequirementExtractor(llm_client=llm_client)
        extraction = extractor.extract_from_text(text)
        return self._to_requirement_units(extraction, version_label=version_label)

    def _to_requirement_units(
        self,
        extraction: SRSExtractionResult,
        version_label: str = "N",
    ) -> List[RequirementUnit]:
        units: List[RequirementUnit] = []
        synthetic_num = 1
        seen_ids = set()

        for er in extraction.requirements:
            is_synth = not bool(er.original_id)
            if er.original_id and er.original_id not in seen_ids:
                req_id = er.original_id
            else:
                req_id = f"{self.doc_prefix}-{version_label}-{synthetic_num:03d}"
                synthetic_num += 1
                is_synth = True if not er.original_id else is_synth

            seen_ids.add(req_id)
            units.append(
                RequirementUnit(
                    req_id=req_id,
                    text=er.requirement_text,
                    section=er.source_section,
                    version=version_label,
                    line_number=None,
                    raw_header=er.original_id,
                    is_synthetic=is_synth,
                    req_type=er.requirement_type,
                    sub_type=er.sub_type,
                    original_id=er.original_id,
                    source_page=er.source_page,
                    confidence=er.confidence,
                    requirement_id=er.requirement_id,
                )
            )

        logger.info(
            "Parsed %d requirements from Version %s (prefix=%s, FR=%d, NFR=%d)",
            len(units),
            version_label,
            self.doc_prefix,
            extraction.validation_summary.total_functional,
            extraction.validation_summary.total_non_functional,
        )
        return units


# ---------------------------------------------------------------------------
# Alignment Engine
# ---------------------------------------------------------------------------

class RequirementAligner:
    """
    Aligns requirements between Version N (earlier) and Version N+1 (later).
    Combines exact ID matching with TF-IDF cosine similarity fallback.
    """

    def __init__(self, similarity_threshold: float = 0.45):
        self.similarity_threshold = similarity_threshold

    def align(
        self,
        v1_reqs: List[RequirementUnit],
        v2_reqs: List[RequirementUnit],
    ) -> List[AlignedRequirementPair]:
        """
        Executes multi-stage alignment between Version N and Version N+1:
        1. Exact ID match
        2. Semantic TF-IDF similarity match for unaligned units
        3. Identifies Added (only in v2) and Deleted (only in v1) units
        """
        aligned_pairs: List[AlignedRequirementPair] = []

        unmatched_v1 = list(v1_reqs)
        unmatched_v2 = list(v2_reqs)

        # -------------------------------------------------------------------
        # Stage 1: Exact ID Matching (Restricted to Genuine Document-Assigned Tags)
        # -------------------------------------------------------------------
        # Build lookup table for genuine v2 requirements by normalized ID
        v2_by_id = {}
        for r2 in unmatched_v2:
            if not r2.is_synthetic:
                norm_id = self._normalize_id(r2.req_id)
                if norm_id:
                    v2_by_id.setdefault(norm_id, []).append(r2)

        matched_v1_ids = set()
        matched_v2_ids = set()

        for r1 in unmatched_v1:
            # Synthetic IDs must strictly bypass Stage 1 to prevent spurious matches
            if r1.is_synthetic:
                continue

            norm_id = self._normalize_id(r1.req_id)
            if norm_id and norm_id in v2_by_id:
                candidate_v2 = v2_by_id[norm_id][0]
                matched_v1_ids.add(r1.req_id)
                matched_v2_ids.add(candidate_v2.req_id)

                aligned_pairs.append(
                    AlignedRequirementPair(
                        req_id_v1=r1.req_id,
                        req_id_v2=candidate_v2.req_id,
                        text_v1=r1.text,
                        text_v2=candidate_v2.text,
                        section_v1=r1.section,
                        section_v2=candidate_v2.section,
                        alignment_confidence=1.0,
                        alignment_type=AlignmentType.IDENTICAL_ID,
                    )
                )

        unmatched_v1 = [r for r in unmatched_v1 if r.req_id not in matched_v1_ids]
        unmatched_v2 = [r for r in unmatched_v2 if r.req_id not in matched_v2_ids]

        # -------------------------------------------------------------------
        # Stage 2: Fallback Semantic Matching (TF-IDF + Cosine Similarity)
        # -------------------------------------------------------------------
        if unmatched_v1 and unmatched_v2:
            v1_texts = [r.text for r in unmatched_v1]
            v2_texts = [r.text for r in unmatched_v2]

            try:
                if _HAS_SKLEARN:
                    vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
                    all_texts = v1_texts + v2_texts
                    tfidf_matrix = vectorizer.fit_transform(all_texts)

                    v1_matrix = tfidf_matrix[: len(v1_texts)]
                    v2_matrix = tfidf_matrix[len(v1_texts) :]

                    sim_matrix = cosine_similarity(v1_matrix, v2_matrix)
                    scored_pairs = [
                        (float(sim_matrix[i, j]), i, j)
                        for i in range(len(v1_texts))
                        for j in range(len(v2_texts))
                    ]
                    scored_pairs.sort(key=lambda x: -x[0])
                else:
                    scored_pairs = self._pure_python_tfidf_pairs(v1_texts, v2_texts)

                used_v1_indices = set()
                used_v2_indices = set()

                # Greedy matching in descending order of similarity
                for score, i, j in scored_pairs:
                    if score < self.similarity_threshold:
                        break

                    if i in used_v1_indices or j in used_v2_indices:
                        continue

                    r1 = unmatched_v1[i]
                    r2 = unmatched_v2[j]

                    used_v1_indices.add(i)
                    used_v2_indices.add(j)

                    aligned_pairs.append(
                        AlignedRequirementPair(
                            req_id_v1=r1.req_id,
                            req_id_v2=r2.req_id,
                            text_v1=r1.text,
                            text_v2=r2.text,
                            section_v1=r1.section,
                            section_v2=r2.section,
                            alignment_confidence=round(score, 3),
                            alignment_type=AlignmentType.SEMANTIC_MATCH,
                        )
                    )

                unmatched_v1 = [r for idx, r in enumerate(unmatched_v1) if idx not in used_v1_indices]
                unmatched_v2 = [r for idx, r in enumerate(unmatched_v2) if idx not in used_v2_indices]

            except Exception as e:
                logger.warning("Semantic TF-IDF alignment encountered error (%s); proceeding with unaligned.", e)

        # -------------------------------------------------------------------
        # Stage 3: Unmatched Units (Deleted in N, Added in N+1)
        # -------------------------------------------------------------------
        for r1 in unmatched_v1:
            aligned_pairs.append(
                AlignedRequirementPair(
                    req_id_v1=r1.req_id,
                    req_id_v2=None,
                    text_v1=r1.text,
                    text_v2=None,
                    section_v1=r1.section,
                    section_v2=None,
                    alignment_confidence=1.0,
                    alignment_type=AlignmentType.DELETED,
                )
            )

        for r2 in unmatched_v2:
            aligned_pairs.append(
                AlignedRequirementPair(
                    req_id_v1=None,
                    req_id_v2=r2.req_id,
                    text_v1=None,
                    text_v2=r2.text,
                    section_v1=None,
                    section_v2=r2.section,
                    alignment_confidence=1.0,
                    alignment_type=AlignmentType.ADDED,
                )
            )

        logger.info(
            "Alignment complete: %d total aligned pairs (%d identical ID, %d semantic match, %d deleted, %d added)",
            len(aligned_pairs),
            sum(1 for p in aligned_pairs if p.alignment_type == AlignmentType.IDENTICAL_ID),
            sum(1 for p in aligned_pairs if p.alignment_type == AlignmentType.SEMANTIC_MATCH),
            sum(1 for p in aligned_pairs if p.alignment_type == AlignmentType.DELETED),
            sum(1 for p in aligned_pairs if p.alignment_type == AlignmentType.ADDED),
        )
        return aligned_pairs

    def _pure_python_tfidf_pairs(
        self,
        v1_texts: List[str],
        v2_texts: List[str],
    ) -> List[Tuple[float, int, int]]:
        """Lightweight pure-Python unigram+bigram TF-IDF cosine similarity fallback."""
        stop_words = {
            "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
            "has", "he", "in", "is", "it", "its", "of", "on", "that", "the",
            "to", "was", "were", "will", "with",
        }

        def tokenize(text: str) -> List[str]:
            tokens = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 1 and t not in stop_words]
            bigrams = [f"{tokens[k]} {tokens[k + 1]}" for k in range(len(tokens) - 1)]
            return tokens + bigrams

        docs_tokens = [tokenize(t) for t in (v1_texts + v2_texts)]
        n_docs = len(docs_tokens)
        df: Counter = Counter()
        for toks in docs_tokens:
            df.update(set(toks))

        idf: Dict[str, float] = {
            term: math.log((1.0 + n_docs) / (1.0 + freq)) + 1.0
            for term, freq in df.items()
        }

        def vectorize(toks: List[str]) -> Dict[str, float]:
            tf = Counter(toks)
            vec = {term: count * idf.get(term, 1.0) for term, count in tf.items()}
            norm = math.sqrt(sum(w * w for w in vec.values()))
            if norm > 0:
                vec = {term: w / norm for term, w in vec.items()}
            return vec

        v1_vecs = [vectorize(toks) for toks in docs_tokens[: len(v1_texts)]]
        v2_vecs = [vectorize(toks) for toks in docs_tokens[len(v1_texts) :]]

        scored_pairs: List[Tuple[float, int, int]] = []
        for i, vec1 in enumerate(v1_vecs):
            for j, vec2 in enumerate(v2_vecs):
                if not vec1 or not vec2:
                    score = 0.0
                else:
                    small, large = (vec2, vec1) if len(vec1) > len(vec2) else (vec1, vec2)
                    score = sum(w * large[t] for t, w in small.items() if t in large)
                scored_pairs.append((score, i, j))

        scored_pairs.sort(key=lambda x: -x[0])
        return scored_pairs

    def _normalize_id(self, req_id: Optional[str]) -> str:
        """Normalizes ID by stripping trailing version indicators and whitespace."""
        if not req_id:
            return ""
        # Strip trailing version suffixes (e.g. -V1, _v2.0, -final)
        cleaned = re.sub(r"[-_]v\d+(?:\.\d+)*$", "", req_id.strip(), flags=re.IGNORECASE)
        cleaned = re.sub(r"[^A-Za-z0-9]", "", cleaned).upper()
        return cleaned
