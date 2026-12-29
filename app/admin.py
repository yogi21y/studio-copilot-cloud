"""The admin page for the studio owner (ticket 49): spend today against the cap, messages this week,
and the runs that did not finish OK. Server-rendered, so it works without JavaScript, and only
after sign-in (spec.md §6, architecture.md "/admin").
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from html import escape
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import Message, Run, User, utcnow
from .limits import spend_today_usd

STATUS_HE = {"refusal": "סירוב", "error": "שגיאה", "aborted": "נקטע", "capped": "נעצר בתקרה"}
MAX_FAILED_ROWS = 20


def admin_stats(db: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    week_ago = now - timedelta(days=7)
    spent = spend_today_usd(db)
    per_user = db.execute(select(User.name, func.count(Message.id))
                          .join(Message, Message.user_id == User.id)
                          .where(Message.role == "user", Message.created_at >= week_ago)
                          .group_by(User.name).order_by(func.count(Message.id).desc())).all()
    runs_week = db.scalar(select(func.count(Run.id)).where(Run.created_at >= week_ago)) or 0
    cost_week = float(db.scalar(select(func.coalesce(func.sum(Run.cost_usd), 0.0)).where(Run.created_at >= week_ago)) or 0.0)
    failed = db.execute(select(Run, User.name).outerjoin(User, Run.user_id == User.id)
                        .where(Run.status != "ok", Run.created_at >= week_ago)
                        .order_by(Run.created_at.desc()).limit(MAX_FAILED_ROWS)).all()
    failed_count = db.scalar(select(func.count(Run.id)).where(Run.status != "ok", Run.created_at >= week_ago)) or 0
    return {
        "spend_today_usd": round(spent, 4), "daily_cap_usd": settings.daily_cap_usd,
        "cap_used_pct": round(100 * spent / settings.daily_cap_usd, 1) if settings.daily_cap_usd else 0.0,
        "messages_week": sum(n for _, n in per_user), "messages_by_user": [{"name": u, "messages": n} for u, n in per_user],
        "runs_week": int(runs_week), "cost_week_usd": round(cost_week, 4), "failed_week": int(failed_count),
        "failed_runs": [{"at": r.created_at, "user": name, "model": r.model, "status": r.status,
                         "tools": r.tool_names, "error": (r.error or "")[:200]} for r, name in failed],
    }


def _local(dt: datetime) -> str:
    local = dt.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(settings.timezone))
    return f"{local.day}.{local.month} {local:%H:%M}"


def render_admin(stats: dict, user_name: str) -> str:
    pct = min(stats["cap_used_pct"], 100.0)
    level = "danger" if pct >= 80 else "warn" if pct >= 50 else "ok"
    people = "".join(f"<tr><td>{escape(p['name'])}</td><td class=\"num\">{p['messages']}</td></tr>"
                     for p in stats["messages_by_user"]) or '<tr><td colspan="2" class="empty-row">אין הודעות השבוע.</td></tr>'
    failed = "".join(
        f"<tr><td class=\"nowrap\">{_local(f['at'])}</td><td>{escape(f['user'] or '—')}</td>"
        f"<td><span class=\"badge needs_a_look\">{escape(STATUS_HE.get(f['status'], f['status']))}</span></td>"
        f"<td><bdi>{escape(f['model'])}</bdi></td><td class=\"err\"><bdi>{escape(f['error'] or f['tools'] or '—')}</bdi></td></tr>"
        for f in stats["failed_runs"]) or '<tr><td colspan="5" class="empty-row">אין ריצות שנכשלו השבוע.</td></tr>'
    return f"""<!doctype html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ניהול · StoryLab Copilot</title>
<link rel="stylesheet" href="/static/styles.css">
</head>
<body class="admin-page">
<main class="admin">
  <header class="admin-head">
    <div class="brand"><span class="logo" aria-hidden="true"></span><div><strong>מסך ניהול</strong><small>שלום, {escape(user_name)}</small></div></div>
    <a class="ghost-link" href="/">חזרה לצ'אט</a>
  </header>
  <section class="cards">
    <article class="card" id="spend">
      <h2>הוצאה היום</h2>
      <p class="big"><bdi>${stats['spend_today_usd']:.2f}</bdi> <span class="muted">מתוך <bdi>${stats['daily_cap_usd']:.2f}</bdi></span></p>
      <div class="meter {level}" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{pct:.0f}"
           aria-label="אחוז מהתקרה היומית"><span style="width:{pct:.1f}%"></span></div>
      <p class="muted">{stats['cap_used_pct']:.0f}% מהתקרה היומית</p>
    </article>
    <article class="card" id="messages">
      <h2>הודעות השבוע</h2>
      <p class="big">{stats['messages_week']}</p>
      <p class="muted">{stats['runs_week']} ריצות של המודל, בעלות <bdi>${stats['cost_week_usd']:.2f}</bdi></p>
    </article>
    <article class="card" id="failed">
      <h2>ריצות שנכשלו השבוע</h2>
      <p class="big {'bad' if stats['failed_week'] else ''}">{stats['failed_week']}</p>
      <p class="muted">סירוב, שגיאה, ריצה שנקטעה או עצירה בתקרה</p>
    </article>
  </section>
  <section class="panel-block">
    <h2>הודעות לפי משתמש, שבעת הימים האחרונים</h2>
    <table class="admin-table" id="by-user"><thead><tr><th>משתמש</th><th class="num">הודעות</th></tr></thead><tbody>{people}</tbody></table>
  </section>
  <section class="panel-block">
    <h2>ריצות שנכשלו</h2>
    <table class="admin-table" id="failed-runs"><thead><tr><th>מתי</th><th>משתמש</th><th>מצב</th><th>מודל</th><th>פרטים</th></tr></thead><tbody>{failed}</tbody></table>
  </section>
</main>
</body>
</html>"""
