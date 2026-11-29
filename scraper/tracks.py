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
