from fastapi.testclient import TestClient

import api

client = TestClient(api.app)


def test_root_and_health():
    assert client.get("/").json() == {"message": "AI Code Review API Running"}
    assert client.get("/health").json() == {"status": "healthy"}


def test_review_returns_the_reviewers_text(monkeypatch):
    monkeypatch.setattr(api, "review_code", lambda code: f"reviewed {len(code)} chars")
    response = client.post("/review", json={"code": "print(1)"})
    assert response.status_code == 200
    assert response.json() == {"review": "reviewed 8 chars"}


def test_review_rejects_missing_code_field():
    assert client.post("/review", json={}).status_code == 422


def test_review_returns_502_when_gemini_fails(monkeypatch):
    def boom(code):
        raise RuntimeError("quota exceeded")

    monkeypatch.setattr(api, "review_code", boom)
    response = client.post("/review", json={"code": "print(1)"})
    assert response.status_code == 502
    assert "quota exceeded" in response.json()["detail"]


def test_rules_endpoint_reports_findings():
    response = client.post("/rules", json={"code": "import subprocess\nsubprocess.run('ls', shell=True)\n"})
    body = response.json()
    assert response.status_code == 200
    assert body["rules_checked"] >= 15
    assert body["by_severity"]["high"] >= 1
    assert any(f["rule_id"] == "CS004" for f in body["findings"])


def test_rules_endpoint_clean_code():
    response = client.post("/rules", json={"code": 'def f():\n    """Doc."""\n    return 1\n'})
    assert response.json()["total_findings"] == 0
