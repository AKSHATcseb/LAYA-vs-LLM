"""
api.services.pipeline_service
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Bridge service connecting FastAPI endpoints to sqam_analyzer and srs_evolution pipelines.
"""

from __future__ import annotations

import csv
import importlib.util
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
    from sqam_analyzer.decision_backend import LayaBackend, RemoteLayaBackend
    from sqam_analyzer.laya_pipeline import build_laya_pipeline
    _LAYA_IMPORTS_OK = True
except Exception:
    LayaBackend = None  # type: ignore
    RemoteLayaBackend = None  # type: ignore
    build_laya_pipeline = None  # type: ignore
    _LAYA_IMPORTS_OK = False


def validate_remote_laya_url(raw_url: str, allow_http_local: Optional[bool] = None) -> str:
    """
    Validate a client-supplied remote LAYA URL against SSRF risks.
    - Requires https:// (or http://localhost / 127.0.0.1 only when not running on Vercel).
    - Rejects private, loopback, link-local (metadata 169.254.x.x), reserved, and multicast IPs.
    """
    import ipaddress
    import socket
    from urllib.parse import urlparse

    cleaned = (raw_url or "").strip().rstrip("/")
    if not cleaned:
        raise ValueError("Remote LAYA URL cannot be empty.")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("Remote LAYA URL must include a valid hostname.")

    is_vercel = bool(os.getenv("VERCEL"))
    allow_local = (not is_vercel) if allow_http_local is None else allow_http_local
    is_local_host = host in ("localhost", "127.0.0.1", "::1")

    if scheme == "http":
        if not (allow_local and is_local_host):
            raise ValueError(
                "Remote LAYA URL must use https:// (http:// is only permitted for local development)."
            )
    elif scheme != "https":
        raise ValueError("Remote LAYA URL must start with https://.")

    if not is_local_host:
        try:
            ip_obj = ipaddress.ip_address(host)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                raise ValueError("Remote LAYA URL cannot target private or internal IP addresses.")
        except ValueError as exc:
            if "cannot target" in str(exc):
                raise
            try:
                infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
                for info in infos:
                    ip_obj = ipaddress.ip_address(info[4][0])
                    if (
                        ip_obj.is_private
                        or ip_obj.is_loopback
                        or ip_obj.is_link_local
                        or ip_obj.is_multicast
                        or ip_obj.is_reserved
                        or ip_obj.is_unspecified
                    ):
                        raise ValueError("Remote LAYA URL resolves to a blocked private/internal IP address.")
            except socket.gaierror:
                pass

    return cleaned


def mask_url_host(url: str) -> str:
    """Return scheme://host[:port] without path, query, or embedded credentials."""
    from urllib.parse import urlparse

    if not url:
        return ""
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.hostname:
        return ""
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{parsed.hostname}{port}"


def get_remote_laya_url(override_url: Optional[str] = None) -> str:
    if override_url and override_url.strip():
        return validate_remote_laya_url(override_url)
    env_url = (os.getenv("LAYA_BASE_URL") or os.getenv("LAYA_API_URL") or "").strip().rstrip("/")
    if env_url:
        return env_url
    in_mem = getattr(globals().get("settings"), "laya_base_url", None)
    if in_mem and str(in_mem).strip():
        return validate_remote_laya_url(str(in_mem))
    return ""


def is_laya_local_installed() -> bool:
    return importlib.util.find_spec("laya") is not None


def get_laya_mode(override_url: Optional[str] = None) -> str:
    if override_url and override_url.strip():
        return "remote_custom"
    if (os.getenv("LAYA_BASE_URL") or os.getenv("LAYA_API_URL") or "").strip():
        return "remote_env"
    if getattr(globals().get("settings"), "laya_base_url", None):
        return "remote_custom"
    if is_laya_local_installed():
        return "local"
    return "unavailable"


def is_laya_available(override_url: Optional[str] = None) -> bool:
    if not _LAYA_IMPORTS_OK:
        return False
    if override_url and override_url.strip():
        try:
            validate_remote_laya_url(override_url)
            return RemoteLayaBackend is not None
        except ValueError:
            return False
    env_or_mem = (
        (os.getenv("LAYA_BASE_URL") or os.getenv("LAYA_API_URL") or "").strip()
        or str(getattr(globals().get("settings"), "laya_base_url", "") or "").strip()
    )
    return bool(env_or_mem) or is_laya_local_installed()


_laya_backend_singleton: Optional[Any] = None
_laya_backend_key: Optional[str] = None


