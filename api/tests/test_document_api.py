"""
Integration tests for the persistent Document & Requirement Workflow API endpoints.
Uses an isolated temporary SQLite database and MockLLMClient (no network or external keys needed).
"""

from __future__ import annotations

import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ANALYZER_DIR = ROOT_DIR / "LLM-Based-Software-Requirement-Quality-Analyser"
for p in (str(ROOT_DIR), str(ANALYZER_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from api.db.engine import get_engine, init_db, reset_engine
from api.db.models import RequirementModel
from api.db.engine import get_session_factory
from api.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_sqam.db"
    monkeypatch.setenv("SQAM_DB_PATH", str(db_file))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    reset_engine()
    init_db(get_engine())

    with TestClient(app) as tc:
        yield tc

    reset_engine()


def test_health_endpoints(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"

    db_res = client.get("/api/health/db")
    assert db_res.status_code == 200
    data = db_res.json()
    assert data["connected"] is True
    assert data["dialect"] == "sqlite"


def test_create_list_get_delete_document_json(client: TestClient):
    payload = {
        "title": "Checkout Service SRS",
        "source_filename": "checkout_srs.pdf",
        "requirements": [
            {"req_id": "REQ-001", "text": "The system shall allow customers to add items to the cart.", "requirement_type": "functional", "section": "3.1", "page": 1},
            {"req_id": "REQ-001", "text": "The system shall respond to cart updates within 200ms.", "requirement_type": "non_functional", "section": "4.1", "page": 4},
        ],
    }

    create_res = client.post("/api/documents", json=payload)
    assert create_res.status_code == 200
    doc = create_res.json()
    doc_id = doc["id"]
    assert doc["title"] == "Checkout Service SRS"
    assert doc["total_requirements"] == 2
    assert len(doc["requirements"]) == 2
    assert doc["requirements"][0]["analysis_status"] == "queued"
    assert doc["requirements"][0]["id"] != doc["requirements"][1]["id"]

    list_res = client.get("/api/documents")
    assert list_res.status_code == 200
    assert list_res.json()["count"] >= 1

    get_res = client.get(f"/api/documents/{doc_id}")
    assert get_res.status_code == 200
    assert len(get_res.json()["requirements"]) == 2

    del_res = client.delete(f"/api/documents/{doc_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    get_after = client.get(f"/api/documents/{doc_id}")
    assert get_after.status_code == 404


def test_create_document_from_multipart_upload(client: TestClient):
    srs_text = (
        "1. Introduction\n"
        "This document describes the Library Management System.\n\n"
        "3. Functional Requirements\n"
        "FR-1: The system shall allow librarians to register new book titles with ISBN validation.\n"
        "FR-2: The system shall allow members to search the catalog by author, title, or subject.\n\n"
        "4. Non-Functional Requirements\n"
        "NFR-1: The search endpoint shall return results within 500 milliseconds for 95% of queries.\n"
    )
    files = {"file": ("library_srs.txt", io.BytesIO(srs_text.encode("utf-8")), "text/plain")}
    res = client.post("/api/documents", files=files, data={"title": "Library SRS"})
    assert res.status_code == 200
    doc = res.json()
    assert doc["title"] == "Library SRS"
    assert doc["total_requirements"] >= 2
    assert all(r["analysis_status"] == "queued" for r in doc["requirements"])


def test_per_requirement_analyze_lock_and_decision_protection(client: TestClient):
    create_res = client.post(
        "/api/documents",
        json={
            "title": "Auth SRS",
            "requirements": [
                {"req_id": "FR-1", "text": "The system shall authenticate users via email and password."},
                {"req_id": "FR-2", "text": "The system shall lock accounts after 5 failed attempts."},
            ],
        },
    )
    doc = create_res.json()
    doc_id = doc["id"]
    r1_id = doc["requirements"][0]["id"]
    r2_id = doc["requirements"][1]["id"]

    # Analyze r1 synchronously with mock provider
    an_res = client.post(
        f"/api/documents/{doc_id}/requirements/{r1_id}/analyze",
        json={"force": False, "options": {"provider": "mock", "model": "mock-default"}},
    )
    assert an_res.status_code == 200
    r1_data = an_res.json()
    assert r1_data["analysis_status"] == "completed"
    assert r1_data["cached"] is False
    assert r1_data["attempt_count"] == 1
    assert r1_data["overall_score"] is not None
    assert r1_data["layer1_output"] is not None
    assert r1_data["layer4_output"] is not None

    # Repeat call without force returns cached
    cached_res = client.post(f"/api/documents/{doc_id}/requirements/{r1_id}/analyze", json={"force": False})
    assert cached_res.status_code == 200
    assert cached_res.json()["cached"] is True
    assert cached_res.json()["attempt_count"] == 1

    # Reviewer modifies r1 while r2 is STILL queued (not yet analyzed!)
    dec_res = client.post(
        f"/api/documents/{doc_id}/requirements/{r1_id}/decision",
        json={
            "status": "modified",
            "modified_text": "The system shall authenticate users using Argon2id hashed credentials.",
            "comments": "Specified hashing algorithm",
        },
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["human_status"] == "modified"
    assert dec_res.json()["final_text"] == "The system shall authenticate users using Argon2id hashed credentials."
    assert dec_res.json()["document"]["accepted_count"] == 1

    # Re-analyze r1 with force=True -> human decision & final_text MUST survive!
    re_res = client.post(
        f"/api/documents/{doc_id}/requirements/{r1_id}/analyze",
        json={"force": True, "options": {"provider": "mock"}},
    )
    assert re_res.status_code == 200
    re_data = re_res.json()
    assert re_data["attempt_count"] == 2
    assert re_data["human_status"] == "modified"
    assert re_data["final_text"] == "The system shall authenticate users using Argon2id hashed credentials."

    # Verify HTTP 409 Conflict if r2 has an active fresh lock
    SessionFactory = get_session_factory(get_engine())
    with SessionFactory() as s:
        s.query(RequirementModel).filter(RequirementModel.id == r2_id).update(
            {"analysis_status": "running", "locked_at": datetime.now(timezone.utc)}
        )
        s.commit()

    conflict_res = client.post(f"/api/documents/{doc_id}/requirements/{r2_id}/analyze", json={"force": False})
    assert conflict_res.status_code == 409

    # Reset r2 back to queued
    reset_res = client.post(f"/api/documents/{doc_id}/requirements/{r2_id}/reset")
    assert reset_res.status_code == 200
    assert reset_res.json()["analysis_status"] == "queued"


def test_bulk_decision_and_partial_exports(client: TestClient):
    create_res = client.post(
        "/api/documents",
        json={
            "title": "Export Test SRS",
            "requirements": [
                {"req_id": "R1", "text": "The system shall export JSON reports."},
                {"req_id": "R2", "text": "The system shall export CSV reports."},
                {"req_id": "R3", "text": "The system shall remain queued for later."},
            ],
        },
    )
    doc = create_res.json()
    doc_id = doc["id"]
    r1_id = doc["requirements"][0]["id"]
    r2_id = doc["requirements"][1]["id"]

    # Analyze R1 and R2, leave R3 queued
    client.post(f"/api/documents/{doc_id}/requirements/{r1_id}/analyze", json={"options": {"provider": "mock"}})
    client.post(f"/api/documents/{doc_id}/requirements/{r2_id}/analyze", json={"options": {"provider": "mock"}})

    # Bulk accept R1, reject R2
    bulk_acc = client.post(
        f"/api/documents/{doc_id}/requirements/bulk-decision",
        json={"requirement_ids": [r1_id], "status": "accepted"},
    )
    assert bulk_acc.status_code == 200
    assert bulk_acc.json()["document"]["accepted_count"] == 1

    client.post(
        f"/api/documents/{doc_id}/requirements/{r2_id}/decision",
        json={"status": "rejected", "comments": "Not needed"},
    )

    # Export JSON accepted_only -> only 1 item (R1)
    exp_acc_json = client.get(f"/api/documents/{doc_id}/export?format=json&filter=accepted_only")
    assert exp_acc_json.status_code == 200
    parsed_acc = json.loads(exp_acc_json.text)
    assert len(parsed_acc) == 1
    assert parsed_acc[0]["requirement"]["req_id"] == "R1"

    # Export CSV completed_only -> 2 items (R1, R2)
    exp_comp_csv = client.get(f"/api/documents/{doc_id}/export?format=csv&filter=completed_only")
    assert exp_comp_csv.status_code == 200
    assert "R1" in exp_comp_csv.text
    assert "R2" in exp_comp_csv.text
    assert "R3" not in exp_comp_csv.text

    # Export PDF all -> valid PDF bytes
    exp_pdf = client.get(f"/api/documents/{doc_id}/export?format=pdf&filter=all")
    assert exp_pdf.status_code == 200
    assert exp_pdf.content.startswith(b"%PDF")
