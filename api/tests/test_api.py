"""
api.tests.test_api
~~~~~~~~~~~~~~~~~~
Unit tests for the FastAPI backend using TestClient and the Mock LLM client.
"""

from __future__ import annotations

import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Ensure root workspace and analyzer package are in sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ANALYZER_DIR = ROOT_DIR / "LLM-Based-Software-Requirement-Quality-Analyser"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(ANALYZER_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZER_DIR))

from api.main import app
from api.services.pipeline_service import settings

client = TestClient(app)


def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_get_and_update_settings():
    res = client.get("/api/settings")
    assert res.status_code == 200
    data = res.json()
    assert "provider" in data
    assert "providers" in data
    assert any(p["id"] == "mock" for p in data["providers"])

    # Update temperature
    update_res = client.post("/api/settings", json={"temperature": 0.2, "provider": "mock"})
    assert update_res.status_code == 200
    assert update_res.json()["temperature"] == 0.2
    assert update_res.json()["provider"] == "mock"


def test_analyze_single_requirement_mock():
    payload = {
        "requirement": {
            "req_id": "REQ-TEST-101",
            "text": "The system shall quickly alert the user if temperature is high.",
            "req_type": "Functional",
        },
        "srs_context": {
            "document_title": "Thermal Control System",
            "domain_summary": "Monitors thermal states and alarms.",
            "surrounding_requirements": [],
            "glossary": {},
            "applicable_standards": ["ISO/IEC/IEEE 29148"],
        },
        "options": {
            "provider": "mock",
            "temperature": 0.0,
            "judge": "llm",
        },
    }

    res = client.post("/api/analyze", json=payload)
    assert res.status_code == 200
    result = res.json()

    assert result["requirement"]["req_id"] == "REQ-TEST-101"
    assert result["status"] == "completed"

    # Layer 1
    assert result["layer1_result"] is not None
    assert len(result["layer1_result"]["attribute_scores"]) == 7
    assert "overall_quality_score" in result["layer1_result"]

    # Layer 2
    assert result["layer2_result"] is not None
    assert "retained_defects" in result["layer2_result"]

    # Layer 3
    assert result["layer3_result"] is not None
    assert result["layer3_result"]["refined_text"]

    # Layer 4
    assert result["layer4_result"] is not None
    assert result["layer4_result"]["verdict"] in ["validated", "rejected", "needs_human_attention"]

    # Layer 5
    assert result["layer5_result"] is not None
    assert result["layer5_result"]["human_decision"]["status"] == "pending_review"


def test_human_decision_flow():
    # Analyze first
    client.post("/api/analyze", json={
        "requirement": {
            "req_id": "REQ-DECIDE-01",
            "text": "The system should be fast.",
        },
        "options": {"provider": "mock"},
    })

    # Accept decision
    decide_res = client.post("/api/decision", json={
        "req_id": "REQ-DECIDE-01",
        "status": "accepted",
        "reviewer_comments": "Looks good to me.",
    })
    assert decide_res.status_code == 200
    d_data = decide_res.json()
    assert d_data["layer5_result"]["human_decision"]["status"] == "accepted"
    assert d_data["layer5_result"]["human_decision"]["reviewer_comments"] == "Looks good to me."

    # Edit decision
    edit_res = client.post("/api/decision", json={
        "req_id": "REQ-DECIDE-01",
        "status": "edited_by_human",
        "custom_text": "The system response time shall not exceed 100 milliseconds.",
        "reviewer_comments": "Manually tightened constraint.",
    })
    assert edit_res.status_code == 200
    e_data = edit_res.json()
    assert e_data["layer5_result"]["human_decision"]["status"] == "edited_by_human"
    assert e_data["layer5_result"]["human_decision"]["final_text"] == "The system response time shall not exceed 100 milliseconds."


