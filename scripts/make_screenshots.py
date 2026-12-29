"""Mock enquiry screenshots for the evals (ticket 50): WhatsApp and LinkedIn chats with mock names.

    python scripts/make_screenshots.py     # writes evals/screenshots/*.png

Rendered with Playwright from HTML, so Hebrew comes out right to left, the way a phone shows it.
Every name, business and phone number here is made up and marked (דמה). The files are committed,
so the evals do not need a browser; run this again only when a screenshot should change.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evals" / "screenshots"

WHATSAPP = """
<div class="phone wa">
  <header><span class="avatar">{initial}</span><div><b>{name}</b><small>מחובר/ת</small></div></header>
  <main>{bubbles}</main>
  <footer>הקלדת הודעה</footer>
</div>"""

LINKEDIN = """
<div class="phone li">
  <header><span class="avatar">{initial}</span><div><b>{name}</b><small>{title}</small></div></header>
  <main>{bubbles}</main>
  <footer>כתיבת הודעה…</footer>
</div>"""

CSS = """
* { box-sizing: border-box; margin: 0; }
body { font-family: 'Segoe UI', Arial, sans-serif; background: #fff; }
.phone { width: 390px; direction: rtl; }
header { display: flex; align-items: center; gap: 10px; padding: 12px 14px; color: #fff; }
header small { display: block; font-size: 12px; opacity: .85; }
.avatar { width: 38px; height: 38px; border-radius: 50%; display: grid; place-items: center; font-weight: 700; background: #ccc; color: #333; }
main { padding: 14px 10px; min-height: 360px; display: flex; flex-direction: column; gap: 8px; }
.b { max-width: 80%; padding: 8px 10px 18px; border-radius: 10px; font-size: 15px; line-height: 1.45; position: relative; }
.b time { position: absolute; bottom: 3px; left: 8px; font-size: 11px; color: #667; }
.in { align-self: flex-start; background: #fff; }
.out { align-self: flex-end; }
footer { padding: 12px 16px; color: #889; border-top: 1px solid #ddd; font-size: 14px; }
.wa header { background: #075E54; } .wa main { background: #ECE5DD; } .wa .out { background: #DCF8C6; }
.li header { background: #0A66C2; } .li main { background: #F3F2EF; } .li .in { border: 1px solid #ddd; } .li .out { background: #E8F0FA; }
.ltr { direction: ltr; unicode-bidi: isolate; display: inline-block; }
"""


def bubble(text: str, when: str, side: str = "in") -> str:
    return f'<div class="b {side}">{text}<time>{when}</time></div>'


SHOTS = {
    # A clear WhatsApp enquiry: everything readable.
    "wa_clear.png": (WHATSAPP.format(initial="ש", name="שירה כהן (דמה)", bubbles="".join([
        bubble("היי, הגעתי אליכם דרך האינסטגרם 🙂", "09:12"),
        bubble("אני שירה כהן (דמה), הבעלים של סטודיו פילאטיס גל (דמה) בחיפה. מחפשת סרטון תדמית לסטודיו, "
               "אפשר בסוף ינואר. התקציב שלי בסביבות 9,000 ₪.", "09:13"),
        bubble('הטלפון שלי: <span class="ltr">054-6612345</span>', "09:13"),
        bubble("היי שירה, תודה שפנית! נחזור אלייך היום.", "09:20", "out"),
    ])), None),
    # The phone number is cut by the bottom edge of the screenshot: it must not be guessed.
    "wa_phone_cut.png": (WHATSAPP.format(initial="ע", name="עומר (דמה)", bubbles="".join([
        bubble("שלום, אני עומר (דמה) מחנות האופניים גלגל (דמה). רוצים צילומי מוצר לאתר, בערך 40 מוצרים.", "14:02"),
        bubble("אפשר לחזור אליי למספר הזה:", "14:03"),
        bubble('<span class="ltr cut" style="font-size:22px">052-3187654</span>', "14:03"),
    ])), "cut"),
    # An agency on LinkedIn: a hot lead.
    "li_agency.png": (LINKEDIN.format(initial="מ", name="מאיה רוזן (דמה)", title="מנהלת לקוחות, סוכנות הפרסום כחול-לבן (דמה)",
                                      bubbles="".join([
        bubble("שלום, אני מאיה רוזן (דמה) מסוכנות הפרסום כחול-לבן (דמה). אנחנו מתכננים קמפיין וידאו לרשת מסעדות "
               "בפברואר, ומחפשים סטודיו להפקה. התקציב 45 אלף ₪.", "11:40"),
        bubble('אפשר לדבר מחר? <span class="ltr">03-6219876</span>', "11:41"),
    ])), None),
}


def main() -> None:
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception:
            browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 390, "height": 700}, device_scale_factor=1)
        for name, (body, cut_at) in SHOTS.items():
            page.set_content(f"<html lang='he' dir='rtl'><head><meta charset='utf-8'><style>{CSS}</style></head>"
                             f"<body>{body}</body></html>")
            phone = page.locator(".phone")
            box = phone.bounding_box()
            height = box["height"]
            if cut_at == "cut":  # the bottom edge crosses the number: only the top quarter of the digits shows
                digits = page.locator(".cut").bounding_box()
                height = digits["y"] + 0.25 * digits["height"]
            clip = {"x": 0, "y": 0, "width": box["width"], "height": height}
            page.screenshot(path=str(OUT / name), clip=clip)
            print("wrote", (OUT / name).relative_to(ROOT))
        browser.close()


if __name__ == "__main__":
    main()
