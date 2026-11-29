"""Private traffic report emailed to the site owner (REPORT_TO). Visitors per day / week / month, page views,
top pages and where people came from. Numbers only: no IPs, no cookies, nothing about individual visitors."""
import os, sys
from datetime import date
from html import escape as E
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mailer


def chg(now, before):
    if not before:
        return "" if not now else " (new)"
    d = round(100 * (now - before) / before)
    return f" ({'+' if d >= 0 else ''}{d}%)"


def main():
    to = os.environ.get("REPORT_TO", "").strip()
    if not to:
        print("traffic: REPORT_TO not set, skipping"); return
    t = mailer.rpc("traffic_summary") or {}
    monthly = "--monthly" in sys.argv
    rows = lambda items, k: "".join(f'<tr><td style="padding:4px 0;border-top:1px solid #232a32">{E(str(i[k]))}</td>'
                                    f'<td style="padding:4px 0;border-top:1px solid #232a32;text-align:right;color:#ffb547">{i["views"]}</td></tr>' for i in items) or "<tr><td>None yet</td></tr>"
    daily = "".join(f'<tr><td style="padding:3px 0">{E(d["day"])}</td><td style="text-align:right">{d["visitors"]}</td><td style="text-align:right;color:#9aa7b4">{d["views"]}</td></tr>'
                    for d in (t.get("daily") or [])[-14:])
    big = lambda label, v, sub: (f'<td style="padding:10px;border:1px solid #232a32;border-radius:8px"><div style="font-size:26px;font-weight:700">{v}</div>'
                                 f'<div style="color:#9aa7b4;font-size:12px">{label}</div><div style="color:#ffb547;font-size:12px">{sub}</div></td>')
    inner = (f'<table style="width:100%;border-spacing:8px"><tr>'
             + big("visitors yesterday", t.get("visitors_yesterday", 0), f'today so far: {t.get("visitors_today", 0)}')
             + big("visitors this week", t.get("visitors_this_week", 0), "last week: " + str(t.get("visitors_last_week", 0)) + chg(t.get("visitors_this_week", 0), t.get("visitors_last_week", 0)))
             + big("visitors this month", t.get("visitors_this_month", 0), "last month: " + str(t.get("visitors_last_month", 0)))
             + "</tr></table>"
             + f'<p style="color:#9aa7b4;font-size:13px">Page views: {t.get("views_today", 0)} today · {t.get("views_7d", 0)} last 7 days · {t.get("views_30d", 0)} last 30 days</p>'
             + '<h3 style="font-size:15px;margin:18px 0 6px">Last 14 days</h3><table style="width:100%;font-size:13px">'
             + '<tr style="color:#7d8996"><td>day</td><td style="text-align:right">visitors</td><td style="text-align:right">views</td></tr>' + daily + "</table>"
             + '<h3 style="font-size:15px;margin:18px 0 6px">Top pages (7 days)</h3><table style="width:100%;font-size:13px">' + rows(t.get("top_pages_7d") or [], "path") + "</table>"
             + '<h3 style="font-size:15px;margin:18px 0 6px">Where they came from (7 days)</h3><table style="width:100%;font-size:13px">' + rows(t.get("top_sources_7d") or [], "ref") + "</table>"
             + '<p style="margin-top:18px"><a href="https://thelineup.dev/admin/" style="color:#ffb547">Open your dashboard</a></p>')
    subj = (f"Lineup monthly traffic: {t.get('visitors_last_month', 0)} visitors last month" if monthly
            else f"Lineup weekly traffic: {t.get('visitors_last_week', 0)} visitors last week")
    html = mailer.shell(subj, inner, "https://thelineup.dev/account/", "Private report for the site owner only.")
    text = (f"Visitors yesterday {t.get('visitors_yesterday', 0)}, this week {t.get('visitors_this_week', 0)}, this month {t.get('visitors_this_month', 0)}. "
            f"Page views 7d {t.get('views_7d', 0)}. Dashboard: https://thelineup.dev/admin/")
    if mailer.DRY:
        print(subj); print(text); return
    mailer.http("https://api.resend.com/emails", {"from": mailer.FROM, "to": [to], "subject": subj, "html": html, "text": text},
                {"Authorization": f"Bearer {mailer.env('RESEND_API_KEY')}"})
    print("traffic: sent")


if __name__ == "__main__":
    if not (mailer.env("SUPABASE_URL") and mailer.env("SUPABASE_SERVICE_KEY") and (mailer.env("RESEND_API_KEY") or mailer.DRY)):
        print("traffic: not configured, skipping"); sys.exit(0)
    main()
