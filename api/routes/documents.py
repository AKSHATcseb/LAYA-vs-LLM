"""
api.routes.documents
~~~~~~~~~~~~~~~~~~~~
Persistent SRS document workspaces and per-requirement synchronous analysis endpoints.
Replaces ephemeral in-memory batch state with SQLAlchemy (Postgres/Neon or SQLite) persistence
and client-driven per-requirement execution suitable for Vercel serverless deployments.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from sqam_analyzer.models import (
    HumanDecision,
    HumanDecisionStatus,
    Layer1Output,
    Layer2Output,
    Layer3Output,
    Layer4Output,
    Layer5Output,
    PipelineExecutionResult,
    Requirement,
    SRSContext,
)
from srs_evolution.extractor import SRSRequirementExtractor

from api.db import repository as repo
from api.db.engine import get_db, get_db_info
from api.routes.analyze import AnalysisOptions, get_fallback_srs_context
from api.routes.batch import _build_parse_response, _resolve_optional_extractor_llm
from api.services.pipeline_service import (
    export_results_to_csv,
    export_results_to_json,
    export_results_to_pdf,
    get_pipeline,
    settings,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Documents & Workspaces"])


# ---------------------------------------------------------------------------
# Request / Response Schemas
# ---------------------------------------------------------------------------

class RequirementInput(BaseModel):
    req_id: Optional[str] = None
    text: str
    requirement_type: Optional[str] = None
    req_type: Optional[str] = None
    section: Optional[str] = None
    page: Optional[int] = None
    source_page: Optional[int] = None


class CreateDocumentPayload(BaseModel):
    title: Optional[str] = None
    source_filename: Optional[str] = None
    content_hash: Optional[str] = None
    raw_text: Optional[str] = None
    requirements: Optional[List[RequirementInput]] = None
    srs_context: Optional[Dict[str, Any]] = None
    settings_snapshot: Optional[Dict[str, Any]] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    reopen_existing: bool = False


class AnalyzeRequirementPayload(BaseModel):
    force: bool = False
    options: Optional[AnalysisOptions] = None
    settings: Optional[AnalysisOptions] = None


class DocDecisionPayload(BaseModel):
    status: str
    modified_text: Optional[str] = None
    custom_text: Optional[str] = None
    comments: Optional[str] = None
    reviewer_comments: Optional[str] = None
    author: str = "reviewer"


class DocBulkDecisionPayload(BaseModel):
    requirement_ids: Optional[List[str]] = None
    status: str
    comments: Optional[str] = None
    reviewer_comments: Optional[str] = None
    author: str = "reviewer"


class ResetRequirementPayload(BaseModel):
    clear_analysis: bool = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_rate_limit_error(message: Optional[str]) -> bool:
    if not message:
        return False
    lower = message.lower()
    return any(
        token in lower
        for token in (
            "429",
            "rate limit",
            "rate_limit",
            "quota",
            "resourceexhausted",
            "resource_exhausted",
            "too many requests",
        )
    )


def _current_settings_snapshot(overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    snap = {
        "provider": settings.provider,
        "model": settings.model,
        "temperature": settings.temperature,
        "judge": settings.judge,
        "laya_threshold": settings.laya_threshold,
    }
    if overrides:
        for k, v in overrides.items():
            if v is not None:
                snap[k] = v
    return snap


def _build_srs_context(doc_ctx: Optional[Dict[str, Any]], doc_title: str) -> SRSContext:
    if doc_ctx and isinstance(doc_ctx, dict) and doc_ctx.get("domain_summary"):
        try:
            return SRSContext(**doc_ctx)
        except Exception:
            pass
    fallback = get_fallback_srs_context()
    fallback.document_title = doc_title or fallback.document_title
    return fallback


def _row_to_pipeline_result(req_row: Any) -> PipelineExecutionResult:
    """Reconstruct PipelineExecutionResult from a RequirementModel DB row for exports."""
    req_obj = Requirement(
        req_id=req_row.req_id,
        text=req_row.text,
        req_type="Non-Functional" if req_row.requirement_type == "non_functional" else "Functional",
        section=req_row.section,
        source_page=req_row.page,
    )

    if isinstance(req_row.execution_result, dict):
        try:
            res = PipelineExecutionResult(**req_row.execution_result)
            # Synchronize persisted human decision onto layer5_result
            if res.layer5_result is not None and req_row.human_decision:
                hd = req_row.human_decision
                status_str = hd.get("status") or "pending_review"
                try:
                    enum_status = HumanDecisionStatus(status_str)
                except ValueError:
                    enum_status = (
                        HumanDecisionStatus.EDITED_BY_HUMAN
                        if req_row.human_status == "modified"
                        else HumanDecisionStatus.PENDING_REVIEW
                    )
                res.layer5_result.human_decision = HumanDecision(
                    status=enum_status,
                    final_text=req_row.final_text or hd.get("final_text") or req_row.text,
                    reviewer_comments=hd.get("reviewer_comments"),
                    decision_timestamp=hd.get("decision_timestamp"),
                )
            return res
        except Exception as exc:
            logger.debug("Could not deserialize execution_result for %s: %s", req_row.id, exc)

    # Lightweight fallback for unanalyzed or partially populated rows
    l1 = Layer1Output(**req_row.layer1_output) if isinstance(req_row.layer1_output, dict) else None
    l2 = Layer2Output(**req_row.layer2_output) if isinstance(req_row.layer2_output, dict) else None
    l3 = Layer3Output(**req_row.layer3_output) if isinstance(req_row.layer3_output, dict) else None
    l4 = Layer4Output(**req_row.layer4_output) if isinstance(req_row.layer4_output, dict) else None

    l5 = Layer5Output(
        req_id=req_row.req_id,
        original_text=req_row.text,
        refined_text=l3.refined_text if l3 else None,
        human_decision=HumanDecision(
            status=HumanDecisionStatus.EDITED_BY_HUMAN
            if req_row.human_status == "modified"
            else HumanDecisionStatus(req_row.human_status)
            if req_row.human_status in ("pending_review", "accepted", "rejected")
            else HumanDecisionStatus.PENDING_REVIEW,
            final_text=req_row.final_text or req_row.text,
            reviewer_comments=(req_row.human_decision or {}).get("reviewer_comments"),
            decision_timestamp=(req_row.human_decision or {}).get("decision_timestamp"),
        ),
    )

    return PipelineExecutionResult(
        requirement=req_obj,
        layer1_result=l1,
        layer2_result=l2,
        layer3_result=l3,
        layer4_result=l4,
        layer5_result=l5,
        status=req_row.analysis_status,
        error_message=req_row.error_message,
    )


# ---------------------------------------------------------------------------
# Health Endpoint
# ---------------------------------------------------------------------------

@router.get("/health/db")
def database_health_check():
    """Reports active database dialect (postgresql/sqlite), pool mode, and connectivity."""
    info = get_db_info()
    return info


# ---------------------------------------------------------------------------
# Document Workspace Endpoints
# ---------------------------------------------------------------------------

@router.post("/documents")
async def create_document_workspace(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Create a persistent SRS document workspace.
    Accepts either:
      1) multipart/form-data with `file` (.pdf, .docx, .txt, .md, .json) or `text`
      2) application/json with `requirements` list (pre-parsed) or `raw_text`
    All extracted requirements are saved immediately with `analysis_status='queued'`.
    """
    content_type = (request.headers.get("content-type") or "").lower()

    if "multipart/form-data" in content_type:
        form = await request.form()
        upload_file = form.get("file")
        raw_text_field = form.get("text")
        title_field = form.get("title")
        provider = form.get("provider")
        model = form.get("model")
        reopen_existing = str(form.get("reopen_existing") or "").lower() == "true"

        if upload_file is not None and hasattr(upload_file, "read"):
            filename = upload_file.filename or "uploaded_srs.txt"
            content_bytes = await upload_file.read()
            if not content_bytes:
                raise HTTPException(status_code=400, detail="Uploaded file is empty.")

            content_hash = repo.compute_content_hash(content_bytes)
            if reopen_existing:
                existing = repo.get_document_by_hash(db, content_hash)
                if existing is not None:
                    return {**existing.to_dict(include_requirements=True), "reopened": True}

            suffix = Path(filename).suffix.lower()
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix or ".txt") as tmp:
                tmp.write(content_bytes)
                tmp_path = tmp.name

            try:
                llm_client = _resolve_optional_extractor_llm(
                    provider=str(provider) if provider else None,
                    model=str(model) if model else None,
                )
                extractor = SRSRequirementExtractor(llm_client=llm_client)
                extraction = extractor.extract_from_file(Path(tmp_path), temperature=0.0)
                doc_title = str(title_field) if title_field else Path(filename).stem
                parsed = _build_parse_response(extraction, doc_title)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Failed to parse uploaded file: {exc}")
            finally:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

            reqs_data = [r.model_dump() for r in parsed.requirements]
            srs_ctx = parsed.srs_context.model_dump() if parsed.srs_context else {}
            settings_snap = _current_settings_snapshot(
                {"provider": str(provider) if provider else None, "model": str(model) if model else None}
            )
            doc = repo.create_document(
                session=db,
                title=parsed.document_title,
                source_filename=filename,
                content_hash=content_hash,
                requirements_data=reqs_data,
                srs_context=srs_ctx,
                settings_snapshot=settings_snap,
            )
            return doc.to_dict(include_requirements=True)

        elif raw_text_field:
            raw_text_str = str(raw_text_field)
            doc_title = str(title_field) if title_field else "Pasted Specification"
            content_hash = repo.compute_content_hash(raw_text_str)
            if reopen_existing:
                existing = repo.get_document_by_hash(db, content_hash)
                if existing is not None:
                    return {**existing.to_dict(include_requirements=True), "reopened": True}

            try:
                llm_client = _resolve_optional_extractor_llm(
                    provider=str(provider) if provider else None,
                    model=str(model) if model else None,
                )
                extractor = SRSRequirementExtractor(llm_client=llm_client)
                extraction = extractor.extract_from_text(raw_text_str, title=doc_title, temperature=0.0)
                parsed = _build_parse_response(extraction, doc_title)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Failed to parse text: {exc}")

            reqs_data = [r.model_dump() for r in parsed.requirements]
            srs_ctx = parsed.srs_context.model_dump() if parsed.srs_context else {}
            settings_snap = _current_settings_snapshot(
                {"provider": str(provider) if provider else None, "model": str(model) if model else None}
            )
            doc = repo.create_document(
                session=db,
                title=parsed.document_title,
                source_filename="pasted_specification.txt",
                content_hash=content_hash,
                requirements_data=reqs_data,
                srs_context=srs_ctx,
                settings_snapshot=settings_snap,
            )
            return doc.to_dict(include_requirements=True)

        raise HTTPException(status_code=400, detail="Multipart request must include 'file' or 'text'.")

    # JSON body path
    try:
        raw_body = await request.json()
        payload = CreateDocumentPayload(**raw_body)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}")

    doc_title = payload.title or payload.source_filename or "Untitled SRS Document"
    source_filename = payload.source_filename or "manual_input.json"

    if payload.requirements:
        reqs_data = [r.model_dump() for r in payload.requirements if r.text and r.text.strip()]
        if not reqs_data:
            raise HTTPException(status_code=400, detail="Requirements list contains no valid requirement text.")
        canonical_text = "\n".join(r["text"] for r in reqs_data)
        content_hash = payload.content_hash or repo.compute_content_hash(canonical_text)

        if payload.reopen_existing:
            existing = repo.get_document_by_hash(db, content_hash)
            if existing is not None:
                return {**existing.to_dict(include_requirements=True), "reopened": True}

        srs_ctx = payload.srs_context or get_fallback_srs_context().model_dump()
        srs_ctx.setdefault("document_title", doc_title)
        settings_snap = _current_settings_snapshot(payload.settings_snapshot)
        doc = repo.create_document(
            session=db,
            title=doc_title,
            source_filename=source_filename,
            content_hash=content_hash,
            requirements_data=reqs_data,
            srs_context=srs_ctx,
            settings_snapshot=settings_snap,
        )
        return doc.to_dict(include_requirements=True)

    elif payload.raw_text:
        content_hash = payload.content_hash or repo.compute_content_hash(payload.raw_text)
        if payload.reopen_existing:
            existing = repo.get_document_by_hash(db, content_hash)
            if existing is not None:
                return {**existing.to_dict(include_requirements=True), "reopened": True}

        llm_client = _resolve_optional_extractor_llm(provider=payload.provider, model=payload.model)
        extractor = SRSRequirementExtractor(llm_client=llm_client)
        extraction = extractor.extract_from_text(payload.raw_text, title=doc_title, temperature=0.0)
        parsed = _build_parse_response(extraction, doc_title)

        reqs_data = [r.model_dump() for r in parsed.requirements]
        srs_ctx = payload.srs_context or (parsed.srs_context.model_dump() if parsed.srs_context else {})
        settings_snap = _current_settings_snapshot(payload.settings_snapshot)
        doc = repo.create_document(
            session=db,
            title=parsed.document_title,
            source_filename=source_filename,
            content_hash=content_hash,
            requirements_data=reqs_data,
            srs_context=srs_ctx,
            settings_snapshot=settings_snap,
        )
        return doc.to_dict(include_requirements=True)

    raise HTTPException(status_code=400, detail="Either 'requirements' or 'raw_text' must be provided.")


