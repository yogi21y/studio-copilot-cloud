"""Ticket 46: five failed sign-ins a minute per address, then 429."""
from __future__ import annotations

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.limits import LoginLimiter, client_ip, login_limiter

GOOD = {"name": "Limit Test", "password": "test-pass"}
BAD = {"name": "Limit Test", "password": "wrong"}


@pytest.fixture(autouse=True)
def clean_limiter():
    login_limiter.reset()
    yield
    login_limiter.reset()


def _post(client, body, ip):
    return client.post("/api/login", json=body, headers={"X-Forwarded-For": ip})


def test_sixth_failure_in_a_minute_gets_429_with_a_clear_message(client):
    for _ in range(5):
        assert _post(client, BAD, "203.0.113.7").status_code == 401
    r = _post(client, BAD, "203.0.113.7")
    assert r.status_code == 429
    assert "יותר מדי ניסיונות" in r.json()["detail"] and int(r.headers["Retry-After"]) >= 1


def test_blocked_address_is_blocked_even_with_the_right_password(client):
    for _ in range(5):
        _post(client, BAD, "203.0.113.8")
    assert _post(client, GOOD, "203.0.113.8").status_code == 429


def test_another_address_still_signs_in(client):
    for _ in range(6):
        _post(client, BAD, "203.0.113.9")
    assert _post(client, GOOD, "198.51.100.4").status_code == 200


def test_successful_sign_ins_do_not_count(client):
    for _ in range(8):
        assert _post(client, GOOD, "203.0.113.10").status_code == 200


def test_the_window_slides():
    now = [1000.0]
    limiter = LoginLimiter(clock=lambda: now[0])
    for _ in range(5):
        limiter.failed("1.2.3.4")
    with pytest.raises(HTTPException) as exc:
        limiter.check("1.2.3.4")
    assert exc.value.status_code == 429
    now[0] += 61  # a minute later the old failures no longer count
    limiter.check("1.2.3.4")


def _request(headers: dict, host: str = "10.0.0.1") -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": (host, 1234)})


def test_railway_caller_is_blocked_although_x_forwarded_for_changes(client):
    # Issue 35: in the cloud the last X-Forwarded-For entry changed on every request, so the count
    # never reached six. Railway's X-Real-IP stays the caller's address, and the limit now follows it.
    for i in range(5):
        r = client.post("/api/login", json=BAD, headers={"X-Real-IP": "203.0.113.20", "X-Forwarded-For": f"10.9.0.{i}"})
        assert r.status_code == 401
    r = client.post("/api/login", json=BAD, headers={"X-Real-IP": "203.0.113.20", "X-Forwarded-For": "10.9.0.99"})
    assert r.status_code == 429


def test_x_real_ip_wins_over_x_forwarded_for():
    assert client_ip(_request({"X-Real-IP": "203.0.113.21", "X-Forwarded-For": "6.6.6.6, 10.9.0.7"})) == "203.0.113.21"
    assert client_ip(_request({"X-Real-IP": "  "})) == "10.0.0.1"


def test_address_comes_from_the_proxy_entry_of_x_forwarded_for():
    # A caller may send its own X-Forwarded-For; the proxy appends the real address at the end.
    assert client_ip(_request({"X-Forwarded-For": "6.6.6.6, 203.0.113.50"})) == "203.0.113.50"
    assert client_ip(_request({"X-Forwarded-For": "203.0.113.51"})) == "203.0.113.51"
    assert client_ip(_request({})) == "10.0.0.1"
