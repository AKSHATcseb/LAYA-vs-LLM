"""
Unit tests for backend.db (SQLAlchemy engine, models, and atomic repository operations).
Runs offline against an isolated in-memory SQLite database.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ANALYZER_DIR = ROOT_DIR / "LLM-Based-Software-Requirement-Quality-Analyser"
for p in (str(ROOT_DIR), str(ANALYZER_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from api.db.engine import create_db_engine, get_db_info, get_session_factory, init_db
from api.db.models import RequirementModel, SRSDocumentModel
from api.db import repository as repo


@pytest.fixture()
def db_session():
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    SessionFactory = get_session_factory(engine)
    session = SessionFactory()
    try:
        yield session, engine
    finally:
        session.close()
        engine.dispose()


def test_db_health_info(db_session):
    _, engine = db_session
    info = get_db_info(engine)
    assert info["connected"] is True
    assert info["status"] == "healthy"
    assert info["dialect"] == "sqlite"


def test_create_document_allows_duplicate_req_ids(db_session):
    session, _ = db_session
    reqs = [
        {"req_id": "REQ-001", "text": "The system shall allow user login.", "requirement_type": "functional", "section": "3.1", "page": 2},
        {"req_id": "REQ-001", "text": "The system shall encrypt passwords with Argon2.", "requirement_type": "non_functional", "section": "4.2", "page": 5},
        {"req_id": "REQ-002", "text": "The system shall process cart changes within 500ms.", "req_type": "Non-Functional"},
    ]
    doc = repo.create_document(
        session=session,
        title="Online Shopping SRS",
        source_filename="samplesrs4.pdf",
        content_hash=repo.compute_content_hash("sample bytes"),
        requirements_data=reqs,
        srs_context={"domain_summary": "E-commerce platform"},
        settings_snapshot={"provider": "mock", "model": "mock-default"},
    )

    assert doc.id is not None
    assert doc.total_requirements == 3
    assert doc.analyzed_count == 0

    fetched = repo.get_document(session, doc.id)
    assert fetched is not None
    assert len(fetched.requirements) == 3
    # Distinct UUID primary keys even with duplicate req_id
    assert fetched.requirements[0].req_id == "REQ-001"
    assert fetched.requirements[1].req_id == "REQ-001"
    assert fetched.requirements[0].id != fetched.requirements[1].id
    assert fetched.requirements[0].sequence_order == 0
    assert fetched.requirements[1].sequence_order == 1
    assert fetched.requirements[2].requirement_type == "non_functional"


def test_atomic_claim_and_stale_lock_recovery(db_session):
    session, _ = db_session
    doc = repo.create_document(
        session=session,
        title="Claim Test",
        source_filename="test.txt",
        content_hash="abc123",
        requirements_data=[
            {"req_id": "REQ-1", "text": "First requirement."},
            {"req_id": "REQ-2", "text": "Second requirement."},
        ],
    )
    r1, r2 = doc.requirements[0], doc.requirements[1]

    # Claim r1
    status1, claimed1 = repo.claim_requirement(session, doc.id, r1.id)
    assert status1 == "claimed"
    assert claimed1 is not None
    assert claimed1.analysis_status == "running"
    assert claimed1.attempt_count == 1
    assert claimed1.locked_at is not None

    # Concurrent claim on r1 while lock is fresh -> already_running
    status_dup, dup_req = repo.claim_requirement(session, doc.id, r1.id)
    assert status_dup == "already_running"
    assert dup_req is not None
    assert dup_req.attempt_count == 1

    # Simulate stale lock (6 minutes old)
    stale_time = datetime.now(timezone.utc) - timedelta(minutes=6)
    session.query(RequirementModel).filter(RequirementModel.id == r1.id).update({"locked_at": stale_time})
    session.commit()

    # Claim should recover stale lock
    status_rec, rec_req = repo.claim_requirement(session, doc.id, r1.id, stale_timeout_minutes=5)
    assert status_rec == "claimed"
    assert rec_req is not None
    assert rec_req.attempt_count == 2

    # Save completed result
    saved = repo.save_analysis_result(
        session,
        r1.id,
        execution_result_dict={
            "layer1_result": {"overall_quality_score": 8.5, "shortcomings": []},
            "layer3_result": {"refined_text": "The system shall support first requirement cleanly.", "changes_made": ["Added shall"]},
            "layer4_result": {"verdict": "validated", "is_valid": True},
        },
        status="completed",
    )
    assert saved is not None
    assert saved.analysis_status == "completed"
    assert saved.overall_score == 8.5
    assert saved.recommendation == "ACCEPT_WITH_REVISION"
    assert saved.locked_at is None

    # Re-claiming completed without force returns already_completed
    status_done, _ = repo.claim_requirement(session, doc.id, r1.id, force=False)
    assert status_done == "already_completed"

    # Re-claiming with force=True succeeds
    status_force, forced_req = repo.claim_requirement(session, doc.id, r1.id, force=True)
    assert status_force == "claimed"
    assert forced_req is not None
    assert forced_req.attempt_count == 3

    # claim_next_for_analysis picks r2 next
    next_claimed = repo.claim_next_for_analysis(session, doc.id)
    assert next_claimed is not None
    assert next_claimed.id == r2.id


def test_human_decision_protection_on_reanalysis(db_session):
    session, _ = db_session
    doc = repo.create_document(
        session=session,
        title="Decision Protection",
        source_filename="dp.txt",
        content_hash="dp123",
        requirements_data=[{"req_id": "REQ-1", "text": "Original text."}],
    )
    req = doc.requirements[0]

    # Initial analysis completes
    repo.save_analysis_result(
        session,
        req.id,
        execution_result_dict={
            "layer1_result": {"overall_quality_score": 7.0},
            "layer3_result": {"refined_text": "AI suggested text v1.", "changes_made": ["Clarified"]},
            "layer4_result": {"verdict": "validated", "is_valid": True},
            "layer5_result": {
                "req_id": "REQ-1",
                "original_text": "Original text.",
                "refined_text": "AI suggested text v1.",
                "human_decision": {
                    "status": "pending_review",
                    "final_text": "AI suggested text v1.",
                },
            },
        },
    )

    # Human reviewer accepts with custom modification
    reviewed = repo.record_human_decision(
        session,
        requirement_id=req.id,
        document_id=doc.id,
        status="modified",
        modified_text="Reviewer final authoritative text.",
        comments="Tightened wording",
    )
    assert reviewed is not None
    assert reviewed.human_status == "modified"
    assert reviewed.final_text == "Reviewer final authoritative text."

    # Re-analysis completes later -> MUST NOT overwrite human_status or final_text
    repo.claim_requirement(session, doc.id, req.id, force=True)
    reanalyzed = repo.save_analysis_result(
        session,
        req.id,
        execution_result_dict={
            "layer1_result": {"overall_quality_score": 9.2},
            "layer3_result": {"refined_text": "AI suggested text v2.", "changes_made": ["Re-clarified"]},
            "layer4_result": {"verdict": "validated", "is_valid": True},
        },
    )
    assert reanalyzed is not None
    assert reanalyzed.overall_score == 9.2
    assert reanalyzed.human_status == "modified"
    assert reanalyzed.final_text == "Reviewer final authoritative text."
    assert reanalyzed.human_decision["final_text"] == "Reviewer final authoritative text."


def test_bulk_decisions_reset_and_cascade_delete(db_session):
    session, _ = db_session
    doc = repo.create_document(
        session=session,
        title="Bulk Ops",
        source_filename="bulk.txt",
        content_hash="bulk123",
        requirements_data=[
            {"req_id": "R1", "text": "Req 1"},
            {"req_id": "R2", "text": "Req 2"},
            {"req_id": "R3", "text": "Req 3"},
        ],
    )
    ids = [r.id for r in doc.requirements]

    repo.bulk_human_decision(session, doc.id, ids[:2], status="accepted", comments="LGTM")
    repo.record_human_decision(session, ids[2], doc.id, status="rejected", comments="Out of scope")

    updated_doc = repo.get_document(session, doc.id)
    assert updated_doc is not None
    assert updated_doc.accepted_count == 2
    assert updated_doc.rejected_count == 1

    # Reset status on R1
    reset_req = repo.reset_requirement(session, doc.id, ids[0], clear_analysis=True)
    assert reset_req is not None
    assert reset_req.analysis_status == "queued"

    # Delete workspace -> cascade removes all requirements
    assert repo.delete_document(session, doc.id) is True
    assert repo.get_document(session, doc.id) is None
    assert session.query(RequirementModel).filter(RequirementModel.document_id == doc.id).count() == 0
