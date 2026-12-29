"""Ticket 49: the admin page shows spend today against the cap, messages this week and failed runs,
and only after sign-in."""
from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from app.db import Run, utcnow
from app.main import app


def test_admin_needs_sign_in():
    with TestClient(app) as anon:  # a fresh client: no cookie
        r = anon.get("/admin", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/"
        assert anon.get("/api/admin").status_code == 401


def test_admin_shows_spend_messages_and_failed_runs(client, db, logged_in):
    db.add(Run(model="claude-opus-5-5", status="ok", cost_usd=0.75, created_at=utcnow()))
    db.add(Run(model="claude-opus-5-5", status="error", cost_usd=0.0, error="Anthropic overloaded <test>",
               created_at=utcnow()))
    db.add(Run(model="claude-opus-5-5", status="refusal", cost_usd=0.0, created_at=utcnow() - timedelta(days=10)))
    db.commit()
    try:
        stats = client.get("/api/admin").json()
        assert stats["spend_today_usd"] >= 0.75 and stats["daily_cap_usd"] > 0
        assert stats["failed_week"] >= 1
        assert any(f["error"] == "Anthropic overloaded <test>" for f in stats["failed_runs"])
        assert all(f["status"] != "refusal" or "test" not in f["error"] for f in stats["failed_runs"])  # 10 days old: out

        r = client.get("/admin")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        html = r.text
        assert '<html lang="he" dir="rtl">' in html and "מסך ניהול" in html and "שלום, Dana" in html
        assert "הוצאה היום" in html and "הודעות השבוע" in html and "ריצות שנכשלו השבוע" in html
        assert "Anthropic overloaded &lt;test&gt;" in html  # escaped, not raw HTML
        assert "שגיאה" in html
    finally:
        db.query(Run).filter(Run.model == "claude-opus-5-5", Run.cost_usd.in_([0.75, 0.0])).delete()
        db.commit()
