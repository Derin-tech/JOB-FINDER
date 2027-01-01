import html
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import quote

import company
import match

APP = "http://127.0.0.1:5000"

CATEGORIES = [
    ("AI / ML", r"ai|ml|machine learning|deep learning|llm|nlp|computer vision|gen ?ai|applied scien\w*|research"),
    ("Data", r"data|analytics"),
    ("Frontend / Web", r"front[ -]?end|web|ui engineer"),
    ("Backend", r"back[ -]?end"),
    ("Full stack", r"full[ -]?stack"),
    ("Mobile", r"android|ios|mobile"),
    ("DevOps / Cloud", r"devops|cloud|sre|infrastructure|platform"),
    ("Security", r"security"),
    ("QA / Testing", r"qa|quality|test|sdet"),
    ("Software Engineering", r"software|sde|swe|developer|dev|engineer|engineering|programmer"),
]
NOT_TECH = (r"\b(sales|marketing|recruit\w*|hr|finance|legal|mechanical|civil|electrical|"
            r"hardware|asic|fpga|antenna|radar|rf|electronics|manufacturing|aerospace|propulsion|thermal|cooling|structural|"
            r"industrial|chemical|physical design|loss prevention|operations engineer|tech ops|annotat\w*|talent hub|rater|evaluator|data collection|ai data specialist|data training|ai train(er|ing)|data entry|data collector|tutor|teacher|data cent(er|re)|supply chain)\b")
# Most jobs in one email, by match. The rest wait for the next day.
LIMITS = {"eligible": 8, "almost": 6, "check": 3}
CAREERS = {
    "Google": "https://www.google.com/about/careers/applications/jobs/results/",
    "Microsoft": "https://careers.microsoft.com/",
    "Meta": "https://www.metacareers.com/jobs/",
    "Apple": "https://jobs.apple.com/",
}


def category(title):
    if re.search(NOT_TECH, title, re.I):
        return None
    for name, pattern in CATEGORIES:
        if re.search(rf"\b({pattern})\b", title, re.I):
            return name
    return None


def bars(title, rows, total):
    out = f'<h3 style="color:#111827;margin:22px 0 8px">{title}</h3>'
    for name, count in rows:
        pct = round(100 * count / total) if total else 0
        out += (f'<div style="font-size:13px;color:#374151">{name}: <b>{count}</b> ({pct}%)</div>'
                f'<div style="background:#e5e7eb;border-radius:6px;margin:3px 0 9px">'
                f'<div style="background:#4f46e5;height:10px;border-radius:6px;width:{max(pct, 1)}%"></div></div>')
    return out


def trends(tech):
    if not tech:
        return ""
    roles = Counter(j["category"] for j in tech)
    described = [(j, match.skills_in(match.plain(j["text"]))) for j in tech if j["text"]]
    skills = Counter(s for _, found in described for s in found)
    out = bars("📊 Most wanted roles", roles.most_common(5), len(tech))
    out += bars("🔥 Skills that matter most", skills.most_common(5), len(described))
    out += '<h3 style="color:#111827">🧭 Top skills by role</h3>'
    for role, _ in roles.most_common(3):
        c = Counter(s for j, found in described if j["category"] == role for s in found)
        top = ", ".join(s for s, _ in c.most_common(5)) or "not enough data"
        out += f'<p style="font-size:13px;color:#374151"><b>{role}:</b> {top}</p>'
    if skills:
        first = ", ".join(s for s, _ in skills.most_common(3))
        out += (f'<p style="font-size:14px;color:#111827"><b>Takeaway:</b> {first} '
                f'appear most across {len(described)} job descriptions.</p>')
    return out + ('<p style="font-size:11px;color:#9ca3af">Based on all early-career tech openings '
                  'fetched today in the places you chose. Not the whole market.</p>')


COLOURS = {"eligible": "#047857", "almost": "#b45309", "stretch": "#6b7280", "check": "#4338ca", "blocked": "#b91c1c"}


def card(j):
    e = html.escape
    lines = ""
    if j["have"]:
        lines += f'<div style="font-size:12px;color:#047857">You have: {e(", ".join(j["have"][:6]))}</div>'
    for text in (["Missing: " + ", ".join(j["missing"])] if j["missing"] else []) + j["gaps"]:
        lines += f'<div style="font-size:12px;color:#b45309">{e(text)}</div>'
    for text in j["notes"][:1]:
        lines += f'<div style="font-size:12px;color:#6b7280">{e(text)}</div>'
    for text in j["warnings"]:
        lines += f'<div style="font-size:12px;color:#b91c1c">⚠ {e(text)}</div>'
    return (f'<div style="background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:12px;margin-bottom:8px">'
            f'<a href="{e(j["link"])}" style="color:#312e81;font-weight:bold;text-decoration:none">{e(j["title"])}</a>'
            f'<div style="font-size:12px;color:#6b7280">{e(j["employer"])} · {e(j["location"][:60])} · {e(j["level"])}</div>'
            f'<div style="font-size:12px;color:#111827;margin:3px 0"><b>{company.LABELS[j["tier"]]}</b> · {e("💰 " + j["pay"][:80] if j["pay"] else "Pay not stated")}</div>'
            f'{lines}<div style="margin-top:8px;font-size:13px"><a href="{APP}/job?link={quote(j["link"], safe="")}" '
            f'style="color:#4f46e5;font-weight:bold">Should I apply? Tailor my resume →</a></div></div>')


