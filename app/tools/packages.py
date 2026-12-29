"""lookup_package: what StoryLab sells and for how much (ticket 43).

A price the model quotes must come from this table. When nothing matches,
the tool says so and returns no price, so the model has nothing to guess from.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Package

_WORD = re.compile(r"[\w֐-׿]+")
_HE_PREFIXES = ("ה", "ו", "ל", "ב", "מ", "ש", "כ")  # one-letter Hebrew prefixes: "לסרטון" -> "סרטון"


def _words(text: str) -> set[str]:
    out = set()
    for w in _WORD.findall(text.lower()):
        if len(w) < 3:
            continue
        out.add(w)
        if w[0] in _HE_PREFIXES and len(w) > 3:
            out.add(w[1:])
    return out


# Words every package could fit: on their own they say nothing about which one is meant,
# and counting them made "צילומי חתונה" (weddings, which StoryLab does not sell) match a package.
_GENERIC = {"צילום", "צילומי", "צלם", "לצלם", "מצלם", "סרטון", "סרטונים", "מחיר", "עולה", "כמה", "חבילה",
            "חבילת", "הפקה", "photo", "photos", "photography", "video", "videos", "price", "cost", "package",
            "shoot", "shooting", "how", "much"}


def _package_words(p: Package) -> set[str]:
    return _words(" ".join([p.code.replace("_", " "), p.name, p.name_en, p.category]))


def _score(query_words: set[str], package_words: set[str]) -> int:
    """2 for the same word, 1 for a word that starts the same way ("פרסום" / "פרסומת")."""
    score = 0
    for q in query_words - _GENERIC:
        if q in package_words:
            score += 2
        elif any(w.startswith(q) or q.startswith(w) for w in package_words if min(len(w), len(q)) >= 4):
            score += 1
    return score


def lookup_package(db: Session, *, query: str) -> dict:
    needle = (query or "").strip().lower()
    packages = db.scalars(select(Package).order_by(Package.price)).all()
    if not needle:
        return {"found": True, "query": query, "matches": [_row(p) for p in packages]}

    # 1. the whole phrase inside a name, English name, code or category
    matches = [p for p in packages
               if needle in p.name.lower() or needle in p.name_en.lower() or needle in p.code.replace("_", " ")
               or needle == p.code or needle in p.category.lower()]
    # 2. otherwise, rank by shared words with everything the package says about itself
    if not matches:
        words = _words(needle)
        scored = [(s, p) for p in packages if (s := _score(words, _package_words(p)))]
        if scored:
            best = max(s for s, _ in scored)
            matches = [p for s, p in scored if s == best]

    if not matches:
        return {"found": False, "query": query,
                "message": "No StoryLab package matches. Do not quote a price; offer the list of packages instead.",
                "packages": [p.name for p in packages]}
    return {"found": True, "query": query, "matches": [_row(p) for p in matches]}


def package_names(db: Session) -> list[str]:
    return list(db.scalars(select(Package.name).order_by(Package.price)))


def _row(p: Package) -> dict:
    return {"code": p.code, "name": p.name, "name_en": p.name_en, "category": p.category, "price": p.price,
            "currency": "ILS", "unit": p.unit, "price_note": p.price_note or None,
            "includes": [i.strip() for i in p.includes.split(";") if i.strip()]}
