"""Weekly "meetups this week" images, ready to post on LinkedIn / Reddit / Instagram.

Every Sunday evening this makes one 1080x1350 image per region (NYC & NJ first, then the busiest states),
plus a ready-to-paste caption, and emails them privately to REPORT_TO. Nothing here goes on the public site.

  python scraper/weekly.py            # build + email
  python scraper/weekly.py --dry      # build only, into ./weekly-out
"""
import base64
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from cards import _bold, _med, _wrap, OK, BG, CARD, LINE, INK, SOFT, ACC
if OK:
    from PIL import Image, ImageDraw
import mailer

ROOT = Path(__file__).resolve().parent.parent
NY = ZoneInfo("America/New_York")
W, H = 1080, 1350
DIM = (125, 137, 150)
MAX_ROWS = 5
STATE_NAMES = {"AL": "Alabama", "AZ": "Arizona", "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DC": "Washington DC",
               "FL": "Florida", "GA": "Georgia", "IL": "Illinois", "MA": "Massachusetts", "MD": "Maryland", "MI": "Michigan",
               "MN": "Minnesota", "MO": "Missouri", "NC": "North Carolina", "NV": "Nevada", "OH": "Ohio", "OR": "Oregon",
               "PA": "Pennsylvania", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VA": "Virginia", "WA": "Washington",
               "WI": "Wisconsin", "IN": "Indiana", "KY": "Kentucky", "LA": "Louisiana", "SC": "South Carolina"}
SLUG = lambda n: "-".join("".join(c if c.isalnum() else " " for c in n.lower()).split())


def week_window(now):
    """The coming Monday through Sunday (or this week, if it's already Monday)."""
    d = now.astimezone(NY).date()
    mon = d if d.weekday() == 0 else d + timedelta(days=(7 - d.weekday()) % 7 or 7)
    return mon, mon + timedelta(days=6)


def start_of(e):
    s = e["start"]
    dt = datetime.fromisoformat(s.replace("Z", "+00:00")) if len(s) > 10 else datetime.fromisoformat(s + "T12:00")
    return (dt if dt.tzinfo else dt.replace(tzinfo=ZoneInfo(e.get("tz") or "America/New_York"))).astimezone(NY)


def picks(events, mon, sun, want):
    out = []
    for e in events:
        if e.get("status") == "cancelled" or e.get("online") or e.get("country") != "United States":
            continue
        if not want(e):
            continue
        d = start_of(e)
        if mon <= d.date() <= sun:
            out.append((d, e))
    # Cyber first, then soonest. Then show them in date order.
    out.sort(key=lambda x: (0 if "cyber" in (x[1].get("tags") or []) else 1, x[0]))
    shown = sorted(out[:MAX_ROWS], key=lambda x: x[0])
    return shown, len(out)


def clean(t):
    return " ".join("".join(c for c in (t or "") if ord(c) < 0x2000 or c in "–—…‘’“”•·").split())


