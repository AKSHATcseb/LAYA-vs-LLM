"""
SQLAlchemy models for SQAM Quality Lab.
Defines persistent document workspaces (srs_documents) and individual requirements (requirements)
with full execution state, ISO 29148 analysis layer outputs, and human review decisions.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from api.db.engine import Base

# Portable JSON column: uses JSONB on PostgreSQL for indexed queries, standard JSON on SQLite
JSONVariant = JSON().with_variant(JSONB, "postgresql")


class UTCDateTime(TypeDecorator):
    """Stores UTC datetimes consistently and restores UTC tzinfo on SQLite reads."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is not None:
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            else:
                value = value.astimezone(timezone.utc)
            if dialect.name == "sqlite":
                return value.replace(tzinfo=None)
        return value

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


class SRSDocumentModel(Base):
    """
    Persistent document workspace representing an uploaded or parsed SRS document.
    Maintains workspace-level metadata, settings snapshot, and requirement status counts.
    """

    __tablename__ = "srs_documents"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=False)
    source_filename = Column(String(255), nullable=False)
    content_hash = Column(String(64), nullable=False, index=True)
    srs_context = Column(JSONVariant, nullable=True)
    settings_snapshot = Column(JSONVariant, nullable=True)
    total_requirements = Column(Integer, default=0, nullable=False)
    analyzed_count = Column(Integer, default=0, nullable=False)
    accepted_count = Column(Integer, default=0, nullable=False)
    rejected_count = Column(Integer, default=0, nullable=False)
    flagged_count = Column(Integer, default=0, nullable=False)
    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
    updated_at = Column(UTCDateTime(), server_default=func.now(), onupdate=func.now(), nullable=False)

    requirements = relationship(
        "RequirementModel",
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="RequirementModel.sequence_order",
        lazy="selectin",
    )

    def to_dict(self, include_requirements: bool = False) -> dict[str, Any]:
        """Convert model to dictionary for API serialization."""
        data: dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "source_filename": self.source_filename,
            "content_hash": self.content_hash,
            "srs_context": self.srs_context or {},
            "settings_snapshot": self.settings_snapshot or {},
            "total_requirements": self.total_requirements or 0,
            "analyzed_count": self.analyzed_count or 0,
            "accepted_count": self.accepted_count or 0,
            "rejected_count": self.rejected_count or 0,
            "flagged_count": self.flagged_count or 0,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }
        if include_requirements and self.requirements is not None:
            data["requirements"] = [req.to_dict() for req in self.requirements]
        return data


class RequirementModel(Base):
    """
    Individual requirement row within an SRS document workspace.
    Stores raw requirement text, layer analysis outputs, overall score,
    recommendation, execution lock, and human review decision.
    """

    __tablename__ = "requirements"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = Column(
        String(36),
        ForeignKey("srs_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence_order = Column(Integer, nullable=False)
    req_id = Column(String(100), nullable=False)
    text = Column(Text, nullable=False)
    requirement_type = Column(String(50), default="functional", nullable=False)
    section = Column(String(100), nullable=True)
    page = Column(Integer, nullable=True)

    # Analysis lifecycle status: 'queued' | 'running' | 'completed' | 'failed' | 'rate_limited' | 'skipped'
    analysis_status = Column(String(50), default="queued", nullable=False, index=True)

    # Layer outputs & execution results
    layer1_output = Column(JSONVariant, nullable=True)
    layer2_output = Column(JSONVariant, nullable=True)
    layer3_output = Column(JSONVariant, nullable=True)
    layer4_output = Column(JSONVariant, nullable=True)
    execution_result = Column(JSONVariant, nullable=True)
    overall_score = Column(Float, nullable=True)
    recommendation = Column(String(50), nullable=True)

    # Human review workflow: 'pending_review' | 'accepted' | 'rejected' | 'modified'
    human_status = Column(String(50), default="pending_review", nullable=False, index=True)
    human_decision = Column(JSONVariant, nullable=True)
    final_text = Column(Text, nullable=True)

    # Execution error and retry metadata
    error_message = Column(Text, nullable=True)
    attempt_count = Column(Integer, default=0, nullable=False)
    locked_at = Column(UTCDateTime(), nullable=True)

    created_at = Column(UTCDateTime(), server_default=func.now(), nullable=False)
    updated_at = Column(UTCDateTime(), server_default=func.now(), onupdate=func.now(), nullable=False)

    document = relationship("SRSDocumentModel", back_populates="requirements")

    __table_args__ = (
        UniqueConstraint("document_id", "sequence_order", name="uq_doc_sequence"),
        Index("ix_req_doc_status", "document_id", "analysis_status"),
        Index("ix_req_doc_human", "document_id", "human_status"),
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert model to dictionary for API serialization."""
        return {
            "id": self.id,
            "document_id": self.document_id,
            "sequence_order": self.sequence_order,
            "req_id": self.req_id,
            "text": self.text,
            "requirement_type": self.requirement_type or "functional",
            "section": self.section,
            "page": self.page,
            "analysis_status": self.analysis_status,
            "layer1_output": self.layer1_output,
            "layer2_output": self.layer2_output,
            "layer3_output": self.layer3_output,
            "layer4_output": self.layer4_output,
            "execution_result": self.execution_result,
            "overall_score": self.overall_score,
            "recommendation": self.recommendation,
            "human_status": self.human_status,
            "human_decision": self.human_decision,
            "final_text": self.final_text or self.text,
            "error_message": self.error_message,
            "attempt_count": self.attempt_count or 0,
            "locked_at": _iso(self.locked_at),
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }
