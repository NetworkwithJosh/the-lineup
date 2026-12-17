"""Static per-state pages and calendar feeds, rebuilt on every scrape.

site/us/index.html            every state with its event count
site/us/<state>/index.html    a plain, crawlable list for that state (what Google indexes)
site/feeds/<st>.ics           calendar feed with only that state's in-person events
"""
from __future__ import annotations

import html
import re
import shutil
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

BASE = "https://thelineup.dev"
TAG = {"cyber": "Cyber", "ai": "AI", "it": "IT"}

STYLE = """
:root{--bg:#0b0d10;--card:#12161b;--line:#232a32;--ink:#e9edf1;--soft:#9aa7b4;--dim:#7d8996;--acc:#ffb547}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Geist,system-ui,sans-serif}
a{color:var(--ink)}a:hover{color:var(--acc)}
.wrap{max-width:860px;margin:0 auto;padding:28px 20px 64px}
.top{display:flex;align-items:center;gap:10px;font-weight:600;text-decoration:none;margin-bottom:28px}
.top i{width:12px;height:12px;border-radius:3px;background:var(--acc);display:inline-block}
h1{font-size:clamp(1.7rem,4vw,2.4rem);line-height:1.15;margin:0 0 10px;letter-spacing:-.02em}
.lede{color:var(--soft);margin:0 0 22px;max-width:62ch}
.cta{display:flex;flex-wrap:wrap;gap:10px;margin:0 0 30px}
.btn{display:inline-flex;align-items:center;min-height:42px;padding:.55rem 1rem;border-radius:8px;border:1px solid var(--line);text-decoration:none;font-size:.9rem}
.btn--solid{background:var(--acc);color:#17120a;border-color:var(--acc);font-weight:600}
.btn--solid:hover{color:#17120a}
h2{font:500 .78rem/1 "Geist Mono",ui-monospace,monospace;letter-spacing:.08em;text-transform:uppercase;color:var(--dim);margin:30px 0 8px;padding-bottom:8px;border-bottom:1px solid var(--line)}
.ev{display:grid;grid-template-columns:92px 1fr;gap:14px;padding:14px 0;border-bottom:1px solid var(--line)}
.when{font:500 .85rem/1.35 "Geist Mono",ui-monospace,monospace;color:var(--soft)}.when b{display:block;color:var(--ink);font-weight:500}
.ev h3{font-size:1rem;margin:0 0 4px;font-weight:600}.ev h3 a{text-decoration:none}
.meta{color:var(--soft);font-size:.88rem;margin:0}.tags{color:var(--dim);font:500 .72rem "Geist Mono",monospace;letter-spacing:.06em;text-transform:uppercase;margin-top:4px}
.states{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:8px;padding:0;list-style:none}
.states a{display:flex;justify-content:space-between;padding:12px 14px;border:1px solid var(--line);border-radius:8px;text-decoration:none;background:var(--card)}
.states span{color:var(--dim);font-family:"Geist Mono",monospace}
.foot{color:var(--dim);font-size:.85rem;margin-top:36px}
.join{margin:0 0 30px;padding:16px;border:1px solid var(--acc);border-radius:10px;background:var(--card)}
.join[hidden]{display:none}.join b{display:block;margin:0 0 4px}.join p{margin:0 0 10px;color:var(--soft);font-size:.9rem}
.join form{display:flex;gap:8px;flex-wrap:wrap}.join input{flex:1 1 200px;min-width:0;min-height:42px;padding:.55rem .75rem;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);font:inherit}
.join button{cursor:pointer;font:inherit}.join small{display:block;margin-top:8px;color:var(--dim);font-size:.75rem}.join small a{color:var(--soft)}
"""

JOIN_JS = """<script>(function(){var b=document.getElementById('join');if(!b)return;
try{for(var i=0;i<localStorage.length;i++)if(/^sb-.*-auth-token$/.test(localStorage.key(i)))return;}catch(e){}
b.hidden=false;var f=b.querySelector('form'),m=b.querySelector('small'),btn=f.querySelector('button');
f.onsubmit=function(ev){ev.preventDefault();var em=f.email.value.trim();btn.disabled=true;btn.textContent='Sending\\u2026';
(function go(){if(!window.lineupList)return setTimeout(go,100);window.lineupList(em,b.dataset.st,function(err){btn.disabled=!err;btn.textContent=err?'Send me the list':'You\\u2019re in';
m.textContent=err?err:'You\\u2019re in. Your first email lands Monday morning.';});})();};})();</script>"""


