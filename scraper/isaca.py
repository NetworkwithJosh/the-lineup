"""ISACA chapter meetings (GRC, audit, risk): read each chapter's public calendar page on engage.isaca.org.
In-person events need a "Where:" address; no address means virtual. Certification review courses and
"call for sponsors" posts are skipped: they're paid classes or admin notices, not meetups."""
import hashlib, html, re, time, urllib.request
from datetime import datetime

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36 TheLineupBot/1.0 (+https://thelineup.dev)"
TZ = {"ET": "America/New_York", "CT": "America/Chicago", "MT": "America/Denver", "PT": "America/Los_Angeles",
      "AKT": "America/Anchorage", "HT": "Pacific/Honolulu", "AZ": "America/Phoenix"}
# chapter slug -> home (used when an event has no address)
CHAPTERS = {
    "newjerseychapter": "Newark, NJ", "newyorkmetropolitanchapter": "New York, NY", "philadelphiachapter": "Philadelphia, PA",
    "pittsburghchapter": "Pittsburgh, PA", "atlantachapter": "Atlanta, GA", "chicagochapter": "Chicago, IL", "austinchapter": "Austin, TX",
    "sanfranciscochapter": "San Francisco, CA", "losangeleschapter": "Los Angeles, CA", "sandiegochapter": "San Diego, CA",
    "orangecountychapter": "Irvine, CA", "siliconvalleychapter": "San Jose, CA", "sacramentochapter": "Sacramento, CA",
    "denverchapter": "Denver, CO", "phoenixchapter": "Phoenix, AZ", "lasvegaschapter": "Las Vegas, NV", "minnesotachapter": "Minneapolis, MN",
    "detroitchapter": "Detroit, MI", "virginiachapter": "Richmond, VA", "charlottechapter": "Charlotte, NC", "southfloridachapter": "Miami, FL",
    "centralfloridachapter": "Orlando, FL", "jacksonvillechapter": "Jacksonville, FL", "memphischapter": "Memphis, TN",
    "milwaukeechapter": "Milwaukee, WI", "madisonchapter": "Madison, WI", "birminghamchapter": "Birmingham, AL", "tulsachapter": "Tulsa, OK",
    "omahachapter": "Omaha, NE", "hawaiichapter": "Honolulu, HI", "newmexicochapter": "Albuquerque, NM", "rhodeislandchapter": "Providence, RI",
    "greaterwashingtondcchapter": "Washington, DC", "centralmarylandchapter": "Columbia, MD", "boisechapter": "Boise, ID",
    "kentuckianachapter": "Louisville, KY", "middletennesseechapter": "Nashville, TN", "centralohiochapter": "Columbus, OH",
    "greatercincinnatichapter": "Cincinnati, OH", "northeastohiochapter": "Cleveland, OH", "newenglandchapter": "Boston, MA",
    "southcarolinamidlandschapter": "Columbia, SC", "huntsvillechapter": "Huntsville, AL", "greaterkansascitychapter": "Kansas City, MO",
    "westernnewyorkchapter": "Buffalo, NY", "hudsonvalleychapter": "Poughkeepsie, NY", "centralnewyorkchapter": "Syracuse, NY",
}
SKIP = re.compile(r"review course|certification course|exam prep|bootcamp|call for (sponsors|speakers|volunteers)|board meeting|on hold", re.I)
WHEN1 = re.compile(r"When:\s*\w+, (\w+ \d+, \d{4}) from (\d{1,2}:\d{2}) to (\d{1,2}:\d{2}) \((\w+)\)")
WHEN2 = re.compile(r"Starts:\s*\w+, (\w+ \d+, \d{4}) (\d{1,2}:\d{2}) \((\w+)\)\s*Ends:\s*\w+, (\w+ \d+, \d{4}) (\d{1,2}:\d{2})")
WHERE = re.compile(r"Where:\s*(.+?)\s*Community:")


def _dt(day, hm, tz):
    from zoneinfo import ZoneInfo
    return datetime.strptime(f"{day} {hm}", "%b %d, %Y %H:%M").replace(tzinfo=ZoneInfo(TZ.get(tz, "America/New_York")))


def pull(start, end, place, report, prev_events=None):
    out, failed = [], []
    for slug, home in CHAPTERS.items():
        url = f"https://engage.isaca.org/{slug}/events/calendar"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=25) as r:
                h = r.read().decode("utf-8", errors="replace")
        except Exception:
            failed.append(slug); continue
        chapter = (re.search(r"<title>\s*Chapter Events List - ([^<]+)</title>", h) or [None, slug])[1].strip()
        for n in range(60):
            i = h.find(f'CalendarEventsList_HyperLink2_{n}"')
            if i < 0:
                break
            m = re.search(r'title="([^"]*)" href="([^"]+)"', h[i:i + 800])
            if not m:
                continue
            title, link = html.unescape(m.group(1)).strip(), html.unescape(m.group(2))
            j = h.find("CalendarEventsList_HyperLink2_", i + 40)
            body = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h[h.find(">", i) + 1: j if j > 0 else i + 6000])))
            if SKIP.search(title) or SKIP.search(body[:600]):
                continue
            w1, w2 = WHEN1.search(body), WHEN2.search(body)
            try:
                if w1:
                    s, e = _dt(w1[1], w1[2], w1[4]), _dt(w1[1], w1[3], w1[4]); tz = w1[4]
                elif w2:
                    s, e = _dt(w2[1], w2[2], w2[3]), _dt(w2[4], w2[5], w2[3]); tz = w2[3]
                else:
                    continue
            except Exception:
                continue
            if not (start <= s.date() <= end):
                continue
            where = (WHERE.search(body) or [None, ""])[1].strip()
            online = bool(re.search(r"virtual|zoom|teams|webinar|online", where + " " + title, re.I))
            if online:
                p = place("Online")
                venue = "Online"
            elif not where:  # no address posted yet: pin it to the chapter's city, venue on the listing
                p = place(home)
                venue = "Location on listing"
            else:
                parts = [x.strip() for x in where.split(",")]
                # "Venue, 123 Street, City, ST 12345" -> place from "City, ST"
                cs = next((f"{parts[k]}, {parts[k + 1].split()[0]}" for k in range(len(parts) - 1)
                           if re.fullmatch(r"[A-Z]{2}( \d{5}(-\d{4})?)?", parts[k + 1])), home)
                p = place(cs)
                venue = parts[0][:80]
            key = re.search(r"CalendarEventKey=([0-9a-f-]+)", link)
            out.append({"id": "isaca" + hashlib.sha1((key[1] if key else link).encode()).hexdigest()[:9], "title": title,
                        "start": s.isoformat(), "end": e.isoformat(), "allDay": False, "tz": TZ.get(tz, "America/New_York"),
                        "venue": venue, **p, "format": "Online" if online else "In person", "cost": "Check listing",
                        "tags": ["cyber"], "kind": "Conference" if e.date() > s.date() else "Meetup", "url": link,
                        "about": f"ISACA {chapter} event. ISACA chapters are where GRC, audit and risk people meet; most offer CPEs.",
                        "source": f"ISACA {chapter}", "status": "listed", "cancelReason": None})
        time.sleep(0.7)
    report.append({"source": "ISACA chapters", "ok": len(failed) < len(CHAPTERS) / 2, "events": len(out),
                   **({"note": "failed: " + ", ".join(failed)} if failed else {})})
    return out
