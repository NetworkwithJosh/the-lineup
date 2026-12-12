"""Send a few outreach emails per weekday from The Lineup's own address.

Sends up to PER_RUN 'pending' contacts from outreach.json, marks them 'sent' with the date, and
the workflow commits the file back so nobody is ever emailed twice. Replies go to hello@thelineup.dev,
which forwards privately to the owner.

  python scraper/outreach.py           # send the next batch
  python scraper/outreach.py --test    # send one sample of each kind to REPORT_TO only
  python scraper/outreach.py --dry     # print what would be sent
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import mailer

HERE = Path(__file__).resolve().parent
QUEUE = HERE / "outreach.json"
PER_RUN = 3
REPLY_TO = "hello@thelineup.dev"
SITE = "https://thelineup.dev"


def message(c):
    if c.get("subject") and c.get("body"):     # hand-written email for this contact
        return c["subject"], c["body"]
    name = c["name"]
    if c["kind"] == "school":
        subject = "Free resource for your cyber students: local meetups in one place"
        body = (f"Hi {name} team,\n\n"
                f"I run The Lineup ({SITE}), a free site that collects cybersecurity, AI and IT meetups "
                "by city and state and updates them every day. Students can see what's happening near campus "
                "this week, filter for beginner-friendly events, and get a short weekly email for their state.\n\n"
                "Local meetups are one of the most reliable ways students land internships and first security jobs, "
                "but the events are scattered across Meetup, Eventbrite, ISACA and ISC2 chapter sites and more. "
                "This puts them in one place.\n\n"
                "Would you consider adding it to your student resources, or passing it along to your cybersecurity "
                f"students and club? The New York and New Jersey listings are here: {SITE}\n\n"
                "If your center or club hosts events that are open to the public, reply with a calendar link and "
                "I'll add them so more people find them.\n\n")
    elif c.get("listed"):
        subject = f"Your {name} events are on The Lineup"
        body = (f"Hi {name} team,\n\n"
                f"Quick heads-up: your events are listed on The Lineup ({SITE}), a free site that collects "
                "cybersecurity, AI and IT meetups by city and state, updated daily. Nothing for you to do; "
                "they pull in automatically.\n\n"
                "Two things:\n"
                "1. If anything looks wrong (time, place, a cancellation), reply and I'll fix it.\n"
                "2. If you'd like more people at your events, feel free to share the site with your members. "
                "People can mark that they're going and connect with each other before the event.\n\n"
                "Appreciate you running this for the community.\n\n")
    else:
        subject = f"Free listing for {name} events"
        body = (f"Hi {name} team,\n\n"
                f"I run The Lineup ({SITE}), a free site that collects cybersecurity, AI and IT meetups by city "
                "and state, updated daily. People use it to find local events and connect with others going.\n\n"
                f"I'd love to list {name}'s events that are open to the public. If you reply with a calendar link "
                "(Meetup, Eventbrite, Luma, an iCal feed or just your events page), I'll add it and it updates "
                "automatically from then on. It's free and there's nothing to maintain.\n\n"
                "And if it's useful to your members, feel free to share it.\n\n")
    body += "Thanks,\nThe Lineup\n\n--\nNot interested? Reply \"stop\" and you won't hear from us again."
    return subject, body


def send(to, subject, body):
    # Plain text only: it reads like a person wrote it, and formatted mail reads like marketing.
    msg = {"from": mailer.FROM, "to": [to], "reply_to": REPLY_TO, "subject": subject, "text": body}
    return mailer.http("https://api.resend.com/emails", msg, {"Authorization": f"Bearer {mailer.env('RESEND_API_KEY')}"})


def main():
    data = json.loads(QUEUE.read_text())
    first = not data.get("test_sent")
    if "--test" in sys.argv or first:   # the very first run only sends previews to the owner
        to = mailer.env("REPORT_TO")
        seen = set()
        for c in data["contacts"]:
            key = (c["kind"] == "school", bool(c.get("listed")))
            if key in seen:
                continue
            seen.add(key)
            s, b = message(c)
            if "--dry" in sys.argv:
                print(f"[preview to owner] {s}\n\n{b}\n"); continue
            send(to, "[TEST] " + s, f"(Would go to: {c['name']})\n\n" + b)
            print("test sent:", c["name"])
        if first and "--dry" not in sys.argv:
            data["test_sent"] = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
            QUEUE.write_text(json.dumps(data, indent=2) + "\n")
        return
    if datetime.now(ZoneInfo("America/New_York")).weekday() >= 5 and "--force" not in sys.argv and not data.get("send_weekend"):
        print("weekend, skipping"); return
    todo = [c for c in data["contacts"] if c.get("status") == "pending"][:data.get("batch_size", PER_RUN)]
    for c in todo:
        s, b = message(c)
        if "--dry" in sys.argv:
            print(f"--- to {c['to']}\nSubject: {s}\n\n{b}\n"); continue
        try:
            send(c["to"], s, b)
            c["status"], c["sent"] = "sent", datetime.now(ZoneInfo("America/New_York")).date().isoformat()
            print("sent:", c["name"])
        except Exception as exc:
            c["status"], c["error"] = "error", str(exc)[:200]
            print("failed:", c["name"], exc, file=sys.stderr)
    if "--dry" not in sys.argv:
        QUEUE.write_text(json.dumps(data, indent=2) + "\n")
    print(len([c for c in data["contacts"] if c.get("status") == "pending"]), "still pending")


if __name__ == "__main__":
    main()