SQUAD_EVENT = "b45b9a756717"   # Squads pilot: NYSEC, Jan 19 2027
SQUAD_BOX = ('<div class="join" style="margin:0 0 20px"><b>Don\u2019t walk in alone</b>'
             '<p>Join a Squad: we group 3 or 4 people to meet outside and walk in together. Free, two minutes.</p>'
             '<a class="btn btn--solid" href="/squads/">Join a Squad</a></div>')


GENERIC_SOURCES = {"Standing meetup", "Checked by hand", "Eventbrite", "confs.tech", "Submitted", "Cybersecurity conferences"}


def organizer(x: dict) -> str:
    """Who ran it, for CPE records. Aggregator names aren't organizers, so leave those blank."""
    src = (x.get("source") or "").strip()
    return "" if src in GENERIC_SOURCES or src.startswith("Cybersecurity conferen") else src[:120]


def join_box(st: str, name: str, n: int) -> str:
    return (f'<div class="join" id="join" data-st="{html.escape(st)}" hidden><b>Get {html.escape(name)}’s meetups every Monday</b>'
            f'<p>{n} upcoming right now. One short email a week with what’s new near you. Free.</p>'
            '<form><input type="email" name="email" required placeholder="you@email.com" autocomplete="email" aria-label="Email">'
            '<button class="btn btn--solid" type="submit">Send me the list</button></form>'
            '<small>Just your email, no account. Unsubscribe anytime. 18+ only; joining means you agree to the <a href="/terms/">terms</a>.</small></div>'
            + JOIN_JS)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def page(title: str, desc: str, canonical: str, body: str, ld: str = "", image: str = "") -> str:
    e = html.escape
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{canonical}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{canonical}">
<meta property="og:type" content="website"><meta property="og:site_name" content="The Lineup"><meta property="og:image" content="{image or BASE + "/og.png"}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{image or BASE + "/og.png"}">
<meta name="theme-color" content="#0b0d10"><link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/icons/apple-touch-icon.png"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"><meta name="apple-mobile-web-app-title" content="The Lineup">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='6' fill='%230b0d10'/><rect x='7' y='9' width='18' height='3' rx='1.5' fill='%23ffb547'/><rect x='7' y='15' width='12' height='3' rx='1.5' fill='%23e9edf1'/><rect x='7' y='21' width='15' height='3' rx='1.5' fill='%238b98a6'/></svg>">
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{STYLE}</style>{ld}<script src="/a.js" defer></script></head>
<body><div class="wrap"><a class="top" href="/"><i></i>The Lineup</a>{body}
<p class="foot">The Lineup lists events other people organize and refreshes every day. Check the organizer's page before you go.</p></div></body></html>
"""


def when(e: dict) -> tuple[str, str]:
    if e["allDay"]:
        s, en = date.fromisoformat(e["start"]), date.fromisoformat(e["end"])
        day = f"{s:%a} {s:%b} {s.day}"
        return day, ("All day" if s == en else f"to {en:%b} {en.day}")
    d = datetime.fromisoformat(e["start"])
    return f"{d:%a} {d:%b} {d.day}", d.strftime("%I:%M %p").lstrip("0")


COUNTRY_CODES = {"United States": "US", "Canada": "CA", "United Kingdom": "GB", "Australia": "AU", "Germany": "DE", "France": "FR",
                 "Netherlands": "NL", "India": "IN", "Singapore": "SG", "Ireland": "IE", "Spain": "ES", "Italy": "IT", "Brazil": "BR",
                 "Japan": "JP", "New Zealand": "NZ", "Belgium": "BE", "Sweden": "SE", "Switzerland": "CH", "Finland": "FI",
                 "Mexico": "MX", "Israel": "IL", "United Arab Emirates": "AE", "Poland": "PL", "Portugal": "PT", "Denmark": "DK"}


def event_ld(e: dict) -> dict:
    online = bool(e.get("online"))
    ld = {"@type": "Event", "name": e["title"], "startDate": e["start"], "endDate": e["end"],
          "eventAttendanceMode": "https://schema.org/" + ("OnlineEventAttendanceMode" if online else "OfflineEventAttendanceMode"),
          "eventStatus": "https://schema.org/" + ("EventCancelled" if e["status"] == "cancelled" else "EventScheduled"),
          "image": [f"{BASE}/og.png"], "url": e.get("url") or BASE,
          "organizer": {"@type": "Organization", "name": re.sub(r" \((?:CSNP|DEF CON.*?)\)$", "", e.get("source") or "The Lineup"), "url": e.get("url") or BASE}}
    if e.get("about"):
        ld["description"] = e["about"][:300]
    if online:
        ld["location"] = {"@type": "VirtualLocation", "url": e.get("url") or BASE}
    else:
        addr = {"@type": "PostalAddress", "addressLocality": e["city"] if e["city"] != "Location on listing" else ""}
        if e.get("state"):
            addr["addressRegion"] = e["state"]
        if e.get("country") in COUNTRY_CODES:
            addr["addressCountry"] = COUNTRY_CODES[e["country"]]
        venue = e.get("venue") if e.get("venue") not in (None, "", "Location on listing") else e["city"]
        ld["location"] = {"@type": "Place", "name": venue, "address": addr}
    cost = (e.get("cost") or "").lower()
    if cost.startswith("free"):
        ld["isAccessibleForFree"] = True
        ld["offers"] = {"@type": "Offer", "price": "0", "priceCurrency": "USD", "url": e.get("url") or BASE, "availability": "https://schema.org/InStock"}
    else:
        m = re.search(r"\$\s?(\d+(?:\.\d{2})?)", e.get("cost") or "")
        if m:
            ld["offers"] = {"@type": "Offer", "price": m.group(1), "priceCurrency": "USD", "url": e.get("url") or BASE, "availability": "https://schema.org/InStock"}
    return ld


def event_slug(e: dict) -> str:
    return (slug(e["title"])[:60].strip("-") or "event") + "-" + e["id"][:8]


def build_events(events: list[dict], state_names: dict, now: datetime, site: Path) -> list[str]:
    """One crawlable page per upcoming event, with Google's Event markup so it can show up in event search."""
    import json
    out = site / "event"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    import cards
    og = site / "og"
    shutil.rmtree(og, ignore_errors=True)
    esc = html.escape
    urls = []
    for x in events:
        if x["status"] == "cancelled":
            continue
        sl = event_slug(x)
        day, t = when(x)
        d0 = date.fromisoformat(x["start"][:10])
        place = "Online" if x.get("online") else ", ".join(v for v in dict.fromkeys([
            x.get("venue") if x.get("venue") not in (x["city"], "Location on listing") else "",
            x["city"] if x["city"] != "Location on listing" else "",
            state_names.get(x.get("state"), "") if x.get("state") else (x["country"] if x["country"] not in ("Unknown", "Online") else "")]) if v)
        where_short = "online" if x.get("online") else (x["city"] if x["city"] != "Location on listing" else x["country"])
        title = f"{x['title']} | {d0:%b} {d0.day}, {d0.year} | The Lineup"
        desc = (f"{x['title']} on {d0:%A, %B} {d0.day}" + (f", {where_short}" if where_short and where_short != "Unknown" else "")
                + f". {', '.join(TAG.get(t, t) for t in x['tags'])} event. " + (x.get("about") or "")[:110]).strip()
        ld = '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", **event_ld(x)}) + "</script>"
        st = x.get("state")
        back = (f'<a class="btn" href="/us/{slug(state_names[st])}/">More in {esc(state_names[st])}</a>' if st in state_names else "")
        body = (f'<p class="when" style="margin:0 0 8px"><b style="display:inline">{esc(day)}</b> · {esc(t)}</p>'
                f"<h1>{esc(x['title'])}</h1>"
                f'<p class="lede">{esc(place or "Location on listing")}'
                f'{" · " + esc(x["cost"]) if x.get("cost") and x["cost"] != "Check listing" else ""}</p>'
                + (f'<p class="lede">{esc(x["about"])}</p>' if x.get("about") else "")
                + ((f'<p class="lede" style="color:#ff7a6b;font-weight:600">Full on the organizer\'s page. Join the waitlist there.</p>'
                    if x["rsvp"]["full"] else f'<p class="lede" style="color:#ffb547">Only {x["rsvp"]["left"]} spots left. Grab one soon.</p>'
                    if x["rsvp"].get("left") is not None and x["rsvp"]["left"] <= 15 else '<p class="lede" style="color:#ffb547">Almost full.</p>'
                    if x["rsvp"].get("near") else f'<p class="lede" style="color:#ffb547">Almost full: {x["rsvp"]["going"]} of {x["rsvp"]["max"]} spots taken.</p>'
                    if x["rsvp"]["max"] and x["rsvp"]["going"] / x["rsvp"]["max"] >= 0.8 else "") if x.get("rsvp") else "")
                + (SQUAD_BOX if x["id"].startswith(SQUAD_EVENT) else "")
                + '<div class="cta">'
                + (f'<a class="btn btn--solid" href="{esc(x["url"])}" rel="noopener">Details and RSVP</a>' if x.get("url") else "")
                + f'<a class="btn" href="/e/{x["id"]}.ics">Add to calendar</a>{back}<a class="btn" href="/">All events</a></div>'
                + (f'<div id="going" data-event="{esc(x["id"])}" data-start="{esc(x["start"])}" data-state="{esc(st or "")}"></div>'
                   if not x.get("online") and st else "")
                + (f'<p class="meta" style="color:#7ee0a8">Likely CPE-eligible · about {x["cpe"]:g} hour{"s" if x["cpe"] != 1 else ""}. '
                   'Your cert body decides what counts, so keep your own record.</p>' if x.get("cpe") else "")
                + (f'<div id="cpe" data-event="{esc(x["id"])}" data-title="{esc(x["title"][:200])}" data-start="{esc(x["start"])}" '
                   f'data-hours="{x.get("cpe") or 1:g}" data-org="{esc(organizer(x))}" data-url="{esc(x.get("url") or "")}" '
                   f'data-where="{esc("Online" if x.get("online") else (place or ""))}"></div>')
                + f'<div class="tags">{" · ".join(TAG.get(t, t) for t in x["tags"])} · listed via {esc(x.get("source") or "")}</div>'
                + (f'<p class="meta">Good for: {" · ".join(TRACKS.get(t, t) for t in x["tracks"])}</p>' if x.get("tracks") else "")
                + FLAG.replace("__ID__", esc(x["id"]))
                + '<script src="/acct.js?v=9" defer></script>')
        (out / sl).mkdir(parents=True, exist_ok=True)
        img = ""
        if cards.make(og / f"{x['id'][:12]}.jpg", x["title"], f"{day} · {t}",
                      "Online" if x.get("online") else (place or "Location on listing"), " · ".join(TAG.get(g, g) for g in x["tags"])):
            img = f"{BASE}/og/{x['id'][:12]}.jpg"
        (out / sl / "index.html").write_text(page(title, desc[:300], f"{BASE}/event/{sl}/", body, ld, img))
        urls.append(f"{BASE}/event/{sl}/")
    build_static(site)
    return urls


