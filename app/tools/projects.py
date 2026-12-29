"""projects_query: a structured, read-only view of StoryLab's projects (ticket 42).

Same least-access rule as the bakery's sales tool: the model does not write
SQL. It picks a metric, a grouping and filters; the backend builds the query,
and the tool cannot read or change anything but the projects table.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Float, Integer, cast, func, select
from sqlalchemy.orm import Session

from ..db import Project

METRICS = {"revenue", "projects", "avg_project"}
GROUP_BY = {"none", "category", "package", "client_type", "city", "source", "status", "client",
            "month", "quarter", "year"}
DATE_FIELDS = {"shoot": Project.shoot_date, "booked": Project.booked_date, "delivery": Project.delivery_due}
STATUSES = {"הושלם", "מתוכנן", "בוטל"}
CANCELLED = "בוטל"
_TIME_GROUPS = {"month", "quarter", "year"}


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def _time_bucket(db: Session, group_by: str, col):
    sqlite = db.bind.dialect.name == "sqlite"
    if group_by == "month":
        return func.strftime("%Y-%m", col) if sqlite else func.to_char(col, "YYYY-MM")
    if group_by == "year":
        return func.strftime("%Y", col) if sqlite else func.to_char(col, "YYYY")
    # quarter: "2026-Q3"
    if sqlite:
        q = (cast(func.strftime("%m", col), Integer) + 2) / 3  # integer division in SQLite
        return func.printf("%s-Q%d", func.strftime("%Y", col), q)
    return func.to_char(col, 'YYYY-"Q"Q')


def projects_query(db: Session, *, metric: str = "revenue", group_by: str = "none", date_field: str = "shoot",
                   date_from: str | None = None, date_to: str | None = None, status: str | None = None,
                   include_cancelled: bool = False, category: str | None = None, package: str | None = None,
                   client_type: str | None = None, city: str | None = None, source: str | None = None,
                   client: str | None = None, top_n: int = 10) -> dict:
    if metric not in METRICS:
        return {"error": f"unknown metric '{metric}'", "allowed": sorted(METRICS)}
    if group_by not in GROUP_BY:
        return {"error": f"unknown group_by '{group_by}'", "allowed": sorted(GROUP_BY)}
    if date_field not in DATE_FIELDS:
        return {"error": f"unknown date_field '{date_field}'", "allowed": sorted(DATE_FIELDS)}
    if status and status not in STATUSES:
        return {"error": f"unknown status '{status}'", "allowed": sorted(STATUSES)}
    top_n = max(1, min(int(top_n or 10), 50))
    try:
        d_from, d_to = _parse_date(date_from), _parse_date(date_to)
    except ValueError:
        return {"error": "dates must be YYYY-MM-DD"}

    date_col = DATE_FIELDS[date_field]
    revenue = func.sum(Project.amount)
    count = func.count(Project.id)
    # Float before dividing: on Postgres, integer / integer would drop the fraction.
    avg = cast(revenue, Float) / func.nullif(count, 0)
    metric_expr = {"revenue": revenue, "projects": count, "avg_project": avg}[metric]

    where = []
    if status:
        where.append(Project.status == status)
    elif not include_cancelled:
        where.append(Project.status != CANCELLED)
    if d_from:
        where.append(date_col >= d_from)
    if d_to:
        where.append(date_col <= d_to)
    for col, value in ((Project.category, category), (Project.package, package), (Project.client_type, client_type),
                       (Project.city, city), (Project.source, source), (Project.client, client)):
        if value:
            where.append(func.lower(col).like(f"%{value.strip().lower()}%"))

    filters = {"date_field": date_field, "date_from": str(d_from) if d_from else None,
               "date_to": str(d_to) if d_to else None, "status": status, "include_cancelled": include_cancelled,
               "category": category, "package": package, "client_type": client_type, "city": city,
               "source": source, "client": client}

    if group_by == "none":
        row = db.execute(select(metric_expr.label("value"), revenue.label("revenue"), count.label("projects"))
                         .where(*where)).one()
        return {"metric": metric, "group_by": "none", "filters": filters, "currency": "ILS",
                "value": _num(row.value), "revenue": _num(row.revenue), "projects": int(row.projects or 0)}

    key = _time_bucket(db, group_by, date_col) if group_by in _TIME_GROUPS else getattr(Project, group_by)
    stmt = (select(key.label("key"), metric_expr.label("value"), revenue.label("revenue"), count.label("projects"))
            .where(*where).group_by(key))
    if group_by in _TIME_GROUPS:
        stmt = stmt.order_by(key).limit(400)
    else:
        stmt = stmt.order_by(metric_expr.desc()).limit(top_n)
    rows = [{"key": str(r.key), "value": _num(r.value), "revenue": _num(r.revenue), "projects": int(r.projects or 0)}
            for r in db.execute(stmt)]
    return {"metric": metric, "group_by": group_by, "filters": filters, "currency": "ILS",
            "rows": rows, "row_count": len(rows)}


def data_range(db: Session) -> tuple[date | None, date | None]:
    """First and last shoot date in the data, for the system prompt."""
    return db.execute(select(func.min(Project.shoot_date), func.max(Project.shoot_date))).one()


def distinct_values(db: Session, column: str) -> list[str]:
    col = getattr(Project, column)
    return list(db.scalars(select(col).distinct().order_by(col)))


def _num(v) -> float:
    return round(float(v or 0), 2)
