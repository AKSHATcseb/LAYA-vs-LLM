"""
api.routes.evolution
~~~~~~~~~~~~~~~~~~~~
Endpoints for historical SRS version alignment, change classification, and semantic correspondence.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from srs_evolution.models import (
    AlignedRequirementPair,
    BenchmarkSummaryReport,
    ChangeCategory,
    CorrespondenceRating,
    EvolutionBenchmarkResult,
    HistoricalChangeRecord,
    RequirementUnit,
)
from srs_evolution.pipeline import HistoricalEvolutionPipeline
from api.routes.analyze import AnalysisOptions, get_fallback_srs_context
from api.services.pipeline_service import (
    ANALYZER_DIR,
    get_llm_client,
    settings,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/evolution", tags=["SRS Evolution"])

SRS_DOC_DIR = ANALYZER_DIR / "srs doc versions"


class CompareRequest(BaseModel):
    project_name: Optional[str] = None
    v_n_text: Optional[str] = None
    v_n1_text: Optional[str] = None
    similarity_threshold: float = 0.45
    options: Optional[AnalysisOptions] = None


class CompareResponse(BaseModel):
    project_name: Optional[str] = None
    aligned_pairs: List[Dict[str, Any]]
    change_records: List[Dict[str, Any]]
    benchmark_results: List[Dict[str, Any]]
    summary_report: Dict[str, Any]


@router.get("/projects")
def list_available_projects():
    """Returns a list of the 15 versioned SRS projects available on disk."""
    if not SRS_DOC_DIR.exists():
        return []

    projects = []
    for item in sorted(SRS_DOC_DIR.iterdir()):
        if item.is_dir():
            files = [f.name for f in item.iterdir() if f.is_file() and not f.name.startswith(".")]
            projects.append({
                "project_id": item.name,
                "name": item.name.replace("_", " "),
                "files": sorted(files),
            })
    return projects


@router.get("/benchmarks")
def list_benchmark_files():
    """Lists available pre-compiled benchmark datasets."""
    benchmarks = []
    candidates = [
        ("sample_benchmark.json", "Sample Benchmark (4 Multi-Domain Cases)"),
        ("benchmark_15_projects.json", "15-Project Historical Ground Truth Benchmark"),
    ]
    for filename, desc in candidates:
        path = ANALYZER_DIR / filename
        if path.exists():
            benchmarks.append({
                "filename": filename,
                "title": desc,
                "size_bytes": path.stat().st_size,
            })
    return benchmarks


@router.get("/benchmarks/{filename}")
def get_benchmark_content(filename: str):
    """Loads and returns the content of a benchmark JSON file."""
    path = ANALYZER_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Benchmark file not found.")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/compare", response_model=CompareResponse)
def compare_versions(payload: CompareRequest):
    """
    Executes version alignment and change classification between Version N and Version N+1.
    """
    opts = payload.options or AnalysisOptions()
    provider = opts.provider or settings.provider
    model = opts.model or settings.model
    temp = opts.temperature if opts.temperature is not None else settings.temperature

    llm = get_llm_client(provider=provider, model=model)
    evo_pipeline = HistoricalEvolutionPipeline(
        llm_client=llm,
        similarity_threshold=payload.similarity_threshold,
    )

    v_n_source = payload.v_n_text
    v_n1_source = payload.v_n1_text

    # If project name is given, locate the files
    if payload.project_name:
        p_dir = SRS_DOC_DIR / payload.project_name
        if not p_dir.exists():
            raise HTTPException(status_code=404, detail=f"Project folder '{payload.project_name}' not found.")
        files = sorted([f for f in p_dir.iterdir() if f.is_file() and not f.name.startswith(".")])
        if len(files) < 2:
            raise HTTPException(status_code=400, detail=f"Project must have at least 2 versions. Found {len(files)}.")
        v_n_source = str(files[0])
        v_n1_source = str(files[-1])

    if not v_n_source or not v_n1_source:
        raise HTTPException(status_code=400, detail="Either project_name or both v_n_text and v_n1_text must be provided.")

    try:
        res = evo_pipeline.run_comparison(
            v_n_source=v_n_source,
            v_n1_source=v_n1_source,
            srs_context=get_fallback_srs_context(),
            run_analyzer=True,
            temperature=temp,
        )

        summary_obj = res.get("summary") or res.get("summary_report") or BenchmarkSummaryReport()
        summary_dict = summary_obj.model_dump() if hasattr(summary_obj, "model_dump") else (summary_obj if isinstance(summary_obj, dict) else {})

        return CompareResponse(
            project_name=payload.project_name,
            aligned_pairs=[p.model_dump() for p in res.get("aligned_pairs", [])],
            change_records=[r.model_dump() for r in res.get("change_records", [])],
            benchmark_results=[b.model_dump() for b in res.get("benchmark_results", [])],
            summary_report=summary_dict,
        )
    except Exception as exc:
        logger.exception("Evolution comparison failed")
        raise HTTPException(status_code=500, detail=str(exc))