def get_laya_backend(
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
) -> Any:
    """Returns a cached singleton LAYA backend (remote HTTP laya-serve or local PyTorch weights)."""
    global _laya_backend_singleton, _laya_backend_key
    remote_url = get_remote_laya_url(override_url=base_url)
    if remote_url:
        if RemoteLayaBackend is None:
            raise RuntimeError("Remote LAYA backend is not available.")
        eff_key = (
            (api_key or "").strip()
            or (getattr(settings, "laya_api_key", "") or "").strip()
            or (os.getenv("LAYA_API_KEY") or "").strip()
        )
        eff_model = (model or "").strip() or (os.getenv("LAYA_MODEL") or "english").strip()
        import hashlib
        key_hash = hashlib.sha256(eff_key.encode("utf-8")).hexdigest()[:8] if eff_key else "nokey"
        cache_key = f"remote:{remote_url}:{eff_model}:{key_hash}"
        if _laya_backend_singleton is None or _laya_backend_key != cache_key:
            _laya_backend_singleton = RemoteLayaBackend(
                base_url=remote_url,
                api_key=eff_key or None,
                model=eff_model,
            )
            _laya_backend_key = cache_key
        return _laya_backend_singleton

    if is_laya_local_installed() and LayaBackend is not None:
        if _laya_backend_singleton is None or _laya_backend_key != "local":
            _laya_backend_singleton = LayaBackend()
            _laya_backend_key = "local"
        return _laya_backend_singleton

    raise RuntimeError(
        "LAYA cannot run directly inside Vercel serverless functions (4.4 GB model + PyTorch exceed the 250 MB limit). "
        "Set LAYA_BASE_URL in Vercel Environment Variables (or in Settings -> Remote LAYA Endpoint) to a hosted laya-serve server."
    )


