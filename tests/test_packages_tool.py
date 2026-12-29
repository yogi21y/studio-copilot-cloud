"""Ticket 43: lookup_package finds packages in Hebrew and English, and never invents one."""
from __future__ import annotations

import pytest

from app.tools.packages import lookup_package, package_names


@pytest.fixture
def seeded_db(client, db):  # the client fixture starts the app, which seeds the test database
    return db


def _codes(out: dict) -> set[str]:
    return {m["code"] for m in out.get("matches", [])}


def test_exact_hebrew_name(seeded_db):
    out = lookup_package(seeded_db, query="הפקת פרסומת")
    assert out["found"] and _codes(out) == {"commercial"}
    assert out["matches"][0]["price"] == 28000 and out["matches"][0]["currency"] == "ILS"


def test_partial_hebrew_with_prefix(seeded_db):
    out = lookup_package(seeded_db, query="כמה עולה לצלם כנס?")
    assert _codes(out) == {"event_coverage"}


def test_plural_matches_singular(seeded_db):
    assert _codes(lookup_package(seeded_db, query="תמונות של המוצרים שלי")) == {"product_stills"}


def test_english_name(seeded_db):
    assert _codes(lookup_package(seeded_db, query="product photos")) == {"product_stills"}
    assert _codes(lookup_package(seeded_db, query="Retainer")) == {"retainer"}


def test_category_returns_all_its_packages(seeded_db):
    out = lookup_package(seeded_db, query="וידאו")
    assert len(out["matches"]) >= 1 and all(m["category"] == "וידאו" for m in out["matches"])


def test_campaign_price_is_a_floor(seeded_db):
    out = lookup_package(seeded_db, query="קמפיין")
    assert out["matches"][0]["price_note"] == "החל מ-"


def test_monthly_unit_and_includes_list(seeded_db):
    m = lookup_package(seeded_db, query="ריטיינר")["matches"][0]
    assert m["unit"] == "חודש" and len(m["includes"]) >= 2


def test_unknown_package_has_no_price(seeded_db):
    out = lookup_package(seeded_db, query="צילומי חתונה")
    assert out["found"] is False
    assert "matches" not in out and "price" not in str(out.get("packages"))
    assert len(out["packages"]) == 8


def test_empty_query_lists_everything(seeded_db):
    out = lookup_package(seeded_db, query="")
    assert len(out["matches"]) == 8
    assert package_names(seeded_db)[0] == "סרטון קצר לרשת"  # cheapest first
