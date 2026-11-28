"""
api.routes.analyze
~~~~~~~~~~~~~~~~~~
Endpoints for single requirement analysis, Layer 5 human review decisions, and result retrieval.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from sqam_analyzer.models import (
    HumanDecisionStatus,
    PipelineExecutionResult,
    Requirement,
    SRSContext,
)
from api.services.pipeline_service import (
    get_pipeline,
    record_human_decision,
    saved_results,
    settings,
)

router = APIRouter(prefix="/api", tags=["Analysis"])


class AnalysisOptions(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    judge: Optional[str] = None  # "llm" or "laya"
    laya_threshold: Optional[float] = None
    laya_base_url: Optional[str] = None
    laya_api_key: Optional[str] = None
    auto_accept_validated: bool = False


class AnalyzeRequest(BaseModel):
    requirement: Requirement
    srs_context: Optional[SRSContext] = None
    options: Optional[AnalysisOptions] = None


class DecisionRequest(BaseModel):
    req_id: str
    status: HumanDecisionStatus
    custom_text: Optional[str] = None
    reviewer_comments: Optional[str] = None


class BulkDecisionRequest(BaseModel):
    req_ids: Optional[List[str]] = None
    status: HumanDecisionStatus
    reviewer_comments: Optional[str] = None


def get_fallback_srs_context() -> SRSContext:
    return SRSContext(
        document_title="Software Requirements Specification",
        domain_summary="General software system requirements governed by ISO/IEC/IEEE 29148 standards.",
        surrounding_requirements=[],
        glossary={},
        applicable_standards=["ISO/IEC/IEEE 29148:2018"],
    )


@router.post("/analyze", response_model=PipelineExecutionResult)
def analyze_single_requirement(payload: AnalyzeRequest):
    """
    Executes the 5-layer SQAM analysis pipeline for a single requirement statement.
    """
    req = payload.requirement
    ctx = payload.srs_context or get_fallback_srs_context()
    opts = payload.options or AnalysisOptions()

    provider = opts.provider or settings.provider
    model = opts.model or settings.model
    temperature = opts.temperature if opts.temperature is not None else settings.temperature
    judge = opts.judge or settings.judge
    laya_threshold = opts.laya_threshold if opts.laya_threshold is not None else settings.laya_threshold

    try:
        pipeline = get_pipeline(
            provider=provider,
            model=model,
            judge=judge,
            laya_threshold=laya_threshold,
            laya_base_url=opts.laya_base_url,
            laya_api_key=opts.laya_api_key,
        )
        result = pipeline.analyze_requirement(
            requirement=req,
            srs_context=ctx,
            temperature=temperature,
            auto_accept_validated=opts.auto_accept_validated,
        )

        # Store in memory for human decision submission and retrieval
        saved_results[req.req_id] = result
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/decision", response_model=PipelineExecutionResult)
def submit_human_decision(payload: DecisionRequest):
    """
    Records a Layer 5 human review decision (ACCEPTED, REJECTED, EDITED_BY_HUMAN).
    """
    try:
        updated = record_human_decision(
            result_id=payload.req_id,
            status=payload.status,
            custom_text=payload.custom_text,
            reviewer_comments=payload.reviewer_comments,
        )
        return updated
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Result with req_id '{payload.req_id}' not found.")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/decision/bulk", response_model=List[PipelineExecutionResult])
def submit_bulk_human_decision(payload: BulkDecisionRequest):
    """
    Records a Layer 5 human review decision (ACCEPTED or REJECTED) for multiple or all requirements in one click.
    """
    target_ids = payload.req_ids if payload.req_ids is not None else list(saved_results.keys())
    updated_results: List[PipelineExecutionResult] = []

    for req_id in target_ids:
        if req_id in saved_results:
            try:
                updated = record_human_decision(
                    result_id=req_id,
                    status=payload.status,
                    reviewer_comments=payload.reviewer_comments,
                )
                updated_results.append(updated)
            except Exception:
                continue

    return updated_results


@router.get("/results", response_model=List[PipelineExecutionResult])
def list_results():
    """Returns all saved requirement analysis results."""
    return list(saved_results.values())


@router.get("/results/{req_id}", response_model=PipelineExecutionResult)
def get_single_result(req_id: str):
    """Retrieves a single saved requirement analysis result by its req_id."""
    if req_id not in saved_results:
        raise HTTPException(status_code=404, detail=f"Result with req_id '{req_id}' not found.")
    return saved_results[req_id]


@router.delete("/results/{req_id}")
def delete_single_result(req_id: str):
    """Deletes a saved result from memory."""
    if req_id in saved_results:
        del saved_results[req_id]
        return {"status": "deleted", "req_id": req_id}
    raise HTTPException(status_code=404, detail=f"Result with req_id '{req_id}' not found.")


@router.delete("/results")
def clear_all_results():
    """Clears all saved results from memory."""
    saved_results.clear()
    return {"status": "cleared"}