def unlock_box(early):
    rows = match.unlocks(early)
    if not rows:
        return ""
    items = "".join(f"<li><b>{html.escape(s)}</b>: {n} more job{'s' * (n > 1)}</li>" for s, n in rows)
    return ('<div style="background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:12px;margin:14px 0;font-size:13px">'
            f'<b>Learn one skill, become eligible for more</b><ul style="margin:6px 0;padding-left:20px">{items}</ul></div>')


def varied(group, each=2):
    """Best first, but at most two jobs per company before any company gets a third."""
    used, first, rest = Counter(), [], []
    for j in group:
        used[j["company"]] += 1
        (first if used[j["company"]] <= each else rest).append(j)
    return first + rest


def pick(new, has_profile):
    """The jobs for today's email."""
    if not has_profile:
        return varied(new)[:10]
    return [j for status, limit in LIMITS.items() for j in varied([x for x in new if x["status"] == status])[:limit]]


SEARCHES = {  # These sites do not allow automated reading, so they get a ready-made search instead.
    "LinkedIn": "https://www.linkedin.com/jobs/search/?keywords=software%20intern&location=India&f_JT=I&f_TPR=r604800",
    "Internshala": "https://internshala.com/internships/computer-science-internship/",
    "Unstop": "https://unstop.com/internships",
    "Wellfound": "https://wellfound.com/role/l/software-engineer/india",
    "Naukri": "https://www.naukri.com/software-internship-jobs",
    "Instahyre": "https://www.instahyre.com/search-jobs/",
    "Cutshort": "https://cutshort.io/jobs",
}


def email_page(shown, early, companies, failed, has_profile):
    sections = ""
    titles = {"eligible": "You are eligible", "almost": "You are almost eligible", "check": "Check these yourself"}
    for status, title in titles.items():
        group = [j for j in shown if j["status"] == status]
        if group:
            sections += f'<h3 style="color:{COLOURS[status]}">{title if has_profile else "New early-career jobs"}</h3>'
            sections += "".join(card(j) for j in group)
    links = " · ".join(f'<a href="{url}">{name}</a>' for name, url in (SEARCHES | CAREERS).items())
    count = Counter(j["status"] for j in early)
    numbers = (f'<b>{count["eligible"]}</b> you fit · <b>{count["almost"]}</b> almost · ' if has_profile else "")
    setup = "" if has_profile else ('<p style="background:#fef3c7;padding:10px;border-radius:8px;font-size:13px">No profile yet, so nothing is '
                                    'matched to you. Add the PROFILE_JSON secret (see the README).</p>')
    return f"""<div style="background:#f3f4f6;padding:16px;font-family:Segoe UI,Arial,sans-serif">
<div style="max-width:600px;margin:auto">
<div style="background:#312e81;color:#fff;border-radius:14px;padding:22px">
<div style="font-size:22px;font-weight:bold">🚀 Your job radar</div>
<div style="color:#c7d2fe">{date.today():%d %B %Y}</div>
<p>{numbers}<b>{len(early)}</b> open early-career jobs · <b>{companies}</b> feeds</p>
<div style="font-size:13px">Today's best matches are below. 📎 all_jobs.html has everything, with search and filters.</div></div>
{setup}{sections or '<p>No new matches today.</p>'}
{unlock_box(early)}
{trends(early)}
<p style="font-size:13px">Sites this cannot read, open them yourself: {links}. Found one you like? Paste it into <b>Add a job</b> in the app.</p>
<p style="font-size:11px;color:#9ca3af">The "Should I apply?" links open the app on your own computer, so start it first (start.bat).
Matching is automatic and can be wrong; read the posting before you apply. Feeds that failed: {len(failed)}.</p>
</div></div>"""


def rows_for_page(early):
    keys = ("title", "company", "location", "link", "category", "level", "status", "have", "missing",
            "gaps", "blockers", "notes", "bonus", "countries", "remote", "score", "employer", "tier", "pay", "warnings")
    for j in early:
        if "tier" not in j:  # saved before company details existed
            company.describe(j, match.plain(j["text"]))
    return [{k: j[k] for k in keys} | {"new": j.get("new", False), "state": j.get("state", ""),
                                       "advice": match.advice(j)} for j in early]


def full_page(early):
    page = (Path(__file__).parent / "templates" / "list.html").read_text(encoding="utf-8")
    data = json.dumps({"jobs": rows_for_page(early), "labels": match.LABELS, "tiers": company.LABELS, "app": APP}).replace("<", "\\u003c")
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>All jobs</title><body style="max-width:900px;margin:auto;padding:16px">'
            '<h2>All jobs</h2>' + page.replace("__DATA__", data) + "</body></html>")
