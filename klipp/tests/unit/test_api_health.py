from fastapi.testclient import TestClient

from api.main import create_app


def test_healthz_and_metrics(settings):
    client = TestClient(create_app(settings))
    assert client.get("/healthz").json() == {"status": "ok"}
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "klipp_jobs_created_total" in r.text
