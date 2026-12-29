"""The three limits from architecture.md: per user per hour, per day in money,
and the file size at the door. (The per-minute limit towards Anthropic is
handled by the SDK's retries plus the backoff in agent.py.)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import Message, Run, utcnow


def local_day_start_utc(now_utc: datetime | None = None) -> datetime:
    """Midnight today in the business timezone, expressed in naive UTC (how we store)."""
    tz = ZoneInfo(settings.timezone)
    now_utc = now_utc or utcnow()
    local_now = now_utc.replace(tzinfo=timezone.utc).astimezone(tz)
    local_midnight = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    return local_midnight.astimezone(timezone.utc).replace(tzinfo=None)


def messages_last_hour(db: Session, user_id: int) -> int:
    since = utcnow() - timedelta(hours=1)
    return int(db.scalar(select(func.count()).select_from(Message)
                         .where(Message.user_id == user_id, Message.role == "user", Message.created_at >= since)) or 0)


def spend_today_usd(db: Session) -> float:
    return float(db.scalar(select(func.coalesce(func.sum(Run.cost_usd), 0.0)).where(Run.created_at >= local_day_start_utc())) or 0.0)


def check_rate_limit(db: Session, user_id: int) -> None:
    used = messages_last_hour(db, user_id)
    if used >= settings.rate_limit_per_hour:
        raise HTTPException(429, f"שלחת {used} הודעות בשעה האחרונה, והמגבלה היא {settings.rate_limit_per_hour}. נסו שוב מאוחר יותר.")


def check_daily_cap(db: Session) -> None:
    spent = spend_today_usd(db)
    if spent >= settings.daily_cap_usd:
        raise HTTPException(402, f"התקציב היומי (${settings.daily_cap_usd:.2f}) נוצל. נחזור מחר.")


class LoginLimiter:
    """Failed sign-ins per address per minute (ticket 46, spec.md: 5 failures a minute).

    Kept in memory: the app runs as one process, and a restart forgetting the count is harmless.
    The clock is injectable so tests do not sleep.
    """

    def __init__(self, max_failures: int = 5, window_seconds: int = 60, clock=None):
        self.max_failures = max_failures
        self.window = window_seconds
        self.clock = clock or (lambda: datetime.now(timezone.utc).timestamp())
        self._failures: dict[str, list[float]] = {}

    def _recent(self, ip: str) -> list[float]:
        cutoff = self.clock() - self.window
        recent = [t for t in self._failures.get(ip, []) if t > cutoff]
        if recent:
            self._failures[ip] = recent
        else:
            self._failures.pop(ip, None)
        return recent

    def check(self, ip: str) -> None:
        recent = self._recent(ip)
        if len(recent) >= self.max_failures:
            wait = max(1, int(recent[0] + self.window - self.clock()) + 1)
            raise HTTPException(429, f"יותר מדי ניסיונות כניסה שגויים. נסו שוב בעוד {wait} שניות.",
                                headers={"Retry-After": str(wait)})

    def failed(self, ip: str) -> None:
        self._failures.setdefault(ip, []).append(self.clock())

    def reset(self) -> None:
        self._failures.clear()


login_limiter = LoginLimiter()


def client_ip(request) -> str:
    """The caller's address, for the sign-in limit.

    Railway's edge puts the caller's address in X-Real-IP (docs.railway.com, public networking, specs
    and limits). The last X-Forwarded-For entry was used before, and in the cloud it changed from one
    request to the next, so the sixth failure was never blocked (issue 35). X-Forwarded-For and the
    socket address stay as fallbacks for other proxies and for local runs."""
    real = request.headers.get("x-real-ip", "").strip()
    if real:
        return real
    forwarded = request.headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in forwarded.split(",") if p.strip()]
    if parts:
        return parts[-1]
    return request.client.host if request.client else "unknown"


def check_upload_size(data_b64: str | None) -> None:
    if not data_b64:
        return
    approx_bytes = len(data_b64) * 3 // 4
    if approx_bytes > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"התמונה גדולה מ-{settings.max_upload_mb} מגה-בייט.")
