"""Career tracks: who an event is good for. Rule-based on the event's title, blurb and the group running it.
Conservative on purpose: a track is only added when the words clearly say so, so filters don't fill with noise."""
import re

RULES = [
    ("beginner", r"\b(beginners?|newcomers?|new to (cyber|security|tech)|intro(duction)? to|101|students?|career (fair|night|change|changers?|switch)|"
                 r"entry[- ]level|break(ing)? into|first[- ]timers?|mentor(ship|ing)?|job seekers?|resume|getting started|no experience|all levels)\b"),
    ("grc", r"\b(grc|governance|risk management|compliance|audit(ors?|ing)?|isaca|nist|iso ?27001|soc ?2|hipaa|pci|privacy|cmmc|fedramp|third[- ]party risk|vendor risk)\b"),
    ("blue", r"\b(soc|blue team|incident response|dfir|forensics|threat hunt(ing)?|detection|siem|threat intel(ligence)?|cti|purple team|malware analysis|splunk|sentinel)\b"),
    ("red", r"\b(red team|pen ?test(ing|ers?)?|ctf|capture the flag|bug bounty|exploit(s|ation)?|offensive|hack the box|htb|tryhackme|lockpick(ing)?|2600|def ?con|dc\d{3}|hackers?|ethical hack\w*)\b"),
    ("cloud", r"\b(cloud security|cloud|aws|azure|gcp|kubernetes|k8s|devsecops|container security|csa)\b"),
    ("appsec", r"\b(owasp|appsec|application security|secure (code|coding)|product security|api security|supply chain security|sbom)\b"),
    ("ai", r"\b(ai security|llm security|securing ai|ai red team|prompt injection|ai governance|responsible ai|ai risk|agentic security|ai safety)\b"),
    ("women", r"\b(women|wicys|wisp|ladies|girls who|womxn|she ?secures|leading cyber ladies)\b"),
    ("leaders", r"\b(ciso|cisos|executive|leadership|leaders|board|c-suite|vciso)\b"),
]
RULES = [(k, re.compile(rx, re.I)) for k, rx in RULES]


def classify(e: dict) -> list:
    text = f'{e.get("title", "")} {e.get("about", "")} {e.get("source", "")}'
    out = [k for k, rx in RULES if rx.search(text)]
    # "cloud" alone in an AI or IT group is noise; keep it only for cyber events
    if "cloud" in out and "cyber" not in e.get("tags", []):
        out.remove("cloud")
    return out


# ---------------- CPE: is this the kind of event certified people can usually claim? ----------------
# ISACA counts chapter meetings and other professional meetings/education; ISC2 counts education tied to the
# domains. We only say "likely": the cert body decides. Rule: there has to be teaching (a talk, workshop,
# training, conference, chapter meeting), and it can't be a purely social night.
CPE_EDU = re.compile(
    r"\b(chapter (meeting|event|luncheon|dinner)|monthly meeting|talks?|presentations?|presenters?|speakers?|keynotes?|"
    r"workshops?|trainings?|seminars?|webinars?|conferences?|con\b|summit|symposium|panel( discussion)?|lectures?|"
    r"sessions?|briefings?|deep dive|hands[- ]on|labs?|bootcamp|course|class(es)?|lunch (and|&) learn|fireside|"
    r"tabletop|cpe|cpes|education|learn(ing)? about|demo(s)?|case study|forum|bsides)\b", re.I)
CPE_ORG = re.compile(r"\b(isaca|isc2|\(isc\)2|issa|owasp|cloud security alliance|csa |infragard|wicys|bsides|iapp|ciso|sans)\b", re.I)
CPE_SOCIAL = re.compile(r"\b(happy hour|mixer|social|drinks|holiday party|party|game night|open house|hangout|coffee|"
                        r"brunch|meet ?(&|and) ?greet|networking night|bar night|pub|board games?|watch party|co-?working|"
                        r"coding night|hack night|study group|office hours|fixing session|repair|gala|woodworking|sewing|"
                        r"3d print\w*|soldering|knitting|members only|leaders only|2600)\b", re.I)
CPE_NEVER = re.compile(r"\b(woodworking|sewing|knitting|fixing session|fixer'?s collective|repair caf[eé]|3d print\w*|"
                       r"google ads|ad spend|marketing|real estate|crypto trading|members only|leaders only|gala|party|rave)\b", re.I)
CPE_STRONG = re.compile(r"\b(talks?|speakers?|presentations?|presenting|keynotes?|workshops?|trainings?|panel|cpes?|"
                        r"webinars?|seminars?|chapter meeting|lecture)\b", re.I)


def cpe(e: dict):
    """(likely, hours). hours is a rough estimate from the listed times; at least 1, at most 8 per day."""
    title = e.get("title", "")
    text = f'{title} {e.get("about", "")} {e.get("source", "")}'
    if CPE_NEVER.search(title):
        return False, 0
    social = CPE_SOCIAL.search(title)
    edu = (CPE_EDU.search(title) or CPE_STRONG.search(e.get("about", ""))
           or e.get("kind") in ("Conference", "Summit", "Virtual summit", "Virtual conference"))
    org = CPE_ORG.search(text)
    if not (edu or org) or (social and not CPE_EDU.search(title)):
        return False, 0
    if "cyber" not in e.get("tags", []) and not org:
        return False, 0          # AI/IT-only events rarely map to security cert domains
    from datetime import datetime
    hours = 1.0
    try:
        s, f = e.get("start", ""), e.get("end", "")
        if len(s) > 10 and len(f) > 10:
            a, b = datetime.fromisoformat(s.replace("Z", "+00:00")), datetime.fromisoformat(f.replace("Z", "+00:00"))
            days = max(1, (b.date() - a.date()).days + 1)
            span = (b - a).total_seconds() / 3600
            hours = min(span if days == 1 else 8 * days, 8 * days)
        elif e.get("allDay") and s and f:
            days = max(1, (datetime.fromisoformat(f[:10]) - datetime.fromisoformat(s[:10])).days + 1)
            hours = 6.0 * min(days, 5)
    except Exception:
        pass
    try:   # a listing open for weeks (a submission window, an on-demand series) isn't weeks of attendance
        if (datetime.fromisoformat(e["end"][:10]) - datetime.fromisoformat(e["start"][:10])).days > 5:
            hours = 1.0
    except Exception:
        pass
    hours = max(1.0, min(round(hours * 2) / 2, 40.0))
    return True, hours