def test_laya_connection(
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Tests connectivity and model readiness for the configured or overridden LAYA backend."""
    mode = get_laya_mode(override_url=base_url)
    if mode == "unavailable":
        return {
            "ok": False,
            "mode": "unavailable",
            "message": "No remote LAYA URL or local LAYA package is configured.",
            "loaded": [],
            "latency_ms": None,
        }

    if mode == "local":
        return {
            "ok": True,
            "mode": "local",
            "message": "Local PyTorch LAYA package is installed and available.",
            "loaded": ["english"],
            "latency_ms": 0.0,
        }

    try:
        backend = get_laya_backend(base_url=base_url, api_key=api_key, model=model)
    except Exception as exc:
        return {
            "ok": False,
            "mode": mode,
            "message": str(exc),
            "loaded": [],
            "latency_ms": None,
        }

    health = backend.check_health()
    return {
        "ok": bool(health.get("ok")),
        "mode": mode,
        "url_masked": mask_url_host(backend.base_url),
        "status_code": health.get("status_code"),
        "loaded": health.get("loaded", []),
        "device": health.get("device"),
        "latency_ms": health.get("latency_ms"),
        "message": (
            f"Connected to remote LAYA server ({health.get('latency_ms')}ms)."
            if health.get("ok")
            else f"Could not reach LAYA server: {health.get('error')}"
        ),
    }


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
        self.laya_base_url: Optional[str] = None
        self.laya_api_key: Optional[str] = None


settings = PipelineSettings()
LAYA_AVAILABLE = is_laya_available()
saved_results: Dict[str, PipelineExecutionResult] = {}
batch_jobs: Dict[str, Dict[str, Any]] = {}


def get_llm_client(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    seed: Optional[int] = 42,
) -> BaseLLMClient:
    """Instantiates the appropriate LLM client with pinned seed for reproducibility."""
    p = (provider or settings.provider).lower()
    m = model or settings.model

    if p == "mock":
        return MockLLMClient()
    elif p == "openai":
        return OpenAILLMClient(model_name=m, seed=seed)
    elif p == "gemini":
        return GeminiLLMClient(model_name=m, seed=seed)
    elif p == "langchain":
        return LangChainLLMClient(model_name=m, seed=seed)
    else:
        return MockLLMClient()


def get_pipeline(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    judge: Optional[str] = None,
    laya_threshold: Optional[float] = None,
    laya_base_url: Optional[str] = None,
    laya_api_key: Optional[str] = None,
) -> RequirementQualityPipeline:
    """Builds and returns an instantiated RequirementQualityPipeline."""
    llm = get_llm_client(provider=provider, model=model)
    j = (judge or settings.judge).lower()
    thresh = laya_threshold if laya_threshold is not None else settings.laya_threshold

    if j == "laya":
        if not is_laya_available(override_url=laya_base_url) or build_laya_pipeline is None:
            raise RuntimeError(
                "LAYA is not available in this deployment. Set LAYA_BASE_URL to a running laya-serve server or enter your endpoint in Settings."
            )
        backend = get_laya_backend(base_url=laya_base_url, api_key=laya_api_key)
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

    # Keep batch jobs in sync if they contain this requirement result
    for job in batch_jobs.values():
        if "results" in job and isinstance(job["results"], list):
            for i, r in enumerate(job["results"]):
                if getattr(r, "requirement", None) and r.requirement.req_id == result_id:
                    job["results"][i] = res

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


def export_results_to_pdf(
    results: List[PipelineExecutionResult],
    document_title: Optional[str] = None,
    requirements_order: Optional[List[Requirement]] = None,
) -> bytes:
    """
    Generates an ISO/IEC/IEEE 29148 compliant Software Requirements Specification (SRS) PDF
    containing all updated requirements in their exact sequence order.
    """
    import html
    from datetime import datetime, timezone
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.pdfgen import canvas
    from reportlab.platypus import (
        HRFlowable,
        KeepTogether,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            num_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self.draw_page_decorations(num_pages)
                canvas.Canvas.showPage(self)
            canvas.Canvas.save(self)

        def draw_page_decorations(self, page_count):
            self.saveState()
            self.setFont("Helvetica", 8)
            self.setFillColor(colors.HexColor("#64748b"))
            self.setStrokeColor(colors.HexColor("#cbd5e1"))
            self.setLineWidth(0.5)

            # Running header on page 2+
            if self._pageNumber > 1:
                self.drawString(36, letter[1] - 25, "Software Requirements Specification · SQAM Quality Analyzer")
                self.line(36, letter[1] - 28, letter[0] - 36, letter[1] - 28)

            # Running footer on all pages
            self.line(36, 32, letter[0] - 36, 32)
            self.drawString(36, 20, "ISO/IEC/IEEE 29148:2018 Compliant Specification")
            self.drawRightString(letter[0] - 36, 20, f"Page {self._pageNumber} of {page_count}")
            self.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=44,
    )
    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "DocSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        textColor=colors.HexColor("#0d9488"),
        spaceBefore=14,
        spaceAfter=6,
    )
    req_id_style = ParagraphStyle(
        "ReqIdStyle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#0f172a"),
    )
    req_status_style = ParagraphStyle(
        "ReqStatusStyle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=11,
        alignment=2,
    )
    req_text_style = ParagraphStyle(
        "ReqTextStyle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor("#0f172a"),
    )
    req_audit_style = ParagraphStyle(
        "ReqAuditStyle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#475569"),
    )
    meta_label_style = ParagraphStyle(
        "MetaLabel",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#334155"),
    )

    # Sequence alignment & mapping
    result_map: Dict[str, PipelineExecutionResult] = {
        r.requirement.req_id: r for r in results if getattr(r, "requirement", None)
    }

    ordered_items: List[Tuple[Requirement, Optional[PipelineExecutionResult]]] = []
    seen_ids = set()

    if requirements_order:
        for req in requirements_order:
            ordered_items.append((req, result_map.get(req.req_id)))
            seen_ids.add(req.req_id)

    for r in results:
        if getattr(r, "requirement", None) and r.requirement.req_id not in seen_ids:
            ordered_items.append((r.requirement, r))
            seen_ids.add(r.requirement.req_id)

    if not ordered_items and results:
        for r in results:
            if getattr(r, "requirement", None):
                ordered_items.append((r.requirement, r))

    # Calculate statistics
    total_reqs = len(ordered_items)
    accepted_count = 0
    rejected_count = 0
    edited_count = 0
    pending_count = 0

    prepared_items = []
    for req, res in ordered_items:
        l5 = res.layer5_result if res else None
        h_dec = l5.human_decision if l5 else None
        dec_status = h_dec.status if h_dec else HumanDecisionStatus.PENDING_REVIEW

        if h_dec and h_dec.final_text:
            updated_text = h_dec.final_text
        elif dec_status == HumanDecisionStatus.ACCEPTED and res and res.layer3_result and res.layer3_result.refined_text:
            updated_text = res.layer3_result.refined_text
        elif dec_status == HumanDecisionStatus.REJECTED:
            updated_text = req.text
        elif res and res.layer3_result and res.layer4_result and res.layer4_result.is_valid:
            updated_text = res.layer3_result.refined_text
        else:
            updated_text = req.text

        if dec_status == HumanDecisionStatus.ACCEPTED:
            accepted_count += 1
            status_text = "[ACCEPTED REFINEMENT]"
            status_color = "#059669"
        elif dec_status == HumanDecisionStatus.REJECTED:
            rejected_count += 1
            status_text = "[REJECTED · ORIGINAL RETAINED]"
            status_color = "#e11d48"
        elif dec_status == HumanDecisionStatus.EDITED_BY_HUMAN:
            edited_count += 1
            status_text = "[EDITED BY HUMAN]"
            status_color = "#0284c7"
        else:
            pending_count += 1
            status_text = "[PENDING REVIEW]"
            status_color = "#d97706"

        is_modified = updated_text.strip() != req.text.strip()

        prepared_items.append({
            "req": req,
            "res": res,
            "updated_text": updated_text,
            "status_text": status_text,
            "status_color": status_color,
            "is_modified": is_modified,
            "section": req.section or "Specification Statements",
        })

    # Assemble Document Story
    story = []

    doc_display_title = document_title.strip() if document_title and document_title.strip() else "Software Requirements Specification"
    story.append(Paragraph(html.escape(doc_display_title), title_style))
    story.append(
        Paragraph(
            "Updated Quality Baseline Specification · Evaluated against ISO/IEC/IEEE 29148:2018 Standards",
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0d9488"), spaceAfter=10))

    # Metadata Summary Box
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    meta_rows = [
        [
            Paragraph(f"<b>Document Title:</b> {html.escape(doc_display_title)}", meta_label_style),
            Paragraph(f"<b>Total Requirements:</b> {total_reqs}", meta_label_style),
        ],
        [
            Paragraph(f"<b>Generated:</b> {now_str}", meta_label_style),
            Paragraph(
                f"<b>Human Decisions:</b> "
                f"<font color='#059669'><b>{accepted_count}</b> Accepted</font> · "
                f"<font color='#e11d48'><b>{rejected_count}</b> Rejected</font> · "
                f"<font color='#0284c7'><b>{edited_count}</b> Edited</font> · "
                f"<font color='#d97706'><b>{pending_count}</b> Pending</font>",
                meta_label_style,
            ),
        ],
        [
            Paragraph("<b>Applicable Standard:</b> ISO/IEC/IEEE 29148:2018 & IEEE 830", meta_label_style),
            Paragraph("<b>Quality Audit Engine:</b> 5-Layer AI & Formal Verification Pipeline", meta_label_style),
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[270, 270])
    meta_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#cbd5e1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(meta_table)
    story.append(Spacer(1, 14))

    # Group by sections in original sequence order
    current_sec = None
    for item in prepared_items:
        sec = item["section"]
        if sec != current_sec:
            current_sec = sec
            story.append(Paragraph(html.escape(sec), section_style))

        req = item["req"]
        res = item["res"]
        updated_text = item["updated_text"]
        status_text = item["status_text"]
        status_color = item["status_color"]
        is_modified = item["is_modified"]

        # Card header
        req_type_label = req.req_type or "Functional Requirement"
        hdr_left = Paragraph(
            f"<b><font color='#0d9488'>{html.escape(req.req_id)}</font></b> · {html.escape(req_type_label)}",
            req_id_style,
        )
        hdr_right = Paragraph(
            f"<font color='{status_color}'><b>{status_text}</b></font>",
            req_status_style,
        )

        # Card body: Updated Requirement
        body_p = Paragraph(f"<b>Statement:</b> {html.escape(updated_text)}", req_text_style)

        card_rows = [
            [hdr_left, hdr_right],
            [body_p, ""],
        ]

        # Audit trace if modified
        if is_modified:
            original_esc = html.escape(req.text)
            audit_lines = [f"<b>Original:</b> {original_esc}"]
            if res and res.layer3_result and res.layer3_result.changes_made:
                changes_str = "; ".join(res.layer3_result.changes_made)
                audit_lines.append(f"<b>Refinement Summary:</b> {html.escape(changes_str)}")
            audit_p = Paragraph("<br/>".join(audit_lines), req_audit_style)
            card_rows.append([audit_p, ""])

        # Score & verdict note if available
        if res and res.layer1_result:
            score = res.layer1_result.overall_quality_score
            verdict = res.layer4_result.verdict.value if (res.layer4_result and res.layer4_result.verdict) else "Compliant"
            verdict_color = "#059669" if verdict == "validated" else "#e11d48"
            score_p = Paragraph(
                f"<i>Quality Score:</i> <b>{score:.1f}/10</b> · <i>L4 Formal Verdict:</i> <font color='{verdict_color}'><b>{verdict.upper()}</b></font>",
                req_audit_style,
            )
            card_rows.append([score_p, ""])

        card_table = Table(card_rows, colWidths=[380, 160])
        table_style_commands = [
            ("SPAN", (0, 1), (1, 1)),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ffffff")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f8fafc")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#cbd5e1")),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#e2e8f0")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]
        if len(card_rows) > 2:
            table_style_commands.append(("SPAN", (0, 2), (1, 2)))
            table_style_commands.append(("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#fdfefe")))
        if len(card_rows) > 3:
            table_style_commands.append(("SPAN", (0, 3), (1, 3)))

        card_table.setStyle(TableStyle(table_style_commands))

        story.append(KeepTogether(card_table))
        story.append(Spacer(1, 7))

    doc.build(story, canvasmaker=NumberedCanvas)
    return buf.getvalue()
