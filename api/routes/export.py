"""
api.routes.export
~~~~~~~~~~~~~~~~~
Export utilities for saving single and batch requirement quality analysis results as JSON or CSV.
"""

from __future__ import annotations

import re
from typing import List, Optional
from fastapi import APIRouter, Response
from pydantic import BaseModel

from sqam_analyzer.models import PipelineExecutionResult, Requirement
from api.services.pipeline_service import (
    export_results_to_csv,
    export_results_to_json,
    export_results_to_pdf,
    saved_results,
)

router = APIRouter(prefix="/api/export", tags=["Export"])


class ExportRequest(BaseModel):
    results: Optional[List[PipelineExecutionResult]] = None
    document_title: Optional[str] = None
    requirements_order: Optional[List[Requirement]] = None


@router.post("/json")
def export_json(payload: Optional[ExportRequest] = None):
    """
    Exports provided or saved results as a JSON file.
    """
    target_results = (payload.results if payload and payload.results else None) or list(saved_results.values())
    json_str = export_results_to_json(target_results)

    return Response(
        content=json_str,
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=sqam_results.json"},
    )


@router.post("/csv")
def export_csv(payload: Optional[ExportRequest] = None):
    """
    Exports provided or saved results as a CSV file.
    """
    target_results = (payload.results if payload and payload.results else None) or list(saved_results.values())
    csv_str = export_results_to_csv(target_results)

    return Response(
        content=csv_str,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sqam_results.csv"},
    )


@router.post("/pdf")
def export_pdf(payload: Optional[ExportRequest] = None):
    """
    Exports provided or saved results as an ISO/IEC/IEEE 29148 compliant Software Requirements
    Specification (SRS) PDF, preserving original sequence order and formatting.
    """
    target_results = (payload.results if payload and payload.results else None) or list(saved_results.values())
    doc_title = (payload.document_title if payload and payload.document_title else None) or "Software Requirements Specification"
    req_order = payload.requirements_order if payload and payload.requirements_order else None

    pdf_bytes = export_results_to_pdf(
        results=target_results,
        document_title=doc_title,
        requirements_order=req_order,
    )

    clean_name = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", doc_title.strip()) or "Updated_SRS"
    filename = f"{clean_name}_Updated_SRS.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
