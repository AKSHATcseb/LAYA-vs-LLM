"""
Database repository for SQAM Quality Lab.
Provides atomic claim operations, document workspace lifecycle management,
human-decision-safe analysis updates, and export filtering across PostgreSQL and SQLite.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import and_, case, desc, func, or_, select, update
from sqlalchemy.orm import Session

from api.db.models import RequirementModel, SRSDocumentModel

from sqam_analyzer.layers import Layer5HumanDecisionManager
from sqam_analyzer.models import (
    HumanDecision,
    HumanDecisionStatus,
    Layer5Output,
)

logger = logging.getLogger("sqam_db.repository")


def compute_content_hash(raw_content: str | bytes) -> str:
    """Compute SHA-256 hex digest of raw document content."""
    if isinstance(raw_content, str):
        raw_content = raw_content.encode("utf-8")
    return hashlib.sha256(raw_content).hexdigest()


def _normalize_req_type(raw_type: Optional[str]) -> str:
    """Normalize requirement type string to 'functional' | 'non_functional' | 'unknown'."""
    if not raw_type:
        return "functional"
    val = raw_type.strip().lower().replace("-", "_").replace(" ", "_")
    if "non" in val and "func" in val:
        return "non_functional"
    if "func" in val:
        return "functional"
    if val in ("nfr", "performance", "security", "usability", "reliability", "availability"):
        return "non_functional"
    if val in ("fr",):
        return "functional"
    return val or "unknown"


def _derive_recommendation(
    original_text: str,
    layer1: Optional[Dict[str, Any]],
    layer3: Optional[Dict[str, Any]],
    layer4: Optional[Dict[str, Any]],
) -> Optional[str]:
    """Derive recommendation enum ('ACCEPT' | 'ACCEPT_WITH_REVISION' | 'FLAG_FOR_REVIEW' | 'REJECT')."""
    if layer4:
        verdict = str(layer4.get("verdict") or "").lower()
        is_valid = bool(layer4.get("is_valid"))
        if verdict == "validated" and is_valid:
            refined = (layer3 or {}).get("refined_text") or ""
            changes = (layer3 or {}).get("changes_made") or []
            if changes or (refined and refined.strip() != original_text.strip()):
                return "ACCEPT_WITH_REVISION"
            return "ACCEPT"
        if verdict == "needs_human_attention":
            return "FLAG_FOR_REVIEW"
        if verdict == "rejected":
            return "REJECT"
        return "FLAG_FOR_REVIEW"

    if layer1:
        score = layer1.get("overall_quality_score")
        if isinstance(score, (int, float)):
            if score >= 8.0:
                return "ACCEPT"
            if score >= 6.0:
                return "ACCEPT_WITH_REVISION"
            return "FLAG_FOR_REVIEW"
    return None


def create_document(
    session: Session,
    title: str,
    source_filename: str,
    content_hash: str,
    requirements_data: List[Dict[str, Any]],
    srs_context: Optional[Dict[str, Any]] = None,
    settings_snapshot: Optional[Dict[str, Any]] = None,
) -> SRSDocumentModel:
    """Create a new SRS document workspace with all extracted requirements queued."""
    now_utc = datetime.now(timezone.utc)
    doc_id = str(uuid.uuid4())

    doc = SRSDocumentModel(
        id=doc_id,
        title=title or source_filename or "Untitled SRS Document",
        source_filename=source_filename or "manual_input.txt",
        content_hash=content_hash,
        srs_context=srs_context or {},
        settings_snapshot=settings_snapshot or {},
        total_requirements=len(requirements_data),
        analyzed_count=0,
        accepted_count=0,
        rejected_count=0,
        flagged_count=0,
        created_at=now_utc,
        updated_at=now_utc,
    )
    session.add(doc)

    for idx, item in enumerate(requirements_data):
        req_text = str(item.get("text") or "").strip()
        if not req_text:
            continue
        req_id_str = str(item.get("req_id") or f"REQ-{idx + 1:03d}")
        req_type = _normalize_req_type(item.get("requirement_type") or item.get("req_type"))
        section = item.get("section")
        page = item.get("page") if item.get("page") is not None else item.get("source_page")

        req_row = RequirementModel(
            id=str(uuid.uuid4()),
            document_id=doc_id,
            sequence_order=idx,
            req_id=req_id_str,
            text=req_text,
            requirement_type=req_type,
            section=section,
            page=page,
            analysis_status="queued",
            human_status="pending_review",
            final_text=req_text,
            attempt_count=0,
            created_at=now_utc,
            updated_at=now_utc,
        )
        session.add(req_row)

    # Adjust total_requirements in case blank items were skipped
    session.flush()
    actual_total = (
        session.query(func.count(RequirementModel.id))
        .filter(RequirementModel.document_id == doc_id)
        .scalar()
        or 0
    )
    doc.total_requirements = actual_total

    session.commit()
    session.refresh(doc)
    return doc


def get_document(session: Session, document_id: str) -> Optional[SRSDocumentModel]:
    """Retrieve a document workspace by ID (with ordered requirements loaded)."""
    return session.get(SRSDocumentModel, document_id)


def get_document_by_hash(session: Session, content_hash: str) -> Optional[SRSDocumentModel]:
    """Find the most recent document workspace matching a content hash."""
    stmt = (
        select(SRSDocumentModel)
        .where(SRSDocumentModel.content_hash == content_hash)
        .order_by(desc(SRSDocumentModel.created_at))
        .limit(1)
    )
    return session.execute(stmt).scalar_one_or_none()


def list_documents(session: Session, limit: int = 50, offset: int = 0) -> List[SRSDocumentModel]:
    """List recent document workspaces ordered by updated_at / created_at descending."""
    stmt = (
        select(SRSDocumentModel)
        .order_by(desc(SRSDocumentModel.updated_at), desc(SRSDocumentModel.created_at))
        .offset(offset)
        .limit(limit)
    )
    return list(session.execute(stmt).scalars().all())


def delete_document(session: Session, document_id: str) -> bool:
    """Delete a document workspace and cascade-delete all its requirements."""
    doc = session.get(SRSDocumentModel, document_id)
    if doc is None:
        return False
    session.delete(doc)
    session.commit()
    return True


def recalculate_document_counts(session: Session, document_id: str) -> Optional[SRSDocumentModel]:
    """Recompute aggregate counters on SRSDocumentModel from current requirement rows."""
    doc = session.get(SRSDocumentModel, document_id)
    if doc is None:
        return None

    row = session.execute(
        select(
            func.count(RequirementModel.id).label("total"),
            func.sum(
                case((RequirementModel.analysis_status == "completed", 1), else_=0)
            ).label("analyzed"),
            func.sum(
                case((RequirementModel.human_status.in_(["accepted", "modified"]), 1), else_=0)
            ).label("accepted"),
            func.sum(
                case((RequirementModel.human_status == "rejected", 1), else_=0)
            ).label("rejected"),
            func.sum(
                case(
                    (
                        or_(
                            RequirementModel.recommendation == "FLAG_FOR_REVIEW",
                            RequirementModel.analysis_status.in_(["failed", "rate_limited"]),
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("flagged"),
        ).where(RequirementModel.document_id == document_id)
    ).one()

    doc.total_requirements = int(row.total or 0)
    doc.analyzed_count = int(row.analyzed or 0)
    doc.accepted_count = int(row.accepted or 0)
    doc.rejected_count = int(row.rejected or 0)
    doc.flagged_count = int(row.flagged or 0)
    doc.updated_at = datetime.now(timezone.utc)
    session.add(doc)
    session.flush()
    return doc


def get_requirement(
    session: Session, requirement_id: str, document_id: Optional[str] = None
) -> Optional[RequirementModel]:
    """Retrieve a single requirement row by ID (optionally scoped to document_id)."""
    req = session.get(RequirementModel, requirement_id)
    if req is None:
        return None
    if document_id is not None and req.document_id != document_id:
        return None
    return req


def claim_requirement(
    session: Session,
    document_id: str,
    requirement_id: str,
    force: bool = False,
    stale_timeout_minutes: int = 5,
) -> Tuple[str, Optional[RequirementModel]]:
    """
    Atomically claim a specific requirement for synchronous execution.
    Returns (status, requirement):
      - ('claimed', req): Lock acquired, analysis_status='running', attempt_count incremented.
      - ('already_completed', req): Completed already and force=False.
      - ('already_running', req): Actively running (locked within stale_timeout_minutes).
      - ('not_found', None): Requirement or document mismatch.
    """
    now_utc = datetime.now(timezone.utc)
    stale_cutoff = now_utc - timedelta(minutes=stale_timeout_minutes)

    stale_running_cond = and_(
        RequirementModel.analysis_status == "running",
        or_(RequirementModel.locked_at.is_(None), RequirementModel.locked_at < stale_cutoff),
    )

    if force:
        eligible_cond = or_(
            RequirementModel.analysis_status != "running",
            stale_running_cond,
        )
    else:
        eligible_cond = or_(
            RequirementModel.analysis_status.in_(["queued", "failed", "rate_limited", "skipped"]),
            stale_running_cond,
        )

    stmt = (
        update(RequirementModel)
        .where(
            RequirementModel.id == requirement_id,
            RequirementModel.document_id == document_id,
            eligible_cond,
        )
        .values(
            analysis_status="running",
            locked_at=now_utc,
            attempt_count=RequirementModel.attempt_count + 1,
            error_message=None,
            updated_at=now_utc,
        )
        .execution_options(synchronize_session=False)
    )
    res = session.execute(stmt)
    session.commit()
    session.expire_all()

    req = get_requirement(session, requirement_id, document_id=document_id)
    if req is None:
        return ("not_found", None)

    if res.rowcount == 1:
        session.refresh(req)
        return ("claimed", req)

    if req.analysis_status == "completed" and not force:
        return ("already_completed", req)

    return ("already_running", req)


def claim_next_for_analysis(
    session: Session,
    document_id: str,
    filter_ids: Optional[Iterable[str]] = None,
    stale_timeout_minutes: int = 5,
) -> Optional[RequirementModel]:
    """
    Atomically claim the next eligible requirement in sequence order for analysis.
    Uses FOR UPDATE SKIP LOCKED on PostgreSQL and atomic conditional UPDATE fallback on SQLite.
    """
    now_utc = datetime.now(timezone.utc)
    stale_cutoff = now_utc - timedelta(minutes=stale_timeout_minutes)

    eligible_cond = or_(
        RequirementModel.analysis_status.in_(["queued", "failed", "rate_limited"]),
        and_(
            RequirementModel.analysis_status == "running",
            or_(RequirementModel.locked_at.is_(None), RequirementModel.locked_at < stale_cutoff),
        ),
    )

    base_filters = [
        RequirementModel.document_id == document_id,
        eligible_cond,
    ]
    if filter_ids is not None:
        id_list = list(filter_ids)
        if not id_list:
            return None
        base_filters.append(RequirementModel.id.in_(id_list))

    dialect = session.bind.dialect.name if session.bind is not None else "sqlite"

    if dialect == "postgresql":
        # Atomic single-statement claim with SKIP LOCKED for Postgres
        subq = (
            select(RequirementModel.id)
            .where(*base_filters)
            .order_by(RequirementModel.sequence_order.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        stmt = (
            update(RequirementModel)
            .where(RequirementModel.id == subq)
            .values(
                analysis_status="running",
                locked_at=now_utc,
                attempt_count=RequirementModel.attempt_count + 1,
                error_message=None,
                updated_at=now_utc,
            )
            .returning(RequirementModel.id)
        )
        claimed_id = session.execute(stmt).scalar_one_or_none()
        session.commit()
        if not claimed_id:
            return None
        return session.get(RequirementModel, claimed_id)

    # SQLite / generic portable atomic conditional update loop
    candidates = session.execute(
        select(RequirementModel.id)
        .where(*base_filters)
        .order_by(RequirementModel.sequence_order.asc())
        .limit(10)
    ).scalars().all()

    for cid in candidates:
        status, req = claim_requirement(
            session,
            document_id=document_id,
            requirement_id=cid,
            force=False,
            stale_timeout_minutes=stale_timeout_minutes,
        )
        if status == "claimed" and req is not None:
            return req

    return None


def save_analysis_result(
    session: Session,
    requirement_id: str,
    execution_result_dict: Optional[Dict[str, Any]] = None,
    status: str = "completed",
    error_message: Optional[str] = None,
) -> Optional[RequirementModel]:
    """
    Persist analysis outputs onto the requirement row.
    HUMAN DECISION PROTECTION: Only touches analysis columns; NEVER overwrites
    human_status, human_decision, or final_text.
    """
    req = session.get(RequirementModel, requirement_id)
    if req is None:
        return None

    now_utc = datetime.now(timezone.utc)
    update_values: Dict[str, Any] = {
        "analysis_status": status,
        "error_message": error_message,
        "locked_at": None,
        "updated_at": now_utc,
    }

    if execution_result_dict is not None:
        l1 = execution_result_dict.get("layer1_result")
        l2 = execution_result_dict.get("layer2_result")
        l3 = execution_result_dict.get("layer3_result")
        l4 = execution_result_dict.get("layer4_result")
        score = l1.get("overall_quality_score") if isinstance(l1, dict) else None
        recommendation = _derive_recommendation(req.text, l1, l3, l4)

        update_values.update({
            "layer1_output": l1,
            "layer2_output": l2,
            "layer3_output": l3,
            "layer4_output": l4,
            "execution_result": execution_result_dict,
            "overall_score": float(score) if score is not None else None,
            "recommendation": recommendation,
        })

    session.execute(
        update(RequirementModel)
        .where(RequirementModel.id == requirement_id)
        .values(**update_values)
    )
    session.flush()
    recalculate_document_counts(session, req.document_id)
    session.commit()
    session.expire(req)
    return session.get(RequirementModel, requirement_id)


def _normalize_human_status(raw_status: str) -> Tuple[str, HumanDecisionStatus]:
    """
    Normalize input decision string to:
      (db_human_status, Layer5 HumanDecisionStatus enum)
    """
    s = raw_status.strip().lower()
    if s == "accepted":
        return ("accepted", HumanDecisionStatus.ACCEPTED)
    if s == "rejected":
        return ("rejected", HumanDecisionStatus.REJECTED)
    if s in ("modified", "edited_by_human", "edited"):
        return ("modified", HumanDecisionStatus.EDITED_BY_HUMAN)
    if s in ("pending", "pending_review"):
        return ("pending_review", HumanDecisionStatus.PENDING_REVIEW)
    raise ValueError(f"Unsupported human decision status: {raw_status}")


def record_human_decision(
    session: Session,
    requirement_id: str,
    document_id: str,
    status: str,
    comments: Optional[str] = None,
    modified_text: Optional[str] = None,
    author: str = "reviewer",
) -> Optional[RequirementModel]:
    """
    Record an explicit human reviewer decision (Accept / Reject / Modify / Reset).
    Updates human_status, human_decision, final_text, and keeps embedded Layer 5 dossier in sync.
    """
    req = get_requirement(session, requirement_id, document_id=document_id)
    if req is None:
        return None

    db_status, enum_status = _normalize_human_status(status)
    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.isoformat()

    refined_text = (req.layer3_output or {}).get("refined_text") if isinstance(req.layer3_output, dict) else None

    if enum_status == HumanDecisionStatus.ACCEPTED:
        final_text = refined_text or req.text
    elif enum_status == HumanDecisionStatus.REJECTED:
        final_text = req.text
    elif enum_status == HumanDecisionStatus.EDITED_BY_HUMAN:
        if not modified_text or not modified_text.strip():
            raise ValueError("modified_text must be provided when decision is 'modified' or 'edited_by_human'")
        final_text = modified_text.strip()
    else:
        final_text = req.text

    decision_payload = {
        "status": enum_status.value,
        "final_text": final_text,
        "reviewer_comments": comments,
        "decision_timestamp": now_iso if enum_status != HumanDecisionStatus.PENDING_REVIEW else None,
        "author": author,
    }

    # Keep execution_result.layer5_result.human_decision synchronized if present
    updated_exec = dict(req.execution_result) if isinstance(req.execution_result, dict) else None
    if updated_exec is not None and isinstance(updated_exec.get("layer5_result"), dict):
        l5_dict = dict(updated_exec["layer5_result"])
        try:
            l5_model = Layer5Output(**l5_dict)
            mgr = Layer5HumanDecisionManager()
            updated_l5 = mgr.record_decision(
                dossier=l5_model,
                status=enum_status,
                comments=comments,
                custom_text=final_text if enum_status == HumanDecisionStatus.EDITED_BY_HUMAN else None,
            )
            l5_out = updated_l5.model_dump()
            l5_out["human_decision"]["author"] = author
            updated_exec["layer5_result"] = l5_out
        except Exception as exc:
            logger.debug("Fallback direct layer5 dict sync for %s: %s", req.id, exc)
            l5_dict["human_decision"] = decision_payload
            updated_exec["layer5_result"] = l5_dict

    values: Dict[str, Any] = {
        "human_status": db_status,
        "human_decision": decision_payload,
        "final_text": final_text,
        "updated_at": now_utc,
    }
    if updated_exec is not None:
        values["execution_result"] = updated_exec

    session.execute(
        update(RequirementModel)
        .where(RequirementModel.id == requirement_id, RequirementModel.document_id == document_id)
        .values(**values)
    )
    session.flush()
    recalculate_document_counts(session, document_id)
    session.commit()
    session.expire(req)
    return session.get(RequirementModel, requirement_id)


def bulk_human_decision(
    session: Session,
    document_id: str,
    requirement_ids: List[str],
    status: str,
    comments: Optional[str] = None,
    author: str = "reviewer",
) -> List[RequirementModel]:
    """Apply a human decision ('accepted', 'rejected', 'pending_review') across multiple requirements."""
    updated: List[RequirementModel] = []
    for rid in requirement_ids:
        row = record_human_decision(
            session=session,
            requirement_id=rid,
            document_id=document_id,
            status=status,
            comments=comments,
            author=author,
        )
        if row is not None:
            updated.append(row)
    return updated


def reset_requirement(
    session: Session,
    document_id: str,
    requirement_id: str,
    clear_analysis: bool = False,
) -> Optional[RequirementModel]:
    """Reset a requirement's analysis_status back to 'queued' and release any stale lock."""
    req = get_requirement(session, requirement_id, document_id=document_id)
    if req is None:
        return None

    now_utc = datetime.now(timezone.utc)
    values: Dict[str, Any] = {
        "analysis_status": "queued",
        "locked_at": None,
        "error_message": None,
        "updated_at": now_utc,
    }
    if clear_analysis:
        values.update({
            "layer1_output": None,
            "layer2_output": None,
            "layer3_output": None,
            "layer4_output": None,
            "execution_result": None,
            "overall_score": None,
            "recommendation": None,
        })

    session.execute(
        update(RequirementModel)
        .where(RequirementModel.id == requirement_id, RequirementModel.document_id == document_id)
        .values(**values)
    )
    session.flush()
    recalculate_document_counts(session, document_id)
    session.commit()
    session.expire(req)
    return session.get(RequirementModel, requirement_id)
