"""Milestone 7 hardening: security headers, request ids + access log, rate limits, health
probes, production settings, and the OpenAI-compatible provider (mocked HTTP, no network)."""

import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import main
from app.core.config import Settings
from app.core.ratelimit import RateLimitedError, RateLimiter
from app.llm.base import ChatMessage, LLMProviderError
from app.llm.openai_compat import OpenAICompatibleProvider
from app.modules.identity.models import Role
from tests.conftest import PASSWORD, make_user

API = "/api/v1"


# ------------------------------------------------------------- headers / ids
def test_security_headers_on_api_responses(client, staff_headers):
    resp = client.get(f"{API}/patients", headers=staff_headers)
    h = resp.headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"
    assert h["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert h["cache-control"] == "no-store"
    assert "strict-transport-security" not in h  # only when served over HTTPS (setting)


def test_docs_page_keeps_working_without_the_strict_csp(client):
    resp = client.get("/docs")
    assert resp.status_code == 200 and "content-security-policy" not in resp.headers


def test_request_id_is_echoed_or_generated(client):
    assert (
        client.get("/health/live", headers={"X-Request-ID": "abc-123"}).headers["x-request-id"]
        == "abc-123"
    )
    generated = client.get("/health/live", headers={"X-Request-ID": "bad id\nwith newline"})
    assert len(generated.headers["x-request-id"]) == 32  # replaced, not reflected


def test_access_log_uses_route_template_not_raw_path(client, staff_headers):
    records: list[logging.LogRecord] = []

    class Collect(logging.Handler):
        def emit(self, record):
            records.append(record)

    handler = Collect()
    logging.getLogger("medops.http").addHandler(handler)
    try:
        client.get(f"{API}/patients?q=Secret+Name", headers=staff_headers)
        client.get(f"{API}/patients/00000000-0000-0000-0000-000000000000", headers=staff_headers)
    finally:
        logging.getLogger("medops.http").removeHandler(handler)
    routes = [(r.route, r.status) for r in records]
    assert routes == [(f"{API}/patients", 200), (f"{API}/patients/{{patient_id}}", 404)]
    assert all("Secret" not in json.dumps(r.__dict__, default=str) for r in records)


# ----------------------------------------------------------------- health
def test_liveness_and_readiness(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    ready = client.get("/health/ready")
    assert ready.status_code == 200, ready.text
    body = ready.json()
    assert body["status"] == "ok" and body["schema_revision"] == body["expected"]


def test_readiness_fails_when_schema_is_behind(client, monkeypatch):
    monkeypatch.setattr(main, "expected_revision", lambda: "f00000000000")
    resp = client.get("/health/ready")
    assert resp.status_code == 503 and resp.json()["status"] == "schema not at expected revision"


# ------------------------------------------------------------- rate limits
def test_login_is_rate_limited_per_email(client, db):
    make_user(db, "victim@test.example", Role.STAFF)
    body = {"email": "victim@test.example", "password": "wrong-password"}
    statuses = [client.post(f"{API}/auth/login", json=body).status_code for _ in range(10)]
    assert statuses == [401] * 10
    blocked = client.post(f"{API}/auth/login", json=body)
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) >= 1
    # Even the right password is refused while blocked: no oracle for the attacker.
    good = {"email": "VICTIM@test.example", "password": PASSWORD}
    assert client.post(f"{API}/auth/login", json=good).status_code == 429
    # Another account is unaffected.
    make_user(db, "other@test.example", Role.STAFF)
    other = {"email": "other@test.example", "password": PASSWORD}
    assert client.post(f"{API}/auth/login", json=other).status_code == 200


def test_ai_endpoints_are_rate_limited_per_user(client, staff_headers, admin_headers):
    ask = {"question": "What are the clinic opening hours?"}
    for _ in range(30):
        assert (
            client.post(f"{API}/assistant/ask", headers=staff_headers, json=ask).status_code == 200
        )
    limited = client.post(f"{API}/agents/chat", headers=staff_headers, json={"message": "hi"})
    assert limited.status_code == 429  # one budget across AI endpoints
    assert client.post(f"{API}/assistant/ask", headers=admin_headers, json=ask).status_code == 200


def test_sliding_window_limiter():
    now = [0.0]
    lim = RateLimiter(limit=2, window_seconds=10, clock=lambda: now[0])
    lim.hit("k")
    now[0] = 4
    lim.hit("k")
    with pytest.raises(RateLimitedError) as exc:
        lim.hit("k")
    assert exc.value.retry_after == 6  # the first hit leaves the window at t=10
    now[0] = 10
    lim.hit("k")  # first hit expired
    now[0] = 100
    lim.hit("other")  # triggers a sweep of idle keys
    assert set(lim._hits) == {"other"}


# --------------------------------------------------------------- settings
def test_remote_model_server_must_use_https():
    with pytest.raises(ValidationError, match="https"):
        Settings(llm_provider="openai", llm_base_url="http://models.example.com/v1")
    Settings(llm_provider="openai", llm_base_url="https://models.example.com/v1")
    Settings(llm_provider="ollama", llm_base_url="http://host.docker.internal:11434")


def test_production_requires_a_real_jwt_secret():
    for weak in ("", "short", "dev-only-insecure-secret-change-me"):
        with pytest.raises(ValidationError, match="JWT_SECRET"):
            Settings(environment="production", jwt_secret=weak)


def test_production_hides_interactive_docs(monkeypatch):
    prod = Settings(environment="production", jwt_secret="x" * 40)
    monkeypatch.setattr(main, "get_settings", lambda: prod)
    with TestClient(main.create_app()) as c:
        assert c.get("/docs").status_code == 404
        assert c.get("/openapi.json").status_code == 404
        assert c.get("/health/live").status_code == 200


# --------------------------------------------- OpenAI-compatible provider
def _provider(handler) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        "https://models.example.com/v1/",
        "chat-model",
        "embed-model",
        timeout=5,
        api_key="sk-test-not-real",
        transport=httpx.MockTransport(handler),
    )


def test_openai_compatible_chat_json_and_embeddings():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = json.loads(request.content)
        if request.url.path.endswith("/embeddings"):
            return httpx.Response(
                200,
                json={"data": [{"index": 1, "embedding": [2.0]}, {"index": 0, "embedding": [1.0]}]},
            )
        content = '{"doc_type": "referral"}' if "response_format" in body else "hello"
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    llm = _provider(handler)
    assert llm.complete([ChatMessage("user", "hi")]) == "hello"
    schema = {"title": "DocTypeChoice", "type": "object"}
    assert llm.complete_json([ChatMessage("user", "x")], schema) == {"doc_type": "referral"}
    assert llm.embed(["a", "b"]) == [[1.0], [2.0]]  # re-ordered by index

    assert str(seen[0].url) == "https://models.example.com/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer sk-test-not-real"
    fmt = json.loads(seen[1].content)["response_format"]
    assert fmt == {
        "type": "json_schema",
        "json_schema": {"name": "DocTypeChoice", "schema": schema},
    }
    assert llm.chat_model_id == "openai-compatible:chat-model"


def test_openai_compatible_errors_never_leak_the_key():
    llm = _provider(lambda request: httpx.Response(401, json={"error": "bad key sk-test-not-real"}))
    with pytest.raises(LLMProviderError) as exc:
        llm.complete([ChatMessage("user", "hi")])
    assert "401" in str(exc.value) and "sk-test" not in str(exc.value)
    bad_json = _provider(
        lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]})
    )
    with pytest.raises(LLMProviderError, match="invalid JSON"):
        bad_json.complete_json([ChatMessage("user", "x")], {"title": "T"})