def draw(path, heading, sub, rows, total, link):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # brand + heading
    d.rounded_rectangle((70, 78, 96, 104), radius=6, fill=ACC)
    d.text((112, 72), "The Lineup", font=_bold(34), fill=INK)
    d.text((W - 70, 80), "THIS WEEK", font=_med(26), fill=ACC, anchor="ra")
    y = 150
    for size in (76, 68, 62, 56):  # one line if it fits, else two
        f = _bold(size)
        lines = _wrap(d, heading, f, W - 140, 2)
        if len(lines) == 1 or size == 56:
            break
    for ln in lines:
        d.text((70, y), ln, font=f, fill=INK)
        y += int(size * 1.15)
    d.text((70, y + 14), sub, font=_med(32), fill=SOFT)
    y += 76
    # rows
    row_h = min(176, (H - 170 - y) // max(1, len(rows)))
    for dt, e in rows:
        d.rounded_rectangle((70, y, W - 70, y + row_h - 16), radius=18, fill=CARD, outline=LINE, width=2)
        day = f"{dt:%a}".upper()
        d.text((110, y + 24), day, font=_bold(26), fill=ACC)
        d.text((110, y + 58), f"{dt:%b} {dt.day}", font=_med(26), fill=INK)
        if len(e["start"]) > 10:
            d.text((110, y + 90), f"{dt:%I:%M %p}".lstrip("0").replace(":00 ", " "), font=_med(22), fill=DIM)
        tf = _bold(31)
        tl = _wrap(d, clean(e["title"]), tf, W - 360, 2)
        ty = y + 24
        for ln in tl:
            d.text((260, ty), ln, font=tf, fill=INK)
            ty += 39
        r = e.get("rsvp") or {}
        bits = [clean(e.get("city", ""))]
        if r.get("full"):
            bits.append("Full · waitlist")
        elif e.get("cost") and e["cost"] not in ("Check listing", "Unknown"):
            bits.append(clean(e["cost"]))
        d.text((260, ty + 4), "  ·  ".join(b for b in bits if b), font=_med(24), fill=SOFT)
        y += row_h
    # footer
    more = total - len(rows)
    foot = f"+{more} more this week" if more > 0 else "Every cyber, AI & IT meetup, one link"
    d.line((70, H - 150, W - 70, H - 150), fill=LINE, width=2)
    d.text((70, H - 118), foot, font=_med(30), fill=SOFT)
    d.text((70, H - 74), link, font=_bold(36), fill=ACC)
    img.save(path, "PNG", optimize=True)


def caption(name, rows, total, link):
    lines = [f"Cyber, AI & IT meetups in {name} this week:", ""]
    for dt, e in rows:
        lines.append(f"• {dt:%a %b} {dt.day}: {clean(e['title'])} ({clean(e.get('city', ''))})")
    if total > len(rows):
        lines.append(f"…plus {total - len(rows)} more.")
    lines += ["", f"Full list, updated daily: {link}", "", "#cybersecurity #infosec #networking"]
    return "\n".join(lines)


def build(events, now, out_dir):
    mon, sun = week_window(now)
    sub = f"{mon:%b} {mon.day} – {sun:%b} {sun.day}" if mon.month != sun.month else f"{mon:%b} {mon.day} – {sun.day}"
    regions = [("NYC & NJ", lambda e: e.get("state") == "NJ" or e.get("metro") == "New York area" or (e.get("state") == "NY" and e.get("city") == "New York"),
                "thelineup.dev")]
    # then the busiest states this week (at least 4 meetups), up to 4 more
    counts = {}
    for e in events:
        st = e.get("state")
        if st and st not in ("NJ", "NY") and not e.get("online") and e.get("status") != "cancelled" and mon <= start_of(e).date() <= sun:
            counts[st] = counts.get(st, 0) + 1
    for st, n in sorted(counts.items(), key=lambda x: -x[1])[:4]:
        if n >= 4 and st in STATE_NAMES:
            regions.append((STATE_NAMES[st], (lambda s: lambda e: e.get("state") == s)(st), f"thelineup.dev/us/{SLUG(STATE_NAMES[st])}"))
    made = []
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, want, link in regions:
        rows, total = picks(events, mon, sun, want)
        if len(rows) < 2:
            continue
        p = out_dir / f"lineup-week-{SLUG(name)}.png"
        draw(p, f"Cyber meetups in {name}", sub, rows, total, link)
        made.append((name, p, caption(name, rows, total, "https://" + link), total))
    return made, sub


def email(made, sub):
    to = mailer.env("REPORT_TO")
    if not to:
        print("REPORT_TO not set; skipping email"); return
    html_rows = "".join(f'<p style="margin:18px 0 6px;font-weight:600">{mailer.E(n)} · {t} meetups</p>'
                        f'<pre style="white-space:pre-wrap;background:#0b0d10;border:1px solid #232a32;border-radius:8px;padding:12px;color:#c9d2db;font:13px/1.5 ui-monospace,monospace">{mailer.E(c)}</pre>'
                        for n, _, c, t in made)
    inner = (f'<p style="color:#9aa7b4;margin:0 0 6px">Your post-ready images for {mailer.E(sub)} are attached, with a caption for each below. '
             'Best time: Monday 8–10 AM. Post one region at a time, and reply to every comment in the first hour.</p>' + html_rows)
    body = mailer.shell(f"This week's meetup graphics ({len(made)})", inner, f"{mailer.SITE}/account/", "Private: only sent to you.")
    msg = {"from": mailer.FROM, "to": [to], "subject": f"Post-ready: meetups this week ({sub})", "html": body,
           "text": "\n\n".join(c for _, _, c, _ in made),
           "attachments": [{"filename": p.name, "content": base64.b64encode(p.read_bytes()).decode()} for _, p, _, _ in made]}
    mailer.http("https://api.resend.com/emails", msg, {"Authorization": f"Bearer {mailer.env('RESEND_API_KEY')}"})
    print("emailed", len(made), "images")


if __name__ == "__main__":
    if not OK:
        sys.exit("Pillow or fonts missing")
    data = json.loads((ROOT / "site" / "data" / "events.json").read_text())
    events = data["events"] if isinstance(data, dict) else data
    dry = "--dry" in sys.argv
    made, sub = build(events, datetime.now(NY), Path("weekly-out") if dry else Path("/tmp/weekly-out"))
    for n, p, c, t in made:
        print(f"{n}: {t} meetups -> {p}")
    if made and "--post" in sys.argv:      # Monday morning: post to Bluesky + Mastodon
        import social
        social.post_all(made, sub)
    elif made and not dry:                # Sunday evening: email the images privately
        email(made, sub)
