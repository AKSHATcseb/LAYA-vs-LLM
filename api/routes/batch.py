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
    status: str  # "queued", "running", "completed", "failed"
    total_requirements: int
    processed_count: int
    progress_percentage: float
    current_req_id: Optional[str] = None
    results: List[PipelineExecutionResult] = []
    error_message: Optional[str] = None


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
    judge = options.judge or settings.judge
    laya_threshold = options.laya_threshold if options.laya_threshold is not None else settings.laya_threshold

    try:
        pipeline = get_pipeline(
            provider=provider,
            model=model,
            judge=judge,
            laya_threshold=laya_threshold,
        )

        for idx, req in enumerate(requirements):
            job["current_req_id"] = req.req_id
            job["processed_count"] = idx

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

        job["status"] = "completed"
        job["current_req_id"] = None
    except Exception as exc:
        logger.exception("Batch job %s failed", job_id)
        job["status"] = "failed"
        job["error_message"] = str(exc)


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

    batch_jobs[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "total_requirements": len(payload.requirements),
        "processed_count": 0,
        "progress_percentage": 0.0,
        "current_req_id": None,
        "results": [],
        "error_message": None,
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
