"""Ticket 44: log_lead, one test per rule in spec.md."""
from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Lead, init_db, make_engine
from app.tools.leads import log_lead, next_work_day, normalize_phone, parse_budget, recent_leads

TUESDAY = date(2026, 12, 29)
THURSDAY = date(2026, 12, 31)


@pytest.fixture
def db():
    """A fresh, seeded database for each test, so leads from one test do not reach another."""
    tmp = Path(tempfile.mkdtemp(prefix="storylab-leads-"))
    engine = make_engine(f"sqlite:///{tmp / 'leads.db'}")
    init_db(bind=engine)
    with Session(engine) as s:
        yield s
    engine.dispose()


def _count(db) -> int:
    return db.scalar(select(func.count()).select_from(Lead))


def test_clear_lead_is_new_with_next_work_day(db):
    out = log_lead(db, contact_name="מיכל (דמה)", business="קפה הנמל (דמה)", phone="054-123 4567",
                   service="סרטון קצר", budget="2,000 ₪", source="וואטסאפ", source_ref="img_1", today=TUESDAY)
    assert out["created"] and out["status"] == "new" and out["hot"] is False
    assert out["phone"] == "0541234567" and out["budget"] == 2000
    assert out["service"] == "סרטון קצר לרשת"  # matched to the package name
    assert out["follow_up_date"] == "2026-12-30"


def test_same_image_twice_is_one_row(db):
    log_lead(db, contact_name="דנה (דמה)", phone="0521111111", source_ref="img_same", today=TUESDAY)
    again = log_lead(db, contact_name="דנה (דמה)", phone="0521111111", source_ref="img_same", today=TUESDAY)
    assert again["created"] is False and again["reason"] == "duplicate"
    assert _count(db) == 1


def test_same_phone_from_another_screenshot_is_one_row(db):
    log_lead(db, contact_name="רון (דמה)", phone="+972 52 222 2222", source_ref="img_a", today=TUESDAY)
    again = log_lead(db, contact_name="רון (דמה)", phone="052-2222222", source_ref="img_b", today=TUESDAY)
    assert again["created"] is False and _count(db) == 1


def test_unreadable_phone_is_not_guessed(db):
    out = log_lead(db, contact_name="אורי (דמה)", phone="054-12", source_ref="img_cut", today=TUESDAY)
    assert out["created"] and out["status"] == "needs_a_look" and out["phone"] is None
    assert "unreadable" in out["notes"]


def test_missing_phone_needs_a_look(db):
    out = log_lead(db, business="סטודיו יוגה (דמה)", today=TUESDAY)
    assert out["status"] == "needs_a_look" and out["phone"] is None


def test_big_budget_is_hot_today(db):
    out = log_lead(db, contact_name="שירן (דמה)", phone="0533333333", budget="25 אלף", today=TUESDAY)
    assert out["hot"] is True and out["budget"] == 25000 and out["follow_up_date"] == "2026-12-29"


def test_campaign_is_hot(db):
    out = log_lead(db, contact_name="עמית (דמה)", phone="0544444444", service="קמפיין", budget="5000",
                   today=TUESDAY)
    assert out["hot"] is True and out["service"] == "קמפיין פרסום גדול"


def test_agency_is_hot(db):
    out = log_lead(db, contact_name="נועה (דמה)", phone="0555555555", source="משרד פרסום", today=TUESDAY)
    assert out["hot"] is True and out["follow_up_date"] == "2026-12-29"


def test_just_under_the_budget_line_is_not_hot(db):
    out = log_lead(db, contact_name="טל (דמה)", phone="0566666666", budget=19999, today=TUESDAY)
    assert out["hot"] is False


def test_thursday_lead_waits_for_sunday(db):
    out = log_lead(db, contact_name="גיל (דמה)", phone="0577777777", today=THURSDAY)
    assert out["follow_up_date"] == "2027-01-03"


def test_recent_leads_newest_first(db):
    log_lead(db, contact_name="ראשונה (דמה)", phone="0581111111", today=TUESDAY)
    log_lead(db, contact_name="שנייה (דמה)", phone="0582222222", today=TUESDAY)
    assert [r["contact_name"] for r in recent_leads(db)][:2] == ["שנייה (דמה)", "ראשונה (דמה)"]


def test_helpers():
    assert normalize_phone("04-8123456") == "048123456"
    assert normalize_phone("לא ברור") is None
    assert parse_budget("30K") == 30000 and parse_budget("לא יודע") is None
    assert next_work_day(date(2027, 1, 1)) == date(2027, 1, 3)  # Friday -> Sunday


def test_leads_endpoint_needs_login():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as fresh:  # a client with no login cookie
        assert fresh.get("/api/leads").status_code == 401


def test_leads_endpoint_returns_a_list(client, logged_in):
    r = client.get("/api/leads")
    assert r.status_code == 200 and isinstance(r.json(), list)
