"""Ticket 40: the mock data generator for StoryLab."""
from __future__ import annotations

import importlib.util
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("generate_data", ROOT / "scripts" / "generate_data.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)

SPEC_PRICES = {"תוכן לרשתות, ריטיינר חודשי": 4500, "סרטון קצר לרשת": 1800, "צילומי מוצר": 2500,
               "צילומי תדמית לצוות": 3200, "סרטון תדמית לעסק": 9500, "צילום כנס או אירוע חברה": 6000,
               "הפקת פרסומת": 28000, "קמפיין פרסום גדול": 75000}


def test_same_seed_same_data():
    assert gen.build() == gen.build()


def test_committed_files_match_the_script():
    """data/ was made by the script and not edited by hand."""
    assert gen.main(["--check"]) == 0


def test_eight_packages_with_the_spec_prices():
    packages, _ = gen.build()
    assert {p["name"]: p["price"] for p in packages} == SPEC_PRICES


def test_project_count_and_range():
    _, projects = gen.build()
    assert 600 <= len(projects) <= 800
    assert projects[0]["shoot_date"] >= "2025-01-01"
    assert projects[-1]["shoot_date"] <= "2027-02-28"
    assert len({p["project_id"] for p in projects}) == len(projects)


def test_status_matches_the_date():
    _, projects = gen.build()
    for p in projects:
        shoot = date.fromisoformat(p["shoot_date"])
        if p["status"] == "הושלם":
            assert shoot < gen.DATA_AS_OF, p
        if p["status"] == "מתוכנן":
            assert shoot >= gen.DATA_AS_OF, p
    assert any(p["status"] == "מתוכנן" for p in projects)  # the digest needs shoots ahead


def test_dates_in_order_and_no_saturday():
    _, projects = gen.build()
    for p in projects:
        booked, shoot, due = (date.fromisoformat(p[k]) for k in ("booked_date", "shoot_date", "delivery_due"))
        assert booked < shoot < due, p
        assert shoot.weekday() != 5, p  # no shoots on Saturday


def test_busy_seasons_beat_august():
    _, projects = gen.build()
    per_month = Counter(p["shoot_date"][5:7] for p in projects)
    assert min(per_month["03"], per_month["09"], per_month["11"], per_month["12"]) > per_month["08"]


def test_all_clients_are_marked_mock():
    _, projects = gen.build()
    assert all(p["client"].endswith("(דמה)") for p in projects)


def test_campaigns_are_rare_and_short_videos_common():
    _, projects = gen.build()
    counts = Counter(p["package"] for p in projects)
    assert counts["קמפיין פרסום גדול"] < counts["הפקת פרסומת"] < counts["סרטון קצר לרשת"]
