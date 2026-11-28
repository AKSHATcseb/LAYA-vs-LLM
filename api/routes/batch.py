"""
api.routes.batch
~~~~~~~~~~~~~~~~
Batch requirement ingestion, file parsing (.txt, .md, .pdf, .json), and asynchronous execution tracking.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from sqam_analyzer.models import (
    PipelineExecutionResult,
    Requirement,
    SRSContext,
)
from srs_evolution.aligner import SRSParser
from srs_evolution.extractor import SRSRequirementExtractor, validate_extracted_requirements
from srs_evolution.models import SRSExtractionResult
from api.routes.analyze import AnalysisOptions, get_fallback_srs_context
from api.services.pipeline_service import (
    batch_jobs,
    get_llm_client,
    get_pipeline,
    saved_results,
    settings,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/batch", tags=["Batch Processing"])


class BatchParseResponse(BaseModel):
    document_title: str
    requirements: List[Requirement]
    total_count: int
    extracted_requirements: List[Dict[str, Any]] = Field(default_factory=list)
    ambiguous_statements: List[Dict[str, Any]] = Field(default_factory=list)
    validation_summary: Optional[Dict[str, Any]] = None
    document_structure: Optional[Dict[str, Any]] = None
    conventions: Dict[str, str] = Field(default_factory=dict)
    srs_context: Optional[SRSContext] = None
    extraction_metadata: Optional[Dict[str, Any]] = None


def _build_parse_response(
    extraction: SRSExtractionResult,
    document_title: str,
) -> BatchParseResponse:
    """Validates and converts an SRSExtractionResult into BatchParseResponse preserving traceability & context."""
    validated_reqs, _rejected = validate_extracted_requirements(extraction.requirements)
    reqs: List[Requirement] = []
    seen_ids = set()

    for er in validated_reqs:
        base_id = er.original_id if er.original_id else er.requirement_id
        req_id = base_id
        if req_id in seen_ids:
            req_id = er.requirement_id
        if req_id in seen_ids:
            req_id = f"{er.requirement_id}-{len(seen_ids)+1}"
        seen_ids.add(req_id)

        reqs.append(
            Requirement(
                req_id=req_id,
                text=er.requirement_text,
                req_type=er.requirement_type,
                category=er.category,
                section=er.source_section,
                original_id=er.original_id,
                source_page=er.source_page,
                source_type=er.source_type,
                implementation_phase=er.implementation_phase,
                confidence=er.confidence,
                validation_status=er.validation_status,
                sub_type=er.sub_type,
            )
        )

    srs_ctx = SRSContext(
        document_title=document_title or extraction.document_title,
        domain_summary=extraction.domain_summary or f"Software Requirements Specification for {document_title}.",
        surrounding_requirements=extraction.surrounding_requirements[:15],
        glossary=extraction.glossary,
        applicable_standards=["ISO/IEC/IEEE 29148:2018"],
    )

    return BatchParseResponse(
        document_title=document_title,
        requirements=reqs,
        total_count=len(reqs),
        extracted_requirements=[r.model_dump() for r in validated_reqs],
        ambiguous_statements=[a.model_dump() for a in extraction.ambiguous_statements],
        validation_summary=extraction.validation_summary.model_dump(),
        document_structure=extraction.document_structure,
        conventions=extraction.conventions,
        srs_context=srs_ctx,
        extraction_metadata=extraction.extraction_metadata,
    )


def _resolve_optional_extractor_llm(
    provider: Optional[str] = None,
    model: Optional[str] = None,
):
    """Returns a live LLM client for extraction when configured (non-mock), else None."""
    eff_provider = (provider or settings.provider or "mock").strip().lower()
    if eff_provider == "mock":
        return None
    eff_model = model or settings.model
    try:
        return get_llm_client(provider=eff_provider, model=eff_model)
    except Exception as exc:
        logger.warning("Could not initialize '%s' LLM for document extraction (%s); falling back to deterministic extractor.", eff_provider, exc)
        return None


class StartBatchRequest(BaseModel):
    requirements: List[Requirement]
    srs_context: Optional[SRSContext] = None
    options: Optional[AnalysisOptions] = None


class BatchJobStatus(BaseModel):
    job_id: str
    status: str  # "queued", "running", "completed", "failed", "cancelled"
    total_requirements: int
    processed_count: int
    progress_percentage: float
    current_req_id: Optional[str] = None
    results: List[PipelineExecutionResult] = []
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = None
    avg_time_per_req: Optional[float] = None
    pipeline_mode: Optional[str] = None
    judge: Optional[str] = None
    model_name: Optional[str] = None
    start_time: Optional[float] = None
    completed_at: Optional[float] = None


def run_batch_job_sync(
    job_id: str,
    requirements: List[Requirement],
    context: SRSContext,
    options: AnalysisOptions,
):
    """Executes the pipeline sequentially on the batch, updating job state after each item."""
    job = batch_jobs[job_id]
    job["status"] = "running"

    provider = options.provider or settings.provider
    model = options.model or settings.model
    temperature = options.temperature if options.temperature is not None else settings.temperature
    judge = (options.judge or settings.judge).lower()
    laya_threshold = options.laya_threshold if options.laya_threshold is not None else settings.laya_threshold

    pipeline_label = "LAYA Integrated" if judge == "laya" else f"Pure LLM ({model})"
    job["pipeline_mode"] = pipeline_label
    job["judge"] = judge
    job["model_name"] = model

    job_start_perf = time.perf_counter()
    job["start_time"] = time.time()

    try:
        pipeline = get_pipeline(
            provider=provider,
            model=model,
            judge=judge,
            laya_threshold=laya_threshold,
            laya_base_url=options.laya_base_url,
            laya_api_key=options.laya_api_key,
        )

        for idx, req in enumerate(requirements):
            # Check if job was cancelled by user
            if job.get("cancel_requested"):
                logger.info("Batch job %s cancelled by user.", job_id)
                job["status"] = "cancelled"
                job["current_req_id"] = None
                elapsed = time.perf_counter() - job_start_perf
                job["duration_seconds"] = round(elapsed, 2)
                if idx > 0:
                    job["avg_time_per_req"] = round(elapsed / idx, 2)
                return

            job["current_req_id"] = req.req_id
            job["processed_count"] = idx

            # Check if requirement was already successfully completed in a prior run
            existing = saved_results.get(req.req_id)
            if existing and existing.status == "completed" and existing.layer1_result is not None:
                logger.info("Requirement %s already completed successfully. Skipping to save time and API quota.", req.req_id)
                job["results"].append(existing)
                job["processed_count"] = idx + 1
                job["progress_percentage"] = round(((idx + 1) / len(requirements)) * 100, 1)
                elapsed = time.perf_counter() - job_start_perf
                job["duration_seconds"] = round(elapsed, 2)
                job["avg_time_per_req"] = round(elapsed / (idx + 1), 2)
                continue

            res = pipeline.analyze_requirement(
                requirement=req,
                srs_context=context,
                temperature=temperature,
                auto_accept_validated=options.auto_accept_validated,
            )

            job["results"].append(res)
            # Save into global results store as well
            saved_results[req.req_id] = res

            job["processed_count"] = idx + 1
            job["progress_percentage"] = round(((idx + 1) / len(requirements)) * 100, 1)
            elapsed = time.perf_counter() - job_start_perf
            job["duration_seconds"] = round(elapsed, 2)
            job["avg_time_per_req"] = round(elapsed / (idx + 1), 2)

        total_dur = time.perf_counter() - job_start_perf
        job["status"] = "completed"
        job["current_req_id"] = None
        job["duration_seconds"] = round(total_dur, 2)
        job["avg_time_per_req"] = round(total_dur / max(1, len(requirements)), 2)
        job["completed_at"] = time.time()
    except Exception as exc:
        logger.exception("Batch job %s failed", job_id)
        job["status"] = "failed"
        job["error_message"] = str(exc)
        total_dur = time.perf_counter() - job_start_perf
        job["duration_seconds"] = round(total_dur, 2)
        job["completed_at"] = time.time()


@router.post("/parse", response_model=BatchParseResponse)
async def parse_srs_file(
    file: UploadFile = File(...),
    provider: Optional[str] = Form(None),
    model: Optional[str] = Form(None),
):
    """
    Parses an uploaded SRS file (.txt, .md, .pdf, .docx, or .json) into structured
    Functional and Non-Functional Requirements via two-pass extraction.
    """
    filename = file.filename or "uploaded_srs.txt"
    suffix = Path(filename).suffix.lower()

    if suffix not in (".json", ".pdf", ".docx", ".md", ".markdown", ".txt", ""):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Supported formats: .pdf, .docx, .md, .txt, .json",
        )

    content = await file.read()

    # JSON handling
    if suffix == ".json":
        try:
            raw_json = json.loads(content.decode("utf-8"))
            items = raw_json.get("requirements", raw_json) if isinstance(raw_json, dict) else raw_json
            parsed_reqs: List[Requirement] = []
            if isinstance(items, list):
                for idx, item in enumerate(items):
                    if isinstance(item, dict):
                        if "v1" in item and isinstance(item["v1"], dict):
                            v1 = item["v1"]
                            parsed_reqs.append(Requirement(
                                req_id=v1.get("req_id", f"REQ-{idx+1}"),
                                text=v1.get("text", ""),
                                req_type=v1.get("req_type", "Functional"),
                                section=v1.get("section"),
                            ))
                        elif "requirement_text" in item:
                            parsed_reqs.append(Requirement(
                                req_id=item.get("original_id") or item.get("requirement_id") or f"REQ-{idx+1}",
                                text=item["requirement_text"],
                                req_type=item.get("requirement_type", "Functional"),
                                section=item.get("source_section"),
                                original_id=item.get("original_id"),
                                source_page=item.get("source_page"),
                                confidence=item.get("confidence"),
                                sub_type=item.get("sub_type"),
                            ))
                        elif "req_id" in item and "text" in item:
                            parsed_reqs.append(Requirement(
                                req_id=item["req_id"],
                                text=item["text"],
                                req_type=item.get("req_type", "Functional"),
                                section=item.get("section"),
                                original_id=item.get("original_id"),
                                source_page=item.get("source_page"),
                                confidence=item.get("confidence"),
                            ))
                        elif "text" in item:
                            parsed_reqs.append(Requirement(
                                req_id=f"REQ-{idx+1}",
                                text=item["text"],
                                req_type=item.get("req_type", "Functional"),
                                section=item.get("section"),
                            ))
            return BatchParseResponse(
                document_title=filename,
                requirements=parsed_reqs,
                total_count=len(parsed_reqs),
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse JSON benchmark: {e}")

    # PDF, DOCX, Markdown, or Text
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix or ".txt") as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        llm_client = _resolve_optional_extractor_llm(provider=provider, model=model)
        extractor = SRSRequirementExtractor(llm_client=llm_client)
        extraction = extractor.extract_from_file(Path(tmp_path), temperature=0.0)
        return _build_parse_response(extraction, Path(filename).stem)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {exc}")
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


@router.post("/parse-text", response_model=BatchParseResponse)
def parse_raw_text(
    text: str = Form(...),
    title: Optional[str] = Form(None),
    provider: Optional[str] = Form(None),
    model: Optional[str] = Form(None),
):
    """
    Parses pasted raw specification text into structured Functional/Non-Functional requirements.
    """
    try:
        doc_title = title or "Pasted Specification"
        llm_client = _resolve_optional_extractor_llm(provider=provider, model=model)
        extractor = SRSRequirementExtractor(llm_client=llm_client)
        extraction = extractor.extract_from_text(text, title=doc_title, temperature=0.0)
        return _build_parse_response(extraction, doc_title)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse text: {exc}")


@router.get("/cache-stats")
def get_batch_cache_stats():
    """Returns statistics for content-addressed extraction cache."""
    from srs_evolution.extraction_cache import get_extraction_cache
    return get_extraction_cache().get_stats()


@router.post("/clear-cache")
def clear_batch_cache():
    """Clears the content-addressed extraction cache."""
    from srs_evolution.extraction_cache import get_extraction_cache
    get_extraction_cache().clear()
    return {"status": "success", "message": "Extraction cache successfully cleared."}


def _filter_valid_batch_requirements(requirements: List[Requirement]) -> List[Requirement]:
    """Pre-storage sanity guard ensuring only non-empty valid requirements enter batch execution."""
    return [r for r in requirements if r.text and len(r.text.strip()) >= 6 and r.req_id]


@router.post("/start", response_model=Dict[str, str])
def start_batch_analysis(payload: StartBatchRequest, background_tasks: BackgroundTasks):
    """
    Spawns an asynchronous batch analysis job after validating confirmed requirements.
    """
    valid_reqs = _filter_valid_batch_requirements(payload.requirements)
    if not valid_reqs:
        raise HTTPException(status_code=400, detail="Requirement list contains no valid requirements.")

    job_id = str(uuid.uuid4())
    context = payload.srs_context or get_fallback_srs_context()
    options = payload.options or AnalysisOptions()
    judge = (options.judge or settings.judge).lower()
    model = options.model or settings.model
    pipeline_label = "LAYA Integrated" if judge == "laya" else f"Pure LLM ({model})"

    batch_jobs[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "total_requirements": len(valid_reqs),
        "processed_count": 0,
        "progress_percentage": 0.0,
        "current_req_id": None,
        "results": [],
        "error_message": None,
        "duration_seconds": None,
        "avg_time_per_req": None,
        "pipeline_mode": pipeline_label,
        "judge": judge,
        "model_name": model,
        "start_time": None,
        "completed_at": None,
    }

    background_tasks.add_task(
        run_batch_job_sync,
        job_id=job_id,
        requirements=valid_reqs,
        context=context,
        options=options,
    )

    return {"job_id": job_id, "status": "queued"}


@router.get("/jobs/{job_id}", response_model=BatchJobStatus)
def get_batch_job_status(job_id: str):
    """
    Polls the live progress and incremental results of a running or completed batch job.
    """
    if job_id not in batch_jobs:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")

    data = batch_jobs[job_id]
    return BatchJobStatus(**data)


@router.post("/jobs/{job_id}/cancel")
def cancel_batch_job(job_id: str):
    """
    Cancels an active or queued batch evaluation job.
    """
    if job_id not in batch_jobs:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")

    job = batch_jobs[job_id]
    job["cancel_requested"] = True
    job["status"] = "cancelled"
    job["current_req_id"] = None
    logger.info("Batch job %s cancellation flagged.", job_id)
    return {"job_id": job_id, "status": "cancelled"}


@router.post("/reset")
def reset_batch_state():
    """
    Cancels any active batch job and resets saved results to start a completely new analysis.
    """
    for jid, job in batch_jobs.items():
        if job.get("status") in ["queued", "running"]:
            job["cancel_requested"] = True
            job["status"] = "cancelled"
            job["current_req_id"] = None
    saved_results.clear()
    logger.info("Batch state and saved results reset.")
    return {"status": "reset", "message": "Batch evaluation reset successfully."}
