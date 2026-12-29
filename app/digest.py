"""The morning digest for StoryLab (ticket 48): today's shoots, deliveries due, leads to call back,
new and hot leads, and what the model cost yesterday.

Runs as a Railway cron service (`python -m app.digest`) or through POST /internal/digest. It only
reads. It goes to Telegram when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set, to a Slack-style
webhook when DIGEST_WEBHOOK_URL is set, and is only printed otherwise.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import Lead, Message, Project, Run, SessionLocal, init_db

SCHEDULED = "מתוכנן"
MAX_ITEMS = 6  # per section; the rest is counted, not listed, so the message stays short on a phone
WEEKDAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def _local_bounds(day: date) -> tuple[datetime, datetime]:
    tz = ZoneInfo(settings.timezone)
    start = datetime.combine(day, time.min, tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)
    return start, end


def _day(d: date) -> str:
    return f"{d.day}.{d.month}"


def _section(title: str, items: list[str]) -> list[str]:
    if not items:
        return [f"{title}: אין"]
    out = [f"{title} ({len(items)}):"] + [f"• {i}" for i in items[:MAX_ITEMS]]
    if len(items) > MAX_ITEMS:
        out.append(f"• ועוד {len(items) - MAX_ITEMS}")
    return out


def _lead_line(lead: Lead) -> str:
    who = " · ".join(filter(None, [lead.contact_name, lead.business])) or "בלי שם"
    extra = " · ".join(filter(None, [lead.service, lead.phone or ("בלי טלפון" if lead.status == "needs_a_look" else None)]))
    return who + (f" ({extra})" if extra else "")


def build_digest(db: Session, today: date | None = None) -> str:
    tz = ZoneInfo(settings.timezone)
    today = today or datetime.now(tz).date()
    yesterday = today - timedelta(days=1)

    shoots = db.scalars(select(Project).where(Project.status == SCHEDULED, Project.shoot_date == today)
                        .order_by(Project.amount.desc())).all()
    due = db.scalars(select(Project).where(Project.status == SCHEDULED, Project.delivery_due >= today,
                                           Project.delivery_due <= today + timedelta(days=3))
                     .order_by(Project.delivery_due, Project.client)).all()
    call_back = db.scalars(select(Lead).where(Lead.follow_up_date <= today).order_by(Lead.hot.desc(), Lead.follow_up_date)).all()
    y_start, y_end = _local_bounds(yesterday)
    new_leads = db.scalars(select(Lead).where(Lead.created_at >= y_start, Lead.created_at < y_end).order_by(Lead.id)).all()
    hot = [lead for lead in call_back if lead.hot]

    messages = db.scalar(select(func.count()).select_from(Message)
                         .where(Message.role == "user", Message.created_at >= y_start, Message.created_at < y_end)) or 0
    runs = db.execute(select(func.count(Run.id), func.coalesce(func.sum(Run.cost_usd), 0.0),
                             func.sum(case((Run.status != "ok", 1), else_=0)))
                      .where(Run.created_at >= y_start, Run.created_at < y_end)).one()
    run_count, cost, not_ok = int(runs[0] or 0), float(runs[1] or 0.0), int(runs[2] or 0)

    lines = [f"☀️ סטורילאב, בוקר טוב. יום {WEEKDAYS[today.weekday()]}, {_day(today)}.{today.year}", ""]
    lines += _section("🎬 צילומים היום", [f"{p.client}: {p.package}, {p.city}" for p in shoots])
    lines += [""] + _section("📦 מסירות בשלושת הימים הקרובים",
                             [f"{_day(p.delivery_due)} · {p.client}: {p.package}" for p in due])
    lines += [""] + _section("📞 לחזור היום", [_lead_line(lead) + (" 🔥" if lead.hot else "") for lead in call_back])
    lines += [""] + _section("🆕 פניות חדשות מאתמול", [_lead_line(lead) for lead in new_leads])
    lines += [""] + [f"🔥 פניות חמות שמחכות: {len(hot)}" + (" (מסומנות למעלה)" if hot else "")]
    lines += ["", f"🤖 אתמול: {messages} הודעות בצ'אט, {run_count} ריצות של המודל, ${cost:.2f} מתוך תקרה של "
                  f"${settings.daily_cap_usd:.2f}" + (f". {not_ok} ריצות לא הסתיימו תקין, כדאי לבדוק במסך הניהול." if not_ok else ".")]
    return "\n".join(lines)


def send_digest(text: str) -> str | None:
    """Send the digest. Returns where it went ("telegram" or "webhook"), or None when nothing is set up.

    The bot token is part of Telegram's URL, so it is never logged or put in an error message.
    """
    import httpx

    if settings.telegram_bot_token and settings.telegram_chat_id:
        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        try:
            r = httpx.post(url, json={"chat_id": settings.telegram_chat_id, "text": text,
                                      "disable_web_page_preview": True}, timeout=15)
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Telegram did not answer ({type(exc).__name__})") from None
        if r.status_code != 200 or not r.json().get("ok"):
            description = r.json().get("description", "") if r.headers.get("content-type", "").startswith("application/json") else ""
            raise RuntimeError(f"Telegram refused the message: HTTP {r.status_code} {description}".strip())
        return "telegram"
    if settings.digest_webhook_url:
        r = httpx.post(settings.digest_webhook_url, json={"text": text}, timeout=15)
        r.raise_for_status()
        return "webhook"
    return None


def main() -> None:
    init_db()
    with SessionLocal() as db:
        body = build_digest(db)
    print(body)
    sent = send_digest(body)
    print(f"\n[sent: {sent or 'nowhere, no Telegram or webhook set'}]")


if __name__ == "__main__":
    main()
