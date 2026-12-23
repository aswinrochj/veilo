import pytest
from fastapi.testclient import TestClient

from veilo import synthetic
from veilo.api.limits import MAX_BODY_BYTES, RateLimit
from veilo.api.main import create_app


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(requests_per_minute=10_000))


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_scan(client, rng):
    value = synthetic.aadhaar(rng)
    reply = client.post("/scan", json={"text": f"hello\naadhaar {value}\npan x"})
    assert reply.status_code == 200
    (finding,) = reply.json()["findings"]
    assert (finding["entity"], finding["line"], finding["column"]) == ("IN_AADHAAR", 2, 9)
    assert finding["level"] == "error"
    assert value not in reply.text


def test_scan_threshold_and_suppression(client, rng):
    pan = synthetic.pan(rng)
    assert client.post("/scan", json={"text": pan, "threshold": 0.6}).json()["findings"] == []
    reply = client.post("/scan", json={"text": f"pan {pan} # veilo: ignore"}).json()
    assert reply == {"findings": [], "suppressed": 1}


def test_redact_modes(client, rng, monkeypatch):
    pan = synthetic.pan(rng)
    reply = client.post("/redact", json={"text": f"pan {pan}"}).json()
    assert reply == {"text": f"pan ******{pan[-4:]}", "replaced": 1}
    monkeypatch.delenv("VEILO_SALT", raising=False)
    assert client.post("/redact", json={"text": pan, "mode": "hash"}).status_code == 503
    monkeypatch.setenv("VEILO_SALT", "s")
    text = client.post("/redact", json={"text": pan, "mode": "hash"}).json()["text"]
    assert text.startswith("veilo_h:")


def test_invalid_requests_do_not_echo_the_input(client, rng):
    value = synthetic.aadhaar(rng)
    for body in ({"txt": value}, {"text": [value]}, {"text": "x", "threshold": value}):
        reply = client.post("/scan", json=body)
        assert reply.status_code == 422
        assert value not in reply.text


def test_body_limit(client):
    assert client.post("/scan", content=b"x" * (MAX_BODY_BYTES + 1)).status_code == 413

    def chunks():  # sent without a Content-Length header
        for _ in range(20):
            yield b"x" * 100_000

    assert client.post("/scan", content=chunks()).status_code == 413
    fits = '{"text": "' + "x" * (MAX_BODY_BYTES - 12) + '"}'
    json_type = {"Content-Type": "application/json"}
    assert client.post("/scan", content=fits, headers=json_type).status_code == 200


def test_rate_limit_over_http():
    client = TestClient(create_app(requests_per_minute=2))
    codes = [client.post("/scan", json={"text": "x"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert client.get("/health").status_code == 200


def test_rate_limit_is_per_client_and_resets():
    now = [0.0]
    limit = RateLimit(app=None, per_minute=1, clock=lambda: now[0])
    assert limit.allow("a") and not limit.allow("a")
    assert limit.allow("b")
    now[0] = 61.0
    assert limit.allow("a")
