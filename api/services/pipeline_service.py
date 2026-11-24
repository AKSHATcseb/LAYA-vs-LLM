"""
api.services.pipeline_service
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Bridge service connecting FastAPI endpoints to sqam_analyzer and srs_evolution pipelines.
"""

from __future__ import annotations

import csv
import io
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure the core project package is in python path
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ANALYZER_DIR = ROOT_DIR / "LLM-Based-Software-Requirement-Quality-Analyser"
if str(ANALYZER_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZER_DIR))

from dotenv import load_dotenv
load_dotenv(Path("E:/sem 7/SQAM_Project_Code/.env"))
load_dotenv(ROOT_DIR / ".env")

from sqam_analyzer import (
    BaseLLMClient,
    GeminiLLMClient,
    LangChainLLMClient,
    MockLLMClient,
    OpenAILLMClient,
    RequirementQualityPipeline,
    SRSContext,
)
from sqam_analyzer.models import (
    HumanDecision,
    HumanDecisionStatus,
    PipelineExecutionResult,
    Requirement,
    ValidationVerdict,
)
from sqam_analyzer.layers import Layer5HumanDecisionManager

# LAYA backend imports with graceful fallback
try:
    from sqam_analyzer.decision_backend import LayaBackend
    from sqam_analyzer.laya_pipeline import build_laya_pipeline
    LAYA_AVAILABLE = True
except Exception:
    LayaBackend = None  # type: ignore
    build_laya_pipeline = None  # type: ignore
    LAYA_AVAILABLE = False


# In-memory settings and state
class PipelineSettings:
    def __init__(self):
        gemini_key = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
        if gemini_key:
            self.provider: str = "gemini"
            self.model: str = "gemini-3.5-flash-lite"
        else:
            self.provider: str = "mock"
            self.model: str = "mock-default"
        self.temperature: float = 0.0
        self.judge: str = "llm"  # "llm" or "laya"
        self.laya_threshold: float = 0.25


settings = PipelineSettings()
saved_results: Dict[str, PipelineExecutionResult] = {}
batch_jobs: Dict[str, Dict[str, Any]] = {}


def get_llm_client(provider: Optional[str] = None, model: Optional[str] = None) -> BaseLLMClient:
    """Instantiates the appropriate LLM client."""
    p = (provider or settings.provider).lower()
    m = model or settings.model

    if p == "mock":
        return MockLLMClient()
    elif p == "openai":
        return OpenAILLMClient(model_name=m)
    elif p == "gemini":
        return GeminiLLMClient(model_name=m)
    elif p == "langchain":
        return LangChainLLMClient(model_name=m)
    else:
        return MockLLMClient()


def get_pipeline(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    judge: Optional[str] = None,
    laya_threshold: Optional[float] = None,
) -> RequirementQualityPipeline:
    """Builds and returns an instantiated RequirementQualityPipeline."""
    llm = get_llm_client(provider=provider, model=model)
    j = (judge or settings.judge).lower()
    thresh = laya_threshold if laya_threshold is not None else settings.laya_threshold

    if j == "laya":
        if not LAYA_AVAILABLE or build_laya_pipeline is None:
            raise RuntimeError("LAYA backend is not available in the current environment.")
        backend = LayaBackend()
        return build_laya_pipeline(llm_client=llm, backend=backend, threshold=thresh)

    return RequirementQualityPipeline(default_llm=llm)


def record_human_decision(
    result_id: str,
    status: HumanDecisionStatus,
    custom_text: Optional[str] = None,
    reviewer_comments: Optional[str] = None,
) -> PipelineExecutionResult:
    """Updates a saved requirement analysis result with a human reviewer decision."""
    if result_id not in saved_results:
        raise KeyError(f"Result with ID {result_id} not found.")

    res = saved_results[result_id]
    if res.layer5_result is None:
        raise ValueError("Result does not contain a Layer 5 dossier.")

    mgr = Layer5HumanDecisionManager()
    updated_l5 = mgr.record_decision(
        dossier=res.layer5_result,
        status=status,
        comments=reviewer_comments,
        custom_text=custom_text,
    )
    res.layer5_result = updated_l5
    saved_results[result_id] = res
    return res


def export_results_to_json(results: List[PipelineExecutionResult]) -> str:
    """Serializes a list of execution results to JSON string."""
    import json
    return json.dumps([r.model_dump() for r in results], indent=2)


def export_results_to_csv(results: List[PipelineExecutionResult]) -> str:
    """Serializes a summary of execution results to CSV format."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "req_id",
        "req_type",
        "original_text",
        "overall_score",
        "candidate_defects_count",
        "retained_defects_count",
        "discarded_defects_count",
        "refined_text",
        "l4_verdict",
        "l4_is_valid",
        "human_decision_status",
        "final_text",
        "execution_time_seconds",
    ])

    for r in results:
        req = r.requirement
        l1 = r.layer1_result
        l2 = r.layer2_result
        l3 = r.layer3_result
        l4 = r.layer4_result
        l5 = r.layer5_result

        score = f"{l1.overall_quality_score:.2f}" if l1 else ""
        c_defects = len(l1.shortcomings) if l1 else 0
        r_defects = len(l2.retained_defects) if l2 else 0
        d_defects = len(l2.discarded_defects) if l2 else 0
        refined = l3.refined_text if l3 else ""
        l4_verd = l4.verdict.value if l4 else ""
        l4_val = str(l4.is_valid) if l4 else ""
        h_status = l5.human_decision.status.value if l5 else ""
        final = l5.human_decision.final_text if l5 else ""

        writer.writerow([
            req.req_id,
            req.req_type,
            req.text,
            score,
            c_defects,
            r_defects,
            d_defects,
            refined,
            l4_verd,
            l4_val,
            h_status,
            final,
            r.execution_time_seconds,
        ])

    return output.getvalue()