TRACKS = {"cpe": "Earning CPEs", "beginner": "Beginner-friendly", "grc": "GRC, risk and audit", "blue": "SOC and blue team", "red": "Hacking and red team", "appsec": "AppSec", "cloud": "Cloud security", "ai": "AI security", "women": "Women in cyber", "leaders": "Leaders and CISOs"}
SB_URL, SB_KEY = "https://pwthxugduzlcceedxqwk.supabase.co", "sb_publishable_Xx5NcuHzeKpRc_D9l8eSOQ_t_sGck7r"
FLAG = ("""<details class="flag" style="margin:26px 0 0;color:var(--soft);font-size:.9rem"><summary style="cursor:pointer">Something wrong with this listing?</summary>
<form id="flag" style="margin-top:10px;display:grid;gap:8px;max-width:420px">
<select name="reason" required style="padding:.5rem;border-radius:8px;background:var(--card);color:var(--ink);border:1px solid var(--line)">
<option value="">What's wrong?</option><option value="cancelled">It's cancelled</option><option value="online">It's online, not in person</option>
<option value="wrong_place">Wrong city or venue</option><option value="wrong_time">Wrong date or time</option><option value="full">It's full</option>
<option value="not_cyber">Not a cyber, AI or IT event</option><option value="duplicate">Listed twice</option><option value="other">Something else</option></select>
<input name="note" maxlength="300" placeholder="Details (optional)" style="padding:.5rem;border-radius:8px;background:var(--card);color:var(--ink);border:1px solid var(--line)">
<button class="btn" type="submit" style="justify-self:start;cursor:pointer;background:transparent;color:var(--ink)">Send</button><span id="flag-msg"></span></form></details>
<script>document.getElementById("flag").onsubmit=function(ev){ev.preventDefault();var f=ev.target,m=document.getElementById("flag-msg");
if(!f.reason.value){m.textContent="Pick what's wrong.";return}f.querySelector("button").disabled=true;
fetch("SBURL/rest/v1/event_flags",{method:"POST",headers:{"apikey":"SBKEY","Content-Type":"application/json","Prefer":"return=minimal"},
body:JSON.stringify({event_id:"__ID__",reason:f.reason.value,note:f.note.value.trim()||null})}).then(function(r){
m.textContent=r.ok?"Thanks, we'll check it.":"Couldn't send that, try again later.";if(r.ok)f.reset();f.querySelector("button").disabled=false})};</script>"""
        .replace("SBURL", SB_URL).replace("SBKEY", SB_KEY))

