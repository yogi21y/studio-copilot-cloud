"""Ticket 41: schema 2 with StoryLab's tables, seeded from data/ at start."""
from __future__ import annotations

import csv
import tempfile
from pathlib import Path

import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import ROOT
from app.db import Lead, Package, Project, SchemaVersion, init_db, make_engine


def _csv_rows(name: str) -> int:
    with (ROOT / "data" / name).open(encoding="utf-8") as f:
        return sum(1 for _ in csv.DictReader(f))


@pytest.fixture
def fresh_engine():
    tmp = Path(tempfile.mkdtemp(prefix="storylab-seed-"))
    engine = make_engine(f"sqlite:///{tmp / 'seed.db'}")
    yield engine
    engine.dispose()


def test_seed_counts_match_the_files(fresh_engine):
    report = init_db(bind=fresh_engine)
    assert report["schema_version"] == 3
    assert set(report) == {"schema_version", "packages_seeded", "projects_seeded"}
    assert report["packages_seeded"] == _csv_rows("packages.csv") == 8
    assert report["projects_seeded"] == _csv_rows("projects.csv")
    with Session(fresh_engine) as db:
        assert db.scalar(select(func.count()).select_from(Project)) == report["projects_seeded"]
        assert db.scalar(select(func.count()).select_from(Package)) == 8


def test_second_start_seeds_nothing(fresh_engine):
    init_db(bind=fresh_engine)
    again = init_db(bind=fresh_engine)
    assert again["packages_seeded"] == 0 and again["projects_seeded"] == 0
    with Session(fresh_engine) as db:
        assert db.scalar(select(func.count()).select_from(Package)) == 8
        assert db.get(SchemaVersion, 3) is not None


def test_seeded_values_are_typed(fresh_engine):
    init_db(bind=fresh_engine)
    with Session(fresh_engine) as db:
        commercial = db.scalar(select(Package).where(Package.code == "commercial"))
        assert commercial.price == 28000 and commercial.name == "הפקת פרסומת"
        first = db.scalar(select(Project).order_by(Project.shoot_date))
        assert first.shoot_date.year == 2025 and isinstance(first.amount, int)


def test_one_lead_per_image(fresh_engine):
    init_db(bind=fresh_engine)
    with Session(fresh_engine) as db:
        db.add(Lead(contact_name="דנה (דמה)", source_ref="img_abc123"))
        db.commit()
        db.add(Lead(contact_name="דנה (דמה)", source_ref="img_abc123"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_old_template_tables_are_dropped(fresh_engine):
    """Ticket 56: a database from before version 3 loses the template's tables at the next start."""
    with fresh_engine.begin() as conn:
        for name in ("invoices", "sales", "suppliers"):
            conn.execute(text(f"CREATE TABLE {name} (id INTEGER PRIMARY KEY)"))
    init_db(bind=fresh_engine)
    tables = set(inspect(fresh_engine).get_table_names())
    assert not tables & {"invoices", "sales", "suppliers"}
    assert {"projects", "packages", "leads", "runs"} <= tables
