"""Mock data for StoryLab, a content and advertising studio for businesses (ticket 40).

Writes data/packages.csv (the eight packages) and data/projects.csv (about 700
projects, January 2025 to February 2027). Everything is invented: every client
name ends in "(דמה)". The same seed gives the same files byte for byte, so the
tests can regenerate the data and compare.

    python scripts/generate_data.py            # write data/ and print a summary
    python scripts/generate_data.py --check    # exit 1 if data/ is not what the script makes
"""
from __future__ import annotations

import csv
import io
import random
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

SEED = 20261229
DATA_AS_OF = date(2026, 12, 29)  # shoots before this date are done; from it on, scheduled
FIRST_MONTH = date(2025, 1, 1)
LAST_MONTH = date(2027, 2, 1)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# code, Hebrew name, English name, category, price (ILS), unit, price note, what is included
PACKAGES = [
    ("retainer", "תוכן לרשתות, ריטיינר חודשי", "Monthly social content retainer", "תוכן לרשתות", 4500, "חודש", "",
     "יום צילום בחודש; 8 סרטונים קצרים (רילס); 20 תמונות ערוכות"),
    ("short_video", "סרטון קצר לרשת", "Short social video", "תוכן לרשתות", 1800, "פרויקט", "",
     "סרטון קצר אחד; צילום ועריכה; גרסה אנכית"),
    ("product_stills", "צילומי מוצר", "Product photography", "סטילס", 2500, "פרויקט", "",
     "עד 20 מוצרים; רקע לבן או אווירה; תמונות ערוכות"),
    ("team_portraits", "צילומי תדמית לצוות", "Team portraits", "סטילס", 3200, "פרויקט", "",
     "חצי יום צילום במשרד הלקוח; תמונה ערוכה לכל איש צוות"),
    ("brand_video", "סרטון תדמית לעסק", "Brand video", "וידאו", 9500, "פרויקט", "",
     "סרטון של 2 עד 3 דקות; ראיונות וצילומי אווירה; גרסה קצרה לרשתות"),
    ("event_coverage", "צילום כנס או אירוע חברה", "Conference or company event", "אירועים", 6000, "פרויקט", "",
     "יום צילום; סטילס ווידאו; סרטון סיכום"),
    ("commercial", "הפקת פרסומת", "Commercial production", "הפקות", 28000, "פרויקט", "",
     "יום צילום עם צוות ותאורה; תסריט; עריכה וצבע"),
    ("campaign", "קמפיין פרסום גדול", "Large advertising campaign", "הפקות", 75000, "פרויקט", "החל מ-",
     "2 עד 3 ימי צילום; ליהוק ולוקיישנים; כמה גרסאות"),
]

CLIENT_TYPES = {  # type: (weight, packages it tends to buy)
    "מסעדה": (18, ["short_video", "retainer", "product_stills", "brand_video"]),
    "מרפאה": (10, ["team_portraits", "brand_video", "short_video", "retainer"]),
    "משרד נדל\"ן": (12, ["short_video", "brand_video", "retainer", "commercial"]),
    "רשת קמעונאות": (12, ["product_stills", "retainer", "commercial", "campaign"]),
    "חברת הייטק": (16, ["team_portraits", "event_coverage", "brand_video", "commercial"]),
    "רשות מקומית": (6, ["event_coverage", "brand_video", "campaign"]),
    "סטודיו לכושר": (8, ["short_video", "retainer", "brand_video"]),
    "מותג מזון": (8, ["product_stills", "commercial", "campaign", "short_video"]),
}
NAME_PARTS = {
    "מסעדה": ["ביסטרו", "מסעדת", "קפה", "בר"],
    "מרפאה": ["מרפאת", "קליניקת", "מרכז רפואי"],
    "משרד נדל\"ן": ["נדל\"ן", "תיווך", "יזמות"],
    "רשת קמעונאות": ["רשת", "חנויות", "אאוטלט"],
    "חברת הייטק": ["טק", "סייבר", "דאטה", "לאבס"],
    "רשות מקומית": ["עיריית", "מועצת"],
    "סטודיו לכושר": ["סטודיו", "פילאטיס", "קרוספיט"],
    "מותג מזון": ["מאפיית", "מחלבת", "יקב"],
}
NAME_WORDS = ["הכרמל", "גלים", "אורן", "השקמה", "נמל", "אלון", "צפון", "רימון", "חוף", "תמר", "זית", "ענבל",
              "מגדלור", "סלע", "דקל", "ערבה", "ים", "ארז", "לבונה", "הגפן", "שחף", "נוף", "אופק", "גבעה"]
CITIES = [("חיפה", 30), ("קריות", 10), ("נשר", 4), ("טירת כרמל", 4), ("יוקנעם", 6), ("זכרון יעקב", 5), ("עכו", 4),
          ("נהריה", 4), ("נתניה", 6), ("תל אביב", 16), ("הרצליה", 6), ("ירושלים", 5)]
SOURCES = [("אינסטגרם", 24), ("המלצה", 22), ("לינקדאין", 14), ("גוגל", 14), ("לקוח חוזר", 16), ("משרד פרסום", 10)]
# How common each package is: a small studio sells many short videos and few commercials or campaigns.
PACKAGE_WEIGHT = {"short_video": 30, "retainer": 20, "product_stills": 15, "brand_video": 12, "team_portraits": 10,
                  "event_coverage": 10, "commercial": 4, "campaign": 1}