PRIVACY = """<h1>Privacy</h1><p class="lede">Plain-English version. Last updated November 26, 2026.</p>
<h2>What we collect</h2><p>Browsing The Lineup needs no account. If you make one, we store your email, first and last name, role, experience level, optional company, which events you mark as going, and your connect requests, blocks and reports. We count visits anonymously: which page, which site sent you, and a note in your own browser so you're only counted once a day. No IP addresses, no tracking cookies, nothing that identifies you. We also use privacy-friendly analytics with no ad cookies. If you use "Near me", your location stays in your browser and is never sent to us.</p>
<h2>Who sees what</h2><p>Anyone can see how many people are going to an event. Only signed-in people who are also going can see who: first name, last initial, role and experience. Your email and full last name are shared only with someone after you both accept a connect request. Your company is shown only to connections, and only if you turn it on.</p>
<h2>Emails</h2><p>With an account you get sign-in links, and (if you leave them on) an email when someone wants to connect or accepts, plus a Monday email with your home state's events. Every email has a one-click unsubscribe, and you can change these any time on your account page.</p>
<h2>Where it lives</h2><p>Account data is stored with Supabase (our database provider). Emails are sent through Resend (our email provider). We don't sell or rent your data, and we don't share it with advertisers or recruiters.</p>
<h2>Your controls</h2><p>Edit your profile, un-mark going, block people or delete your account any time from your <a href="/account/">account page</a>. Deleting your account removes your data from our database right away (backups roll off within 30 days).</p>
<h2>Age</h2><p>Accounts are for people 18 and older.</p>
<h2>Contact</h2><p>Questions or data requests: use the report button in your account or the <a href="/submit/">contact form</a>.</p>"""

