"""log_lead: a new enquiry from a WhatsApp or LinkedIn screenshot, or typed details (ticket 44).

Rules from spec.md, enforced here and not in the prompt:
- one enquiry is one row: the same image twice, or a phone that already has a lead, logs nothing new;
- a phone number that cannot be read is never guessed: the row is saved without it, as "needs_a_look";
- a hot lead (budget of 20,000 ILS or more, a commercial or campaign, or an advertising agency) is
  flagged for the owner and gets today as its follow-up date; any other lead gets the next work day.
  Nothing is ever sent to the client.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import Lead
from .packages import lookup_package

HOT_BUDGET = 20000  # ILS, spec.md
HOT_PACKAGES = {"commercial", "campaign"}
AGENCY_WORDS = ("משרד פרסום", "סוכנות", "agency")
WEEKEND = {4, 5}  # Friday and Saturday: no work day in Israel
_NUM = re.compile(r"\d[\d,\.]*")


def today_local() -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()


def next_work_day(day: date) -> date:
    nxt = day + timedelta(days=1)
    while nxt.weekday() in WEEKEND:
        nxt += timedelta(days=1)
    return nxt


def normalize_phone(text: str | None) -> str | None:
    """'054-123 4567' -> '0541234567'; '+972 54 123 4567' -> '0541234567'; '054-12…' -> None."""
    if not text:
        return None
    digits = re.sub(r"\D", "", str(text))
    if digits.startswith("972"):
        digits = "0" + digits[3:]
    if digits.startswith("0") and len(digits) in (9, 10):
        return digits
    return None


def parse_budget(text: str | int | float | None) -> int | None:
    """'₪25,000' -> 25000; '25 אלף' -> 25000; '30K' -> 30000; 'לא יודע' -> None."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return int(text) if text > 0 else None
    s = str(text).lower().replace("₪", "").replace("ש\"ח", "").replace("שח", "")
    m = _NUM.search(s)
    if not m:
        return None
    try:
        value = float(m.group(0).replace(",", ""))
    except ValueError:
        return None
    if "אלף" in s or re.search(r"\d\s*k\b", s):
        value *= 1000
    return int(value) if value > 0 else None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def log_lead(db: Session, *, contact_name: str | None = None, business: str | None = None,
             phone: str | None = None, service: str | None = None, wanted_date: str | None = None,
             budget=None, source: str | None = None, source_ref: str | None = None,
             notes: str | None = None, logged_by: int | None = None, today: date | None = None) -> dict:
    today = today or today_local()
    contact_name = (contact_name or "").strip() or None
    business = (business or "").strip() or None
    source = (source or "").strip() or None
    source_ref = (source_ref or "").strip() or None
    phone_value = normalize_phone(phone)

    # One enquiry, one row (Lesson 5, run-it-twice): the same image, or a phone we already have.
    existing = None
    if source_ref:
        existing = db.scalar(select(Lead).where(Lead.source_ref == source_ref))
    if existing is None and phone_value:
        existing = db.scalar(select(Lead).where(Lead.phone == phone_value))
    if existing is not None:
        return {"created": False, "reason": "duplicate", **lead_row(existing)}

    # The service, matched to a package when it clearly is one.
    package_code, service_name = None, (service or "").strip() or None
    if service_name:
        found = lookup_package(db, query=service_name)
        if found.get("found") and len(found["matches"]) == 1:
            package_code, service_name = found["matches"][0]["code"], found["matches"][0]["name"]

    problems = []
    if not phone_value:
        problems.append("phone missing or unreadable" if phone else "phone missing")
    if not contact_name and not business:
        problems.append("no name or business")
    budget_value = parse_budget(budget)

    hot_reasons = []
    if budget_value and budget_value >= HOT_BUDGET:
        hot_reasons.append(f"budget {budget_value} ILS")
    if package_code in HOT_PACKAGES:
        hot_reasons.append(service_name)
    if source and any(w in source.lower() for w in AGENCY_WORDS):
        hot_reasons.append("advertising agency")
    hot = bool(hot_reasons)

    lead = Lead(
        contact_name=contact_name, business=business, phone=phone_value, service=service_name,
        wanted_date=_parse_date(wanted_date), budget=budget_value, source=source,
        status="needs_a_look" if problems else "new", hot=hot,
        follow_up_date=today if hot else next_work_day(today), source_ref=source_ref,
        notes="; ".join(filter(None, [notes, *problems, *(f"hot: {r}" for r in hot_reasons)])) or None,
        logged_by=logged_by,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return {"created": True, "reason": None, **lead_row(lead)}


def recent_leads(db: Session, limit: int = 50) -> list[dict]:
    rows = db.scalars(select(Lead).order_by(Lead.created_at.desc(), Lead.id.desc()).limit(limit)).all()
    return [lead_row(r) for r in rows]


def lead_row(lead: Lead) -> dict:
    return {
        "id": lead.id, "contact_name": lead.contact_name, "business": lead.business, "phone": lead.phone,
        "service": lead.service, "wanted_date": str(lead.wanted_date) if lead.wanted_date else None,
        "budget": lead.budget, "source": lead.source, "status": lead.status, "hot": lead.hot,
        "follow_up_date": str(lead.follow_up_date) if lead.follow_up_date else None,
        "source_ref": lead.source_ref, "notes": lead.notes,
        "created_at": lead.created_at.isoformat(timespec="seconds") if lead.created_at else None,
    }