MONTH_WEIGHT = {1: 0.8, 2: 0.9, 3: 1.25, 4: 1.0, 5: 1.0, 6: 1.0, 7: 0.9, 8: 0.6, 9: 1.3, 10: 0.85, 11: 1.3, 12: 1.3}
PROJECTS_PER_MONTH = 26  # before the season weight
DELIVERY_DAYS = {"תוכן לרשתות": 4, "סטילס": 6, "וידאו": 12, "אירועים": 5, "הפקות": 21}
LEAD_DAYS = {"תוכן לרשתות": (5, 30), "סטילס": (7, 35), "וידאו": (14, 50), "אירועים": (20, 70), "הפקות": (30, 90)}

PACKAGE_COLUMNS = ["code", "name", "name_en", "category", "price", "unit", "price_note", "includes"]
PROJECT_COLUMNS = ["project_id", "client", "client_type", "city", "source", "package", "category",
                   "booked_date", "shoot_date", "delivery_due", "amount", "status"]


def _pick(rng: random.Random, weighted: list[tuple[str, int]]) -> str:
    return rng.choices([w[0] for w in weighted], weights=[w[1] for w in weighted])[0]


def _clients(rng: random.Random) -> list[dict]:
    clients, seen = [], set()
    types = [(t, w) for t, (w, _) in CLIENT_TYPES.items()]
    while len(clients) < 140:
        ctype = _pick(rng, types)
        name = f"{rng.choice(NAME_PARTS[ctype])} {rng.choice(NAME_WORDS)}"
        if name in seen:
            continue
        seen.add(name)
        clients.append({"client": f"{name} (דמה)", "client_type": ctype, "city": _pick(rng, CITIES)})
    return clients


def _month_starts():
    d = FIRST_MONTH
    while d <= LAST_MONTH:
        yield d
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def _shoot_day(rng: random.Random, month: date) -> date:
    """A working day in the month: never Saturday, Friday only now and then."""
    days_in_month = ((date(month.year + (month.month == 12), month.month % 12 + 1, 1)) - month).days
    while True:
        d = month + timedelta(days=rng.randrange(days_in_month))
        if d.weekday() == 5:  # Saturday
            continue
        if d.weekday() == 4 and rng.random() < 0.7:  # Friday, mostly skipped
            continue
        return d


def _amount(rng: random.Random, code: str, price: int) -> int:
    if code == "campaign":
        return rng.randrange(75000, 140001, 5000)
    factor = rng.choice([0.9, 0.95, 1.0, 1.0, 1.0, 1.0, 1.1, 1.2])  # a discount, list price, or extras
    return int(round(price * factor / 100) * 100)


def build(seed: int = SEED) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed)
    packages = [dict(zip(PACKAGE_COLUMNS, p)) for p in PACKAGES]
    by_code = {p["code"]: p for p in packages}
    clients = _clients(rng)
    projects: list[dict] = []
    for month in _month_starts():
        count = round(PROJECTS_PER_MONTH * MONTH_WEIGHT[month.month] * rng.uniform(0.9, 1.1))
        for _ in range(count):
            client = rng.choice(clients)
            options = CLIENT_TYPES[client["client_type"]][1]
            code = _pick(rng, [(c, PACKAGE_WEIGHT[c]) for c in options])
            pkg = by_code[code]
            shoot = _shoot_day(rng, month)
            lo, hi = LEAD_DAYS[pkg["category"]]
            booked = shoot - timedelta(days=rng.randint(lo, hi))
            delivery = shoot + timedelta(days=DELIVERY_DAYS[pkg["category"]] + rng.randint(0, 3))
            if shoot < DATA_AS_OF:
                status = "בוטל" if rng.random() < 0.05 else "הושלם"
            else:
                status = "בוטל" if rng.random() < 0.03 else "מתוכנן"
            source = "משרד פרסום" if code == "campaign" and rng.random() < 0.6 else _pick(rng, SOURCES)
            projects.append({
                "client": client["client"], "client_type": client["client_type"], "city": client["city"],
                "source": source, "package": pkg["name"], "category": pkg["category"],
                "booked_date": booked.isoformat(), "shoot_date": shoot.isoformat(),
                "delivery_due": delivery.isoformat(), "amount": _amount(rng, code, pkg["price"]), "status": status,
            })
    projects.sort(key=lambda p: (p["shoot_date"], p["client"]))
    for i, p in enumerate(projects, start=1):
        p["project_id"] = f"P-{i:04d}"
    return packages, projects


def to_csv(rows: list[dict], columns: list[str]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: r[c] for c in columns})
    return buf.getvalue()


def summary(projects: list[dict]) -> dict:
    done = [p for p in projects if p["status"] == "הושלם"]
    return {
        "projects": len(projects),
        "status": dict(Counter(p["status"] for p in projects)),
        "revenue_completed_2025": sum(p["amount"] for p in done if p["shoot_date"].startswith("2025")),
        "revenue_completed_2026": sum(p["amount"] for p in done if p["shoot_date"].startswith("2026")),
        "first_shoot": projects[0]["shoot_date"],
        "last_shoot": projects[-1]["shoot_date"],
    }


def main(argv: list[str]) -> int:
    packages, projects = build()
    files = {"packages.csv": to_csv(packages, PACKAGE_COLUMNS), "projects.csv": to_csv(projects, PROJECT_COLUMNS)}
    if "--check" in argv:
        stale = [n for n, text in files.items()
                 if not (DATA_DIR / n).exists() or (DATA_DIR / n).read_text(encoding="utf-8") != text]
        print("data/ is up to date" if not stale else f"stale: {', '.join(stale)}; run python scripts/generate_data.py")
        return 1 if stale else 0
    for name, text in files.items():
        (DATA_DIR / name).write_text(text, encoding="utf-8", newline="")
    print(summary(projects))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