def test_bulk_human_decision_flow():
    # Analyze 2 requirements
    client.post("/api/analyze", json={
        "requirement": {
            "req_id": "REQ-BULK-01",
            "text": "The system shall quickly process user queries.",
        },
        "options": {"provider": "mock"},
    })
    client.post("/api/analyze", json={
        "requirement": {
            "req_id": "REQ-BULK-02",
            "text": "The system shall display intuitive dashboards.",
        },
        "options": {"provider": "mock"},
    })

    # Bulk Accept All
    bulk_accept = client.post("/api/decision/bulk", json={
        "req_ids": ["REQ-BULK-01", "REQ-BULK-02"],
        "status": "accepted",
        "reviewer_comments": "Bulk accepted all in one click.",
    })
    assert bulk_accept.status_code == 200
    res_list = bulk_accept.json()
    assert len(res_list) == 2
    for item in res_list:
        assert item["layer5_result"]["human_decision"]["status"] == "accepted"
        assert item["layer5_result"]["human_decision"]["reviewer_comments"] == "Bulk accepted all in one click."

    # Bulk Reject All
    bulk_reject = client.post("/api/decision/bulk", json={
        "req_ids": ["REQ-BULK-01", "REQ-BULK-02"],
        "status": "rejected",
        "reviewer_comments": "Bulk rejected all in one click.",
    })
    assert bulk_reject.status_code == 200
    reject_list = bulk_reject.json()
    assert len(reject_list) == 2
    for item in reject_list:
        assert item["layer5_result"]["human_decision"]["status"] == "rejected"

    # Now verify individual review still allows manual editing
    manual_edit = client.post("/api/decision", json={
        "req_id": "REQ-BULK-01",
        "status": "edited_by_human",
        "custom_text": "The system shall process user queries within 150 ms.",
        "reviewer_comments": "Manual review edit after bulk reject.",
    })
    assert manual_edit.status_code == 200
    m_data = manual_edit.json()
    assert m_data["layer5_result"]["human_decision"]["status"] == "edited_by_human"
    assert m_data["layer5_result"]["human_decision"]["final_text"] == "The system shall process user queries within 150 ms."

    # Verify REQ-BULK-02 is still rejected
    req2_res = client.get("/api/results/REQ-BULK-02")
    assert req2_res.status_code == 200
    assert req2_res.json()["layer5_result"]["human_decision"]["status"] == "rejected"


def test_batch_parse_text():
    text = (
        "1.1 Navigation\n"
        "REQ-01: The system shall compute routes.\n"
        "REQ-02: The system shall display the map within 1 second."
    )
    res = client.post("/api/batch/parse-text", data={"text": text, "title": "Test Specs"})
    assert res.status_code == 200
    data = res.json()
    assert data["total_count"] == 2
    assert len(data["requirements"]) == 2
    assert data["requirements"][0]["req_id"] == "REQ-01"
    assert data["requirements"][0]["req_type"] == "Functional"
    assert data["requirements"][1]["req_id"] == "REQ-02"
    assert data["requirements"][1]["req_type"] == "Non-Functional"
    assert data["validation_summary"]["total_functional"] == 1
    assert data["validation_summary"]["total_non_functional"] == 1
    assert len(data["extracted_requirements"]) == 2
    assert data["srs_context"]["document_title"] == "Test Specs"


