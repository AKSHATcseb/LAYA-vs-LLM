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
from api.routes.analyze import AnalysisOptions, get_fallback_srs_context
from api.services.pipeline_service import (
    batch_jobs,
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
async def parse_srs_file(file: UploadFile = File(...)):
    """
    Parses an uploaded SRS file (.txt, .md, .pdf, or .json) into structured Requirements.
    """
    filename = file.filename or "uploaded_srs.txt"
    suffix = Path(filename).suffix.lower()

    content = await file.read()

    # JSON handling
    if suffix == ".json":
        try:
            raw_json = json.loads(content.decode("utf-8"))
            parsed_reqs: List[Requirement] = []
            if isinstance(raw_json, list):
                for idx, item in enumerate(raw_json):
                    if isinstance(item, dict):
                        # Support benchmark pair schema or plain requirement schema
                        if "v1" in item and isinstance(item["v1"], dict):
                            v1 = item["v1"]
                            parsed_reqs.append(Requirement(
                                req_id=v1.get("req_id", f"REQ-{idx+1}"),
                                text=v1.get("text", ""),
                                req_type=v1.get("req_type", "Functional"),
                                section=v1.get("section"),
                            ))
                        elif "req_id" in item and "text" in item:
                            parsed_reqs.append(Requirement(
                                req_id=item["req_id"],
                                text=item["text"],
                                req_type=item.get("req_type", "Functional"),
                                section=item.get("section"),
                            ))
                        elif "text" in item:
                            parsed_reqs.append(Requirement(
                                req_id=f"REQ-{idx+1}",
                                text=item["text"],
                                req_type="Functional",
                            ))
            return BatchParseResponse(
                document_title=filename,
                requirements=parsed_reqs,
                total_count=len(parsed_reqs),
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to parse JSON benchmark: {e}")

    # Text, Markdown, or PDF
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        parser = SRSParser()
        units = parser.parse_document(Path(tmp_path), version_label="N")
        reqs = [
            Requirement(
                req_id=u.req_id,
                text=u.text,
                section=u.section,
                req_type="Functional",
            )
            for u in units
        ]
        return BatchParseResponse(
            document_title=Path(filename).stem,
            requirements=reqs,
            total_count=len(reqs),
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {exc}")
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


@router.post("/parse-text", response_model=BatchParseResponse)
def parse_raw_text(text: str = Form(...), title: Optional[str] = Form(None)):
    """
    Parses pasted raw specification text into structured requirements.
    """
    try:
        parser = SRSParser()
        units = parser.parse_text(text, version_label="N")
        reqs = [
            Requirement(
                req_id=u.req_id,
                text=u.text,
                section=u.section,
                req_type="Functional",
            )
            for u in units
        ]
        return BatchParseResponse(
            document_title=title or "Pasted Specification",
            requirements=reqs,
            total_count=len(reqs),
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse text: {exc}")


@router.post("/start", response_model=Dict[str, str])
def start_batch_analysis(payload: StartBatchRequest, background_tasks: BackgroundTasks):
    """
    Spawns an asynchronous batch analysis job and returns the job_id immediately.
    """
    if not payload.requirements:
        raise HTTPException(status_code=400, detail="Requirement list cannot be empty.")

    job_id = str(uuid.uuid4())
    context = payload.srs_context or get_fallback_srs_context()
    options = payload.options or AnalysisOptions()
    judge = (options.judge or settings.judge).lower()
    model = options.model or settings.model
    pipeline_label = "LAYA Integrated" if judge == "laya" else f"Pure LLM ({model})"

    batch_jobs[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "total_requirements": len(payload.requirements),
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
        requirements=payload.requirements,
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
