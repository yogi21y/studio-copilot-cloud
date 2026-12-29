"""Ticket 48: the StoryLab morning digest and its delivery to Telegram (Telegram is faked: no network)."""
from __future__ import annotations

import tempfile
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from app import digest as digest_module
from app.db import Lead, Project, Run, init_db, make_engine
from app.digest import build_digest, send_digest

TODAY = date(2027, 1, 4)  # a Monday


@pytest.fixture
def db():
    tmp = Path(tempfile.mkdtemp(prefix="storylab-digest-"))
    engine = make_engine(f"sqlite:///{tmp / 'digest.db'}")
    init_db(bind=engine)
    with Session(engine) as s:
        s.query(Project).delete()  # a small, known set instead of the 679 seeded projects
        s.commit()
        yield s
    engine.dispose()


def _project(db, pid, client, shoot, due, status="מתוכנן", amount=5000):
    db.add(Project(project_id=pid, client=client, client_type="מסעדה", city="חיפה", source="אינסטגרם",
                   package="סרטון קצר לרשת", category="תוכן לרשתות", booked_date=date(2026, 12, 1),
                   shoot_date=shoot, delivery_due=due, amount=amount, status=status))


def _seed(db):
    _project(db, "P-1", "קפה הנמל (דמה)", TODAY, date(2027, 1, 9))
    _project(db, "P-2", "בית מאפה (דמה)", date(2027, 1, 1), date(2027, 1, 6))            # due in 2 days
    _project(db, "P-3", "סטודיו יוגה (דמה)", date(2026, 12, 20), date(2027, 1, 5), status="בוטל")  # cancelled: not listed
    _project(db, "P-4", "חברת הייטק (דמה)", date(2027, 1, 20), date(2027, 1, 30))          # far away: not listed
    db.add(Lead(contact_name="נועה (דמה)", business="משרד פרסום גלים (דמה)", phone="035551234", service="הפקת פרסומת",
                status="new", hot=True, follow_up_date=TODAY, created_at=datetime(2027, 1, 3, 9, 0)))
    db.add(Lead(contact_name="אורי (דמה)", service="צילומי מוצר", status="needs_a_look", hot=False,
                follow_up_date=date(2027, 1, 5), created_at=datetime(2027, 1, 3, 12, 0)))
    db.add(Run(model="claude-opus-5-5", status="ok", cost_usd=0.04, created_at=datetime(2027, 1, 3, 10, 0)))
    db.commit()


def test_digest_lists_what_the_day_needs(db):
    _seed(db)
    text = build_digest(db, today=TODAY)
    assert text.startswith("☀️ סטורילאב, בוקר טוב. יום שני, 4.1.2027")
    assert "צילומים היום (1):\n• קפה הנמל (דמה): סרטון קצר לרשת, חיפה" in text
    assert "6.1 · בית מאפה (דמה)" in text and "סטודיו יוגה" not in text and "חברת הייטק" not in text
    assert "לחזור היום (1):\n• נועה (דמה) · משרד פרסום גלים (דמה) (הפקת פרסומת · 035551234) 🔥" in text
    assert "פניות חדשות מאתמול (2):" in text and "אורי (דמה) (צילומי מוצר · בלי טלפון)" in text
    assert "פניות חמות שמחכות: 1" in text
    assert "1 ריצות של המודל, $0.04" in text


def test_quiet_day_says_none(db):
    text = build_digest(db, today=TODAY)
    assert "צילומים היום: אין" in text and "לחזור היום: אין" in text and "פניות חמות שמחכות: 0" in text


def test_long_lists_are_cut_on_a_phone(db):
    for i in range(9):
        _project(db, f"P-{i}", f"לקוח {i} (דמה)", TODAY, date(2027, 1, 20))
    db.commit()
    text = build_digest(db, today=TODAY)
    assert "צילומים היום (9):" in text and "• ועוד 3" in text


class _FakeTelegram:
    def __init__(self, status=200, body=None):
        self.calls, self.status, self.body = [], status, body or {"ok": True}

    def __call__(self, url, json=None, timeout=None):
        self.calls.append((url, json))
        return httpx.Response(self.status, json=self.body, request=httpx.Request("POST", url))


def _settings(monkeypatch, **values):
    monkeypatch.setattr(digest_module, "settings", replace(digest_module.settings, **values))


def test_sends_to_telegram_when_both_are_set(monkeypatch):
    fake = _FakeTelegram()
    monkeypatch.setattr(httpx, "post", fake)
    _settings(monkeypatch, telegram_bot_token="123:fake-token", telegram_chat_id="987", digest_webhook_url=None)
    assert send_digest("שלום") == "telegram"
    url, body = fake.calls[0]
    assert url == "https://api.telegram.org/bot123:fake-token/sendMessage"
    assert body["chat_id"] == "987" and body["text"] == "שלום"


def test_telegram_error_does_not_show_the_token(monkeypatch):
    monkeypatch.setattr(httpx, "post", _FakeTelegram(401, {"ok": False, "description": "Unauthorized"}))
    _settings(monkeypatch, telegram_bot_token="123:secret-token", telegram_chat_id="987")
    with pytest.raises(RuntimeError) as exc:
        send_digest("שלום")
    assert "Unauthorized" in str(exc.value) and "secret-token" not in str(exc.value)


def test_nothing_set_means_printed_only(monkeypatch):
    fake = _FakeTelegram()
    monkeypatch.setattr(httpx, "post", fake)
    _settings(monkeypatch, telegram_bot_token=None, telegram_chat_id=None, digest_webhook_url=None)
    assert send_digest("שלום") is None and fake.calls == []


def test_token_without_chat_id_is_not_enough(monkeypatch):
    fake = _FakeTelegram()
    monkeypatch.setattr(httpx, "post", fake)
    _settings(monkeypatch, telegram_bot_token="123:fake-token", telegram_chat_id=None, digest_webhook_url=None)
    assert send_digest("שלום") is None and fake.calls == []