TERMS = """<h1>Terms</h1><p class="lede">Last updated November 26, 2026.</p>
<h2>What this is</h2><p>The Lineup lists events organized by other people. We don't organize, host, run or vouch for any event, organizer, venue or attendee. Details can be wrong or change; always check the organizer's page.</p>
<h2>Accounts</h2><p>You must be 18 or older. Use your real name. One account per person.</p>
<h2>Be decent</h2><p>Connect requests are for professional networking at events you're actually attending. No spam, selling, recruiting blasts, harassment, or contacting people who declined or blocked you. Don't scrape or bulk-collect other users' info. We can limit or remove accounts that break these rules, and report threats to the authorities.</p>
<h2>Meeting people</h2><p>You choose who you meet and you're responsible for your own safety. Meet in the public event space. Use Block and Report if anything feels off.</p>
<h2>No warranty</h2><p>The service is provided as is, without warranties. To the extent the law allows, The Lineup isn't liable for events, other users, or losses arising from using the site.</p>
<h2>Changes</h2><p>We may update these terms; the date above will change when we do.</p>"""


ORGANIZERS = """<h1>Run a cyber, AI or IT meetup? Get it in front of more people.</h1>
<p class="lede">The Lineup is a free map of cybersecurity, AI and IT meetups. Listing your group costs nothing and takes about a minute.</p>
<h2>What your group gets</h2>
<p>Your events show up on your state's page, on the live map, and in the Monday email people get for their state. Attendees can mark that they're going and connect with each other before the event, so newcomers walk in already knowing someone. Every event gets its own page and a share image that looks like an invite on LinkedIn.</p>
<h2>How to get listed</h2>
<p><b>On Meetup or Luma?</b> Send us your group link and we follow your calendar automatically, twice a day. New events, changes and cancellations update on their own. Nothing to keep in sync.</p>
<p><b>Somewhere else?</b> Submit a recurring meetup or a single event and we'll add it after a quick check.</p>
<div class="cta"><a class="btn btn--solid" href="/submit/">Add your group</a><a class="btn" href="/">See the map</a></div>
<h2>Our rules</h2>
<p>We only list events that are open to the public and actually about cyber, AI or IT. We link straight to your page for RSVPs, we don't sell tickets, and we never copy your attendee list. If something about your listing is wrong, use the "Something wrong with this listing?" link on its page and we'll fix it.</p>
<h2>Show it off (optional)</h2>
<p>Paste this on your group page or site:</p>
<pre style="white-space:pre-wrap;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px;font-size:.85rem">Find us and other local cyber meetups on The Lineup: https://thelineup.dev</pre>"""


