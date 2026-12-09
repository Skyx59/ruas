import logging

from fastapi.testclient import TestClient

from src.main import create_app


def test_health_reports_ok_only(app):
    response = app.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_missing_configuration_is_logged_at_startup(settings, caplog):
    with caplog.at_level(logging.WARNING, logger="ruas.integration"), TestClient(create_app(settings)):
        pass
    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "LUMISEAL_BASE_URL is empty" in messages
    assert "LUMISEAL_API_KEY is empty" in messages
    assert "RUAS_INTEGRATION_API_KEY is empty" in messages


def test_openapi_lists_the_integration_endpoints(app):
    paths = set(app.get("/api/openapi.json").json()["paths"])
    assert paths == {"/api/health", "/api/certifications/sessions", "/api/certifications/sessions/{session_id}",
                     "/api/certifications/sessions/{session_id}/messages", "/api/certifications/sessions/{session_id}/finish"}
