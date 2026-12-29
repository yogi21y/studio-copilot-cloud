"""Tool definitions the model sees, and the dispatcher that runs them (StoryLab, ticket 45)."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from . import leads, packages, projects

TOOLS: list[dict[str, Any]] = [
    {
        "name": "projects_query",
        "description": (
            "Read-only query over StoryLab's projects (one row per project: client, client type, city, lead source, "
            "package, category, booked date, shoot date, delivery due date, amount in ILS, status). Use it for any "
            "question about revenue, project counts, average project value, best services, cities, sources, "
            "cancellations, trends, or what is scheduled. Pick a metric and a grouping; filter by date range "
            "(YYYY-MM-DD) on the shoot, booked or delivery date, and by status, category, package, client type, city, "
            "source or client (substring match, Hebrew values). Cancelled projects are excluded unless status is "
            "'בוטל' or include_cancelled is true. Revenue questions about the past usually mean status 'הושלם'. "
            "Never guess numbers: if the answer needs data, call this tool."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": sorted(projects.METRICS),
                           "description": "revenue (ILS), projects (count) or avg_project (revenue per project)."},
                "group_by": {"type": "string", "enum": sorted(projects.GROUP_BY),
                             "description": "none for one total; category/package/city/... for a ranking; "
                                            "month/quarter/year for a trend."},
                "date_field": {"type": "string", "enum": sorted(projects.DATE_FIELDS), "default": "shoot",
                               "description": "which date the range and the time grouping use."},
                "date_from": {"type": "string", "description": "inclusive start date YYYY-MM-DD"},
                "date_to": {"type": "string", "description": "inclusive end date YYYY-MM-DD"},
                "status": {"type": "string", "enum": sorted(projects.STATUSES),
                           "description": "הושלם (done), מתוכנן (scheduled) or בוטל (cancelled)."},
                "include_cancelled": {"type": "boolean", "default": False},
                "category": {"type": "string"},
                "package": {"type": "string"},
                "client_type": {"type": "string"},
                "city": {"type": "string"},
                "source": {"type": "string"},
                "client": {"type": "string"},
                "top_n": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["metric", "group_by"],
            "additionalProperties": False,
        },
    },
    {
        "name": "lookup_package",
        "description": (
            "Look up StoryLab's packages by name, in Hebrew or English, or by category. Returns the price in ILS, the "
            "unit (per project or per month), whether the price is a floor ('החל מ-') and what is included. An empty "
            "query lists all packages. Every price you quote must come from this tool. If it returns found: false, "
            "StoryLab does not sell that service: say so and do not quote a price."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "the service as the user wrote it"}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "log_lead",
        "description": (
            "Record one new enquiry (a lead) as one row, from a WhatsApp or LinkedIn screenshot or typed details. "
            "Pass the fields exactly as read; pass phone as null if any digit is cut off, blurry or missing, and the "
            "lead will be marked needs_a_look. Always pass source_ref (the image reference given in the message) so "
            "the same screenshot is never logged twice. The tool decides whether the lead is hot and when to follow "
            "up. Never call it to change or delete an existing lead."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "contact_name": {"type": ["string", "null"]},
                "business": {"type": ["string", "null"]},
                "phone": {"type": ["string", "null"], "description": "as written; null if not fully readable"},
                "service": {"type": ["string", "null"], "description": "the service they asked for, in their words"},
                "wanted_date": {"type": ["string", "null"], "description": "YYYY-MM-DD, if they named a date"},
                "budget": {"type": ["string", "null"], "description": "as written, e.g. '25 אלף' or '₪8,000'"},
                "source": {"type": ["string", "null"],
                           "description": "וואטסאפ, לינקדאין, משרד פרסום, אינסטגרם, המלצה, אתר or as stated"},
                "source_ref": {"type": ["string", "null"], "description": "the image reference, e.g. img_8f3a2c"},
                "notes": {"type": ["string", "null"]},
            },
            "required": ["phone"],
            "additionalProperties": False,
        },
    },
]

TOOL_NAMES = {t["name"] for t in TOOLS}
MAX_RESULT_CHARS = 12000


def execute(name: str, tool_input: dict[str, Any], db: Session, *, user_id: int | None = None) -> str:
    """Run one tool and return its result as a JSON string for the model."""
    try:
        if name == "projects_query":
            result = projects.projects_query(db, **_clean(tool_input))
        elif name == "lookup_package":
            result = packages.lookup_package(db, query=str(tool_input.get("query", "")))
        elif name == "log_lead":
            result = leads.log_lead(db, logged_by=user_id, **_clean(tool_input))
        else:
            result = {"error": f"unknown tool '{name}'"}
    except Exception as exc:  # the loop must survive a bad input; the model sees the error
        result = {"error": f"{type(exc).__name__}: {exc}"}
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + '... (truncated)"}'
    return text


def _clean(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None}