def test_batch_parse_docx_upload_and_filtering():
    import io
    docx_mod = pytest.importorskip("docx")

    doc = docx_mod.Document()
    doc.add_heading("Cloud Storage Gateway SRS", level=1)
    doc.add_heading("1.2 Background", level=2)
    doc.add_paragraph("This project modernizes archival object routing for hospital teams.")
    doc.add_heading("1.3 Definitions", level=2)
    doc.add_paragraph("SLA: Service Level Agreement governing latency.")

    doc.add_heading("3. Specific Requirements", level=2)
    doc.add_paragraph("GW-01: The system shall archive incoming files across:")
    doc.add_paragraph("Primary SSD tier", style="List Bullet")
    doc.add_paragraph("Cold object glacier tier", style="List Bullet")

    tbl = doc.add_table(rows=3, cols=2)
    tbl.rows[0].cells[0].text = "Requirement ID"
    tbl.rows[0].cells[1].text = "Description"
    tbl.rows[1].cells[0].text = "GW-FR-02"
    tbl.rows[1].cells[1].text = "The system shall send webhook alerts when upload validation completes."
    tbl.rows[2].cells[0].text = "GW-NFR-01"
    tbl.rows[2].cells[1].text = "The gateway shall sustain 99.95% uptime across redundant availability zones."

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    res = client.post(
        "/api/batch/parse",
        files={
            "file": (
                "gateway_srs.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_count"] == 3
    by_id = {r["req_id"]: r for r in data["requirements"]}
    assert by_id["GW-01"]["req_type"] == "Functional"
    assert "Primary SSD tier" in by_id["GW-01"]["text"]
    assert by_id["GW-FR-02"]["req_type"] == "Functional"
    assert by_id["GW-NFR-01"]["req_type"] == "Non-Functional"
    assert "SLA" in data["srs_context"]["glossary"]
    assert data["validation_summary"]["total_functional"] == 2
    assert data["validation_summary"]["total_non_functional"] == 1


def test_export_json_csv_and_pdf():
    # Export JSON
    json_res = client.post("/api/export/json")
    assert json_res.status_code == 200
    assert json_res.headers["content-type"].startswith("application/json")

    # Export CSV
    csv_res = client.post("/api/export/csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "req_id" in csv_res.text

    # Export PDF (preserves format and sequence order)
    pdf_res = client.post(
        "/api/export/pdf",
        json={"document_title": "Automated Test SRS Document"},
    )
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert "Automated_Test_SRS_Document_Updated_SRS.pdf" in pdf_res.headers["content-disposition"]
    assert pdf_res.content.startswith(b"%PDF")


def test_evolution_endpoints():
    proj_res = client.get("/api/evolution/projects")
    assert proj_res.status_code == 200
    assert isinstance(proj_res.json(), list)

    bench_res = client.get("/api/evolution/benchmarks")
    assert bench_res.status_code == 200
    assert isinstance(bench_res.json(), list)


def test_evaluation_metrics_endpoint():
    res = client.get("/api/evaluation/metrics")
    assert res.status_code == 200
    # May return summary or null if no run
    if res.json() is not None:
        data = res.json()
        assert "metrics" in data


def test_remote_laya_backend_via_env(monkeypatch):
    import json
    from unittest.mock import MagicMock, patch

    monkeypatch.setenv("LAYA_BASE_URL", "https://laya-mock.example.com")
    monkeypatch.setenv("LAYA_API_KEY", "test-laya-token")

    fake_resp = MagicMock()
    fake_resp.read.return_value = json.dumps({
        "answers": {"decision": {"noul": 0.87}},
        "usage": {"truncated": False},
    }).encode("utf-8")
    fake_resp.__enter__.return_value = fake_resp

    with patch("urllib.request.urlopen", return_value=fake_resp) as mock_urlopen:
        settings_res = client.get("/api/settings")
        assert settings_res.status_code == 200
        assert settings_res.json()["laya_available"] is True

        analyze_res = client.post(
            "/api/analyze",
            json={
                "requirement": {
                    "req_id": "REQ-LAYA-REMOTE-01",
                    "text": "The system shall quickly alert the user.",
                    "req_type": "Functional",
                },
                "options": {
                    "provider": "mock",
                    "judge": "laya",
                    "laya_threshold": 0.25,
                },
            },
        )
        assert analyze_res.status_code == 200
        data = analyze_res.json()
        assert data["status"] == "completed"
        assert "LAYA" in data["layer2_result"]["reasoning_summary"]
        assert mock_urlopen.called
        sent_req = mock_urlopen.call_args[0][0]
        assert sent_req.full_url == "https://laya-mock.example.com/v1/systemone"
        assert sent_req.get_header("Authorization") == "Bearer test-laya-token"
        assert sent_req.get_header("User-agent") == "SQAM-Quality-Lab/1.0"


def test_remote_laya_health_test_ssrf_and_retry(monkeypatch):
    import io
    import json
    import urllib.error
    from unittest.mock import MagicMock, patch

    monkeypatch.delenv("LAYA_BASE_URL", raising=False)
    monkeypatch.delenv("LAYA_API_URL", raising=False)

    # 1) SSRF guard rejects private / metadata IPs and non-HTTPS remote URLs
    for bad_url in [
        "http://169.254.169.254/latest/meta-data",
        "https://10.0.0.5:7860",
        "http://remote-laya.example.com",
    ]:
        bad_res = client.post("/api/settings/laya/test", json={"laya_base_url": bad_url})
        assert bad_res.status_code == 400

    # 2) Valid HTTPS remote endpoint health check succeeds
    health_resp = MagicMock()
    health_resp.status = 200
    health_resp.read.return_value = json.dumps({
        "status": "ok",
        "loaded": ["english"],
        "device": "cpu",
    }).encode("utf-8")
    health_resp.__enter__.return_value = health_resp

    with patch("urllib.request.urlopen", return_value=health_resp) as mock_health:
        test_res = client.post(
            "/api/settings/laya/test",
            json={
                "laya_base_url": "https://user-laya.hf.space",
                "laya_api_key": "secret-space-key",
            },
        )
        assert test_res.status_code == 200
        body = test_res.json()
        assert body["ok"] is True
        assert body["mode"] == "remote_custom"
        assert body["loaded"] == ["english"]
        assert body["url_masked"] == "https://user-laya.hf.space"
        sent_health_req = mock_health.call_args[0][0]
        assert sent_health_req.full_url == "https://user-laya.hf.space/health"

    # 3) Per-request override works on /api/analyze and retries transient 503 warm-up
    err_503 = urllib.error.HTTPError(
        url="https://user-laya.hf.space/v1/systemone",
        code=503,
        msg="Service Unavailable",
        hdrs=None,  # type: ignore
        fp=io.BytesIO(b"loading model"),
    )
    ok_resp = MagicMock()
    ok_resp.read.return_value = json.dumps({
        "answers": {"decision": {"noul": 0.91}},
        "usage": {"truncated": False},
    }).encode("utf-8")
    ok_resp.__enter__.return_value = ok_resp

    calls = {"count": 0}

    def fake_urlopen(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise err_503
        return ok_resp

    with patch("time.sleep", return_value=None):
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            res = client.post(
                "/api/analyze",
                json={
                    "requirement": {
                        "req_id": "REQ-LAYA-CUSTOM-01",
                        "text": "The system shall quickly respond to commands.",
                        "req_type": "Functional",
                    },
                    "options": {
                        "provider": "mock",
                        "judge": "laya",
                        "laya_threshold": 0.25,
                        "laya_base_url": "https://user-laya.hf.space",
                        "laya_api_key": "secret-space-key",
                    },
                },
            )
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "completed"
            assert "LAYA" in data["layer2_result"]["reasoning_summary"]