@router.get("/documents")
def list_document_workspaces(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """List recent SRS document workspaces with progress and review counts."""
    docs = repo.list_documents(db, limit=limit, offset=offset)
    return {
        "documents": [d.to_dict(include_requirements=False) for d in docs],
        "count": len(docs),
    }


@router.get("/documents/{doc_id}")
def get_document_workspace(
    doc_id: str,
    db: Session = Depends(get_db),
):
    """Retrieve a persistent document workspace and all its requirements in deterministic order."""
    doc = repo.get_document(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
    return doc.to_dict(include_requirements=True)


@router.delete("/documents/{doc_id}")
def delete_document_workspace(
    doc_id: str,
    db: Session = Depends(get_db),
):
    """Delete a document workspace and all associated requirements."""
    deleted = repo.delete_document(db, doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
    return {"deleted": True, "document_id": doc_id}


# ---------------------------------------------------------------------------
# Per-Requirement Analysis & Human Review Endpoints
# ---------------------------------------------------------------------------

@router.post("/documents/{doc_id}/requirements/{rid}/analyze")
def analyze_document_requirement(
    doc_id: str,
    rid: str,
    payload: Optional[AnalyzeRequirementPayload] = None,
    db: Session = Depends(get_db),
):
    """
    Synchronously analyze a single requirement inside a persistent workspace.
    Acquires an atomic lock, runs Layers 1-5, saves results without overwriting any
    existing human decision, and releases the lock.
    - Returns HTTP 409 if another runner currently holds a fresh lock.
    - Returns cached result immediately if already completed and force=False.
    - Returns HTTP 429 if upstream LLM provider rate limits the call (marking row 'rate_limited').
    """
    doc = repo.get_document(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")

    req_payload = payload or AnalyzeRequirementPayload()
    claim_status, req_row = repo.claim_requirement(
        session=db,
        document_id=doc_id,
        requirement_id=rid,
        force=req_payload.force,
    )

    if claim_status == "not_found" or req_row is None:
        raise HTTPException(status_code=404, detail=f"Requirement '{rid}' not found in document '{doc_id}'.")

    if claim_status == "already_completed":
        return {
            **req_row.to_dict(),
            "cached": True,
            "document": doc.to_dict(include_requirements=False),
        }

    if claim_status == "already_running":
        raise HTTPException(
            status_code=409,
            detail=f"Requirement '{rid}' is currently being analyzed by another worker.",
        )

    # Resolve effective options: request overrides -> document snapshot -> global settings
    opts = req_payload.options or req_payload.settings or AnalysisOptions()
    snap = doc.settings_snapshot or {}

    provider = opts.provider or snap.get("provider") or settings.provider
    model = opts.model or snap.get("model") or settings.model
    temperature = (
        opts.temperature
        if opts.temperature is not None
        else snap.get("temperature", settings.temperature)
    )
    judge = opts.judge or snap.get("judge") or settings.judge
    laya_threshold = (
        opts.laya_threshold
        if opts.laya_threshold is not None
        else snap.get("laya_threshold", settings.laya_threshold)
    )

    req_obj = Requirement(
        req_id=req_row.req_id,
        text=req_row.text,
        req_type="Non-Functional" if req_row.requirement_type == "non_functional" else "Functional",
        section=req_row.section,
        source_page=req_row.page,
    )
    ctx_obj = _build_srs_context(doc.srs_context, doc.title)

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
            requirement=req_obj,
            srs_context=ctx_obj,
            temperature=temperature,
            auto_accept_validated=opts.auto_accept_validated,
        )

        if result.status in ("error", "failed"):
            err_msg = result.error_message or "Pipeline analysis failed."
            is_rl = _is_rate_limit_error(err_msg)
            target_status = "rate_limited" if is_rl else "failed"
            updated_req = repo.save_analysis_result(
                session=db,
                requirement_id=req_row.id,
                execution_result_dict=result.model_dump(),
                status=target_status,
                error_message=err_msg,
            )
            updated_doc = repo.get_document(db, doc_id)
            resp_data = {
                **(updated_req.to_dict() if updated_req else req_row.to_dict()),
                "document": updated_doc.to_dict(include_requirements=False) if updated_doc else None,
            }
            if is_rl:
                return JSONResponse(status_code=429, content={"detail": err_msg, **resp_data})
            return resp_data

        updated_req = repo.save_analysis_result(
            session=db,
            requirement_id=req_row.id,
            execution_result_dict=result.model_dump(),
            status="completed",
            error_message=None,
        )
        updated_doc = repo.get_document(db, doc_id)
        return {
            **(updated_req.to_dict() if updated_req else req_row.to_dict()),
            "cached": False,
            "document": updated_doc.to_dict(include_requirements=False) if updated_doc else None,
        }

    except Exception as exc:
        err_msg = str(exc)
        is_rl = _is_rate_limit_error(err_msg)
        target_status = "rate_limited" if is_rl else "failed"
        updated_req = repo.save_analysis_result(
            session=db,
            requirement_id=req_row.id,
            execution_result_dict=None,
            status=target_status,
            error_message=err_msg,
        )
        updated_doc = repo.get_document(db, doc_id)
        resp_data = {
            **(updated_req.to_dict() if updated_req else req_row.to_dict()),
            "document": updated_doc.to_dict(include_requirements=False) if updated_doc else None,
        }
        if is_rl:
            return JSONResponse(status_code=429, content={"detail": err_msg, **resp_data})
        return JSONResponse(status_code=500, content={"detail": err_msg, **resp_data})


@router.post("/documents/{doc_id}/requirements/{rid}/decision")
def submit_document_requirement_decision(
    doc_id: str,
    rid: str,
    payload: DocDecisionPayload,
    db: Session = Depends(get_db),
):
    """Record a human review decision (accepted / rejected / modified / pending_review) on a requirement."""
    mod_text = payload.modified_text if payload.modified_text is not None else payload.custom_text
    comments = payload.comments if payload.comments is not None else payload.reviewer_comments

    try:
        updated_req = repo.record_human_decision(
            session=db,
            requirement_id=rid,
            document_id=doc_id,
            status=payload.status,
            comments=comments,
            modified_text=mod_text,
            author=payload.author,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if updated_req is None:
        raise HTTPException(status_code=404, detail=f"Requirement '{rid}' not found in document '{doc_id}'.")

    updated_doc = repo.get_document(db, doc_id)
    return {
        **updated_req.to_dict(),
        "document": updated_doc.to_dict(include_requirements=False) if updated_doc else None,
    }


@router.post("/documents/{doc_id}/requirements/bulk-decision")
def submit_document_bulk_decision(
    doc_id: str,
    payload: DocBulkDecisionPayload,
    db: Session = Depends(get_db),
):
    """Apply a human review decision across selected or all completed requirements in a document."""
    doc = repo.get_document(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")

    target_ids = payload.requirement_ids
    if target_ids is None:
        target_ids = [r.id for r in doc.requirements if r.analysis_status == "completed"]

    comments = payload.comments if payload.comments is not None else payload.reviewer_comments
    try:
        updated = repo.bulk_human_decision(
            session=db,
            document_id=doc_id,
            requirement_ids=target_ids,
            status=payload.status,
            comments=comments,
            author=payload.author,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    updated_doc = repo.get_document(db, doc_id)
    return {
        "updated_count": len(updated),
        "requirements": [r.to_dict() for r in updated],
        "document": updated_doc.to_dict(include_requirements=False) if updated_doc else None,
    }


@router.post("/documents/{doc_id}/requirements/{rid}/reset")
def reset_document_requirement(
    doc_id: str,
    rid: str,
    payload: Optional[ResetRequirementPayload] = None,
    db: Session = Depends(get_db),
):
    """Reset a requirement's analysis_status back to 'queued' and release any lock."""
    clear_analysis = payload.clear_analysis if payload else False
    updated_req = repo.reset_requirement(
        session=db,
        document_id=doc_id,
        requirement_id=rid,
        clear_analysis=clear_analysis,
    )
    if updated_req is None:
        raise HTTPException(status_code=404, detail=f"Requirement '{rid}' not found in document '{doc_id}'.")

    updated_doc = repo.get_document(db, doc_id)
    return {
        **updated_req.to_dict(),
        "document": updated_doc.to_dict(include_requirements=False) if updated_doc else None,
    }


# ---------------------------------------------------------------------------
# DB-Backed Export Endpoint
# ---------------------------------------------------------------------------

@router.get("/documents/{doc_id}/export")
def export_document_workspace(
    doc_id: str,
    format: str = Query("json", pattern="^(json|csv|pdf)$"),
    filter: str = Query("all", pattern="^(all|accepted_only|completed_only|reviewed_only)$"),
    db: Session = Depends(get_db),
):
    """
    Export persisted document analysis results as JSON, CSV, or ISO 29148 PDF.
    Supports partial exports via `filter`: all | accepted_only | completed_only | reviewed_only.
    """
    doc = repo.get_document(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")

    rows = list(doc.requirements)
    if filter == "accepted_only":
        rows = [r for r in rows if r.human_status in ("accepted", "modified")]
    elif filter == "reviewed_only":
        rows = [r for r in rows if r.human_status in ("accepted", "modified", "rejected")]
    elif filter == "completed_only":
        rows = [r for r in rows if r.analysis_status == "completed"]

    results = [_row_to_pipeline_result(r) for r in rows]
    safe_name = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", (doc.title or "sqam_document").strip()) or "sqam_document"

    if format == "json":
        json_str = export_results_to_json(results)
        return Response(
            content=json_str,
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename={safe_name}_{filter}.json"},
        )

    if format == "csv":
        csv_str = export_results_to_csv(results)
        return Response(
            content=csv_str,
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={safe_name}_{filter}.csv"},
        )

    pdf_bytes = export_results_to_pdf(
        results=results,
        document_title=doc.title,
        requirements_order=[r.requirement for r in results],
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={safe_name}_{filter}_SRS.pdf"},
    )