def build_static(site: Path) -> None:
    for path, title, desc, body in [
        ("account", "Your account | The Lineup", "Sign in to mark events you're going to and connect with others going.",
         '<div id="account"><p class="lede">Loading…</p></div><script src="/acct.js?v=9" defer></script>'
         '<p class="meta"><a href="/privacy/">Privacy</a> · <a href="/terms/">Terms</a></p>'),
        ("unsubscribe", "Unsubscribe | The Lineup", "Stop emails from The Lineup.",
         '<h1>Email settings</h1><p class="lede" id="unsub">Working on it…</p><script src="/acct.js?v=9" defer></script>'
         '<p class="meta"><a href="/account/">Account</a> · <a href="/">All events</a></p>'),
        ("organizers", "List your meetup free | The Lineup", "Run a cybersecurity, AI or IT meetup? Get it on The Lineup's map, state pages and Monday email, free.", ORGANIZERS),
        ("admin", "Dashboard | The Lineup", "Private dashboard.",
         '<h1>Dashboard</h1><div id="admin"><p class="lede">Loading…</p></div>'
         '<style>.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:16px 0 26px}'
         '.kpi{border:1px solid var(--line);border-radius:10px;background:var(--card);padding:14px}.kpi b{display:block;font-size:1.8rem}'
         '.kpi span{color:var(--soft);font-size:.85rem}.kpi small{display:block;color:var(--acc);font-size:.78rem;margin-top:4px}'
         '.chart{width:100%;height:160px;fill:var(--acc)}.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:24px}'
         'table{width:100%;border-collapse:collapse;font-size:.88rem}td{padding:6px 0;border-top:1px solid var(--line)}td.num{text-align:right;color:var(--acc)}'
         '.muted{color:var(--dim);font-size:.82rem}.seg button{background:transparent;color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:4px 12px;margin-right:6px;cursor:pointer}'
         '.seg button[aria-pressed=true]{background:var(--acc);color:#17120a}</style><script src="/admin.js" defer></script>'),
        ("privacy", "Privacy | The Lineup", "What The Lineup collects and who can see it.", PRIVACY),
        ("terms", "Terms | The Lineup", "Rules for using The Lineup.", TERMS)]:
        (site / path).mkdir(parents=True, exist_ok=True)
        out = page(title, desc, f"{BASE}/{path}/", body)
        if path in ("admin", "unsubscribe"):  # keep private/utility pages out of search engines
            out = out.replace('<meta charset="utf-8">', '<meta charset="utf-8"><meta name="robots" content="noindex,nofollow">', 1)
        (site / path / "index.html").write_text(out)


