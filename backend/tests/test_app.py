import pytest
from fastapi.testclient import TestClient

from silsila import agent
from silsila.app import app

web = TestClient(app)


@pytest.fixture(autouse=True)
def no_models(monkeypatch):
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "BEDROCK_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert agent.brains() == []


def post(path, **body):
    answer = web.post(f"/api/try{path}", json=body)
    assert answer.status_code < 300, answer.text
    return answer.json()


def test_a_whole_evening_using_only_the_suggested_replies():
    view = post("")
    base, dropped = f"/{view['id']}", False
    for _ in range(60):
        if view["busy"]:
            view = post(f"{base}/step")
        elif not dropped and view["can_drop"]:
            view, dropped = post(f"{base}/drop", who=view["can_drop"][0]), True
        elif view["replies"] and not (view["chains"] and view["chains"][0]["finished"]):
            view = post(f"{base}/say", text=view["replies"][0])
        else:
            break
    chain = view["chains"][0]
    assert chain["finished"] and chain["people"][-1] == "child"
    kinds = [e["kind"] for e in view["events"]]
    assert {"snapped", "repaired", "why", "finished"} <= set(kinds)
    assert web.get(f"/api/try{base}").json() == view


def test_bad_requests_are_explained():
    base = f"/api/try/{post('')['id']}"
    assert web.post(f"{base}/say", json={"text": ""}).status_code == 422
    assert web.post(f"{base}/say", json={"text": "x" * 301}).status_code == 422
    assert web.post(f"{base}/drop", json={"who": "nobody"}).status_code == 409
    assert web.get("/api/try/unknown").status_code == 404
