"""
api.routes.export
~~~~~~~~~~~~~~~~~
Export utilities for saving single and batch requirement quality analysis results as JSON or CSV.
"""

from __future__ import annotations

from typing import List, Optional
from fastapi import APIRouter, Response
from pydantic import BaseModel

from sqam_analyzer.models import PipelineExecutionResult
from api.services.pipeline_service import (
    export_results_to_csv,
    export_results_to_json,
    saved_results,
)

router = APIRouter(prefix="/api/export", tags=["Export"])


class ExportRequest(BaseModel):
    results: Optional[List[PipelineExecutionResult]] = None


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