def build(events: list[dict], state_names: dict, write_ics, now: datetime, site: Path) -> list[str]:
    """Write the state pages and feeds. Returns the page URLs for the sitemap."""
    import json
    live = [e for e in events if e["status"] != "cancelled" and not e.get("online") and e.get("country") == "United States" and e.get("state")]
    by_state: dict[str, list[dict]] = {}
    for e in live:
        by_state.setdefault(e["state"], []).append(e)

    for d in (site / "us", site / "feeds"):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    urls = [f"{BASE}/us/"]
    e = html.escape

    for st, evs in by_state.items():
        name = state_names.get(st, st)
        evs.sort(key=lambda x: (x["start"][:10], x["start"]))
        (site / "feeds" / f"{st.lower()}.ics").write_text(write_ics(evs, now))
        app = f"/?country=United%20States&state={st}"
        feed = f"{BASE}/feeds/{st.lower()}.ics"
        webcal = feed.replace("https:", "webcal:")
        rows, month = [], ""
        for x in evs:
            d = date.fromisoformat(x["start"][:10])
            m = f"{d:%B %Y}"
            if m != month:
                rows.append(f"<h2>{m}</h2>")
                month = m
            day, t = when(x)
            where = ", ".join(v for v in dict.fromkeys([x.get("venue") if x.get("venue") not in (x["city"], "Location on listing") else "", x["city"]]) if v and v != "Location on listing")
            title = f'<a href="/event/{event_slug(x)}/">{e(x["title"])}</a>'
            rows.append(f'<article class="ev"><div class="when"><b>{e(day)}</b>{e(t)}</div><div><h3>{title}</h3>'
                        f'<p class="meta">{e(where)}{" · " + e(x["cost"]) if x.get("cost") and x["cost"] != "Check listing" else ""}</p>'
                        f'<div class="tags">{" · ".join(TAG.get(t, t) for t in x["tags"])}</div></div></article>')
        cities = sorted({x["city"] for x in evs if x["city"] != "Location on listing"}, key=lambda c: -sum(1 for y in evs if y["city"] == c))[:6]
        title = f"Cybersecurity, AI and IT meetups in {name} | The Lineup"
        desc = (f"{len(evs)} upcoming cybersecurity, AI and IT meetups, chapter meetings and conferences in {name}"
                f"{' including ' + ', '.join(cities[:4]) if cities else ''}. Updated every day.")
        ld = '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": [event_ld(x) for x in evs[:40]]}) + "</script>"
        body = (f"<h1>Cyber, AI and IT meetups in {e(name)}</h1>"
                f'<p class="lede">{len(evs)} upcoming in-person events{(" in " + e(", ".join(cities))) if cities else ""}, pulled from Meetup groups, chapter calendars and conference lists. Updated {now:%b} {now.day}.</p>'
                f'<div class="cta"><a class="btn btn--solid" href="{app}">See what you can make after work</a>'
                f'<a class="btn" href="{webcal}">Subscribe to {e(name)} only</a>'
                f'<a class="btn" href="https://calendar.google.com/calendar/r?cid={quote(webcal, safe="")}" rel="noopener">Add to Google Calendar</a>'
                f'<a class="btn" href="/us/">All states</a></div>' + join_box(st, name, len(evs)) + "".join(rows))
        p = site / "us" / slug(name)
        p.mkdir(parents=True, exist_ok=True)
        (p / "index.html").write_text(page(title, desc, f"{BASE}/us/{slug(name)}/", body, ld))
        urls.append(f"{BASE}/us/{slug(name)}/")

    items = "".join(f'<li><a href="/us/{slug(state_names.get(st, st))}/">{e(state_names.get(st, st))}<span>{len(v)}</span></a></li>'
                    for st, v in sorted(by_state.items(), key=lambda kv: state_names.get(kv[0], kv[0])))
    body = (f"<h1>Cyber, AI and IT meetups by state</h1>"
            f'<p class="lede">{len(live)} upcoming in-person events across {len(by_state)} states. Pick yours for the full list and a calendar feed with just your state.</p>'
            f'<ul class="states">{items}</ul>')
    (site / "us" / "index.html").write_text(page("Cybersecurity, AI and IT meetups by US state | The Lineup",
                                                 f"Upcoming cybersecurity, AI and IT meetups in {len(by_state)} US states, updated every day.",
                                                 f"{BASE}/us/", body))
    return urls
