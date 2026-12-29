"""Ticket 42: projects_query, checked against a direct sum over data/projects.csv."""
from __future__ import annotations

import csv
from collections import defaultdict

import pytest

from app.config import ROOT
from app.tools.projects import data_range, distinct_values, projects_query

with (ROOT / "data" / "projects.csv").open(encoding="utf-8") as _f:
    ROWS = list(csv.DictReader(_f))


def _expected(pred) -> tuple[int, int]:
    picked = [r for r in ROWS if pred(r)]
    return sum(int(r["amount"]) for r in picked), len(picked)


@pytest.fixture
def seeded_db(client, db):  # the client fixture starts the app, which seeds the test database
    return db


def test_total_excludes_cancelled(seeded_db):
    revenue, count = _expected(lambda r: r["status"] != "בוטל")
    out = projects_query(seeded_db, metric="revenue")
    assert out["value"] == revenue and out["projects"] == count


def test_completed_revenue_in_2026(seeded_db):
    revenue, count = _expected(lambda r: r["status"] == "הושלם" and r["shoot_date"].startswith("2026"))
    out = projects_query(seeded_db, metric="revenue", status="הושלם", date_from="2026-01-01", date_to="2026-12-31")
    assert (out["value"], out["projects"]) == (revenue, count)


def test_best_category_ranking(seeded_db):
    by_cat = defaultdict(int)
    for r in ROWS:
        if r["status"] == "הושלם" and r["shoot_date"].startswith("2026"):
            by_cat[r["category"]] += int(r["amount"])
    out = projects_query(seeded_db, metric="revenue", group_by="category", status="הושלם",
                         date_from="2026-01-01", date_to="2026-12-31")
    assert out["rows"][0]["key"] == max(by_cat, key=by_cat.get)
    assert {r["key"]: r["value"] for r in out["rows"]} == by_cat


def test_quarter_buckets(seeded_db):
    out = projects_query(seeded_db, metric="projects", group_by="quarter", date_from="2026-01-01",
                         date_to="2026-12-31")
    assert [r["key"] for r in out["rows"]] == ["2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"]
    q3 = _expected(lambda r: r["status"] != "בוטל" and "2026-07-01" <= r["shoot_date"] <= "2026-09-30")[1]
    assert out["rows"][2]["value"] == q3


def test_source_filter_and_grouping(seeded_db):
    revenue, _ = _expected(lambda r: r["status"] != "בוטל" and r["source"] == "משרד פרסום")
    out = projects_query(seeded_db, metric="revenue", group_by="source")
    assert {r["key"]: r["value"] for r in out["rows"]}["משרד פרסום"] == revenue
    assert projects_query(seeded_db, metric="revenue", source="משרד")["value"] == revenue


def test_avg_project_keeps_the_fraction(seeded_db):
    out = projects_query(seeded_db, metric="avg_project", status="הושלם")
    revenue, count = _expected(lambda r: r["status"] == "הושלם")
    assert out["value"] == round(revenue / count, 2)


def test_scheduled_projects_by_delivery_date(seeded_db):
    out = projects_query(seeded_db, metric="projects", status="מתוכנן", date_field="delivery",
                         date_from="2027-01-01", date_to="2027-01-31")
    expected = _expected(lambda r: r["status"] == "מתוכנן" and r["delivery_due"].startswith("2027-01"))[1]
    assert out["value"] == expected


def test_bad_input_returns_an_error_not_an_exception(seeded_db):
    assert "error" in projects_query(seeded_db, metric="profit")
    assert "error" in projects_query(seeded_db, group_by="weekday")
    assert "error" in projects_query(seeded_db, date_from="31/12/2026")
    assert "error" in projects_query(seeded_db, status="פתוח")


def test_helpers_for_the_prompt(seeded_db):
    first, last = data_range(seeded_db)
    assert str(first) == ROWS[0]["shoot_date"] and str(last) == ROWS[-1]["shoot_date"]
    assert "חיפה" in distinct_values(seeded_db, "city")
