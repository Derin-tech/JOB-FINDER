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
LIST = (Path(__file__).parent / "templates" / "list.html").read_text(encoding="utf-8")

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
# Software jobs, whatever team or industry the rest of the title names.
SOFTWARE = (r"\b(software (engineer|developer)s?|software (engineering|development) (intern|trainee|graduate|apprentice)\w*|sde|swe|"
            r"(back|front)[ -]?end (engineer|developer)|full[ -]?stack (engineer|developer)|web developer|(machine learning|ml|ai|data) engineer|data (scientist|analyst))\b")
OTHER_FIELD = (r"\b(sales|marketing|recruit\w*|hr|finance|legal|mechanical|civil|electrical|"
            r"hardware|asic|fpga|antenna|radar|rf|electronics|manufacturing|aerospace|propulsion|thermal|cooling|structural|"
            r"industrial|chemical|physical design|loss prevention|operations engineer|tech ops|data cent(er|re)|supply chain)\b")
NEVER = (r"\b(recruiters?|recruitment|sales (engineer|representative|manager|executive)|annotat\w*|talent hub|rater|evaluator|data collection|ai data specialist|data training|ai train(er|ing)|data entry|data collector|tutor|teacher|test job|mapping test)\b")
# Most jobs in one email, by match. The rest wait for the next day.
LIMITS = {"eligible": 8, "almost": 6, "check": 3}
CAREERS = {
    "Google": "https://www.google.com/about/careers/applications/jobs/results/",
    "Microsoft": "https://careers.microsoft.com/",
    "Meta": "https://www.metacareers.com/jobs/",
    "Apple": "https://jobs.apple.com/",
}


def category(title):
    if re.search(NEVER, title, re.I) or re.search(OTHER_FIELD, title, re.I) and not re.search(SOFTWARE, title, re.I):
        return None
    for name, pattern in CATEGORIES:
        if re.search(rf"\b({pattern})\b", title, re.I):
            return name
    return None


COLOURS = {"eligible": "#047857", "almost": "#b45309", "stretch": "#6b7280", "check": "#4338ca", "blocked": "#b91c1c"}
# Chart colours, in this order, were checked for colour-blind readers. Each match keeps its colour everywhere.
CHART = {"eligible": "#257de0", "almost": "#f47230", "check": "#00b894", "stretch": "#f2a600", "blocked": "#ee7fac"}
FONT = "font-family:Segoe UI,Roboto,Helvetica,Arial,sans-serif"


def app_link(j):
    """The feed lets the app fetch a job that its own last search did not have."""
    return f"{APP}/job?link={quote(j['link'], safe='')}" + (f"&feed={quote(j['feed'], safe='')}" if j.get("feed") else "")


def top_skills(early):
    """[(skill, jobs)], and how many jobs had a description to count in."""
    described = [match.skills_in(match.plain(j["text"])) for j in early if j["text"]]
    return Counter(s for found in described for s in found).most_common(6), len(described)


def split_bar(counts):
    """One bar split by match, with a legend. Tables, because mail apps ignore modern CSS."""
    total = sum(counts.values())
    if not total:
        return ""
    used = [s for s in CHART if counts[s]]
    cells = "".join(f'<td width="{max(2, round(100 * counts[s] / total))}%" bgcolor="{CHART[s]}" '
                    f'style="height:14px;font-size:0;line-height:0;border-right:2px solid #ffffff">&nbsp;</td>' for s in used)
    legend = " ".join(f'<span style="white-space:nowrap;margin-right:12px"><span style="color:{CHART[s]}">&#9632;</span> '
                      f'{match.LABELS[s]} <b>{counts[s]}</b></span>' for s in used)
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cells}</tr></table>'
            f'<div style="font-size:12px;color:#374151;margin-top:8px;line-height:1.8">{legend}</div>')


def box(title, body):
    return (f'<div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:16px;padding:18px;margin:14px 0">'
            f'<div style="font-size:16px;font-weight:700;color:#111827;margin-bottom:10px">{title}</div>{body}</div>')


def trends(early):
    skills, described = top_skills(early)
    if not skills:
        return ""
    out = ""
    for name, count in skills:
        width = max(2, round(100 * count / described))
        out += (f'<tr><td width="34%" style="font-size:13px;color:#374151;padding:4px 8px 4px 0">{html.escape(name)}</td><td>'
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td width="{width}%" bgcolor="#257de0" '
                f'style="height:10px;font-size:0;border-radius:0 4px 4px 0">&nbsp;</td><td style="font-size:0">&nbsp;</td></tr></table></td>'
                f'<td width="44" align="right" style="font-size:13px;color:#111827"><b>{count}</b></td></tr>')
    return box("🔥 Skills these jobs ask for", f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{out}</table>'
               f'<div style="font-size:12px;color:#6b7280;margin-top:8px">Number of jobs, out of {described} with a description. '
               'Only the jobs found for you, not the whole market.</div>')


def pill(text, colour, back):
    return (f'<span style="display:inline-block;background:{back};color:{colour};font-size:12px;border-radius:20px;'
            f'padding:3px 10px;margin:0 4px 5px 0">{html.escape(text)}</span>')


def card(j, best=False, page=""):
    """page: the job's place on the website, if there is one."""
    e = html.escape
    chips = "".join(pill("✓ " + s, "#065f46", "#d1fae5") for s in j["have"][:6])
    chips += "".join(pill("Learn " + s, "#92400e", "#fef3c7") for s in j["missing"][:4])
    lines = "".join(f'<div style="font-size:12px;color:{colour};margin-top:3px">{e(text)}</div>' for colour, texts in
                    (("#92400e", j["gaps"]), ("#6b7280", j["notes"][:1]), ("#b91c1c", ["⚠ " + w for w in j["warnings"]])) for text in texts)
    ribbon = ('<div style="font-size:12px;font-weight:700;color:#6d28d9;margin-bottom:6px">🏆 TODAY\'S TOP PICK</div>' if best else "")
    edge = "2px solid #8b5cf6" if best else "1px solid #e5e7eb"
    return (f'<div style="background:#ffffff;border:{edge};border-radius:16px;padding:18px;margin-bottom:12px">{ribbon}'
            f'<a href="{e(j["link"])}" style="color:#1e1b4b;font-size:17px;font-weight:700;text-decoration:none">{e(j["title"])}</a>'
            f'<div style="font-size:13px;color:#4b5563;margin:4px 0">{e(j["employer"])} · {e(j["location"][:60])} · {e(j["level"])}</div>'
            f'<div style="font-size:13px;color:#111827;margin:0 0 9px"><b>{company.LABELS[j["tier"]]}</b> · {e("💰 " + j["pay"][:80] if j["pay"] else "Pay not stated")}</div>'
            f'{chips}{lines}<div style="margin-top:13px">'
            f'<a href="{e(j["link"])}" style="display:inline-block;background:#4f46e5;color:#ffffff;font-size:14px;font-weight:700;'
            f'text-decoration:none;border-radius:10px;padding:10px 18px;margin:0 10px 6px 0">View and apply</a>'
            f'<a href="{e(page or app_link(j))}" style="display:inline-block;color:#4f46e5;font-size:13px;font-weight:700;padding:10px 0">'
            f'{"Full details" if page else "💻 Tailor my resume"}</a></div></div>')


def unlock_box(early):
    rows = match.unlocks(early)
    if not rows:
        return ""
    return box("🔓 Learn one skill, become eligible for more", "".join(
        f'<div style="font-size:14px;color:#374151;margin:5px 0"><b>{html.escape(s)}</b>: {n} more job{"s" * (n > 1)}'
        + (f' · <a href="{match.LEARN[s]}" style="color:#4f46e5">free guide</a>' if s in match.LEARN else "") + "</div>" for s, n in rows))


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


def email_page(shown, early, companies, failed, has_profile, site=None):
    """site(job) gives a job's address on the website, and site() the front page. Without it the email carries everything itself."""
    sections = ""
    titles = {"eligible": "✅ You are eligible", "almost": "💪 You are almost eligible", "check": "🔎 Check these yourself"}
    for status, title in titles.items():
        group = [j for j in shown if j["status"] == status]
        if group:
            sections += f'<div style="font-size:18px;font-weight:700;color:{COLOURS[status]};margin:24px 0 10px">{title if has_profile else "New early-career jobs"}</div>'
            sections += "".join(card(j, has_profile and j is shown[0] and status == "eligible", site(j) if site else "") for j in group)
    links = " · ".join(f'<a href="{url}" style="color:#4f46e5">{name}</a>' for name, url in (SEARCHES | CAREERS).items())
    count = Counter(j["status"] for j in early)
    numbers = ([(count["eligible"], "you fit"), (count["almost"], "almost")] if has_profile else []) + [(len(early), "open jobs"), (companies, "feeds")]
    tiles = "".join(f'<td align="center" style="padding:12px 4px;color:#ffffff"><div style="font-size:26px;font-weight:700">{n}</div>'
                    f'<div style="font-size:12px;color:#e0e7ff">{label}</div></td>' for n, label in numbers)
    setup = "" if has_profile else box("Finish the setup", '<div style="font-size:13px;color:#92400e">No profile yet, so nothing is '
                                       'matched to you. Add the PROFILE_JSON secret (see the README).</div>')
    preview = (f"Top pick: {shown[0]['title']} at {shown[0]['employer']}" if shown else "No new matches today")
    button = (f'<div style="text-align:center;padding-top:14px"><a href="{html.escape(site())}" style="display:block;background:#ffffff;color:#312e81;'
              f'font-size:17px;font-weight:700;text-decoration:none;border-radius:12px;padding:15px 18px">Open my job website &rarr;</a>'
              f'<div style="font-size:12px;color:#e0e7ff;margin-top:8px">All {len(early)} jobs in full detail, on any device. The link is private, so do not forward it.</div></div>'
              if site else "")
    look = box("🌐 Look here too", f'<div style="font-size:13px;line-height:1.9">{links}</div><div style="font-size:13px;color:#374151;margin-top:6px">'
               'These sites cannot be read automatically. Paste a job you like into <b>Add a job</b> in the app.</div>')
    extra = "" if site else unlock_box(early) + trends(early) + look  # the website shows these
    help_text = ("<b>Full details</b> opens the job on your website." if site else
                 "<b>💻 Tailor my resume</b> opens the app, so it only works on your own computer with the app running (start.bat).")
    return f"""<div style="display:none;max-height:0;overflow:hidden">{html.escape(preview)}</div>
<div style="background:#eef2ff;padding:16px 10px;{FONT}"><div style="max-width:620px;margin:auto">
<div style="background:#4338ca;background-image:linear-gradient(135deg,#312e81,#6d28d9);border-radius:20px;padding:26px 22px;color:#ffffff">
<div style="font-size:13px;color:#e0e7ff">{date.today():%A, %d %B %Y}</div>
<div style="font-size:27px;font-weight:700;margin:4px 0 14px">🚀 Your job radar</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{tiles}</tr></table>{button}</div>
{box("🎯 How today's jobs match you", split_bar(count)) if has_profile and early else ""}
{setup}{sections or box("No new matches today", '<div style="font-size:14px;color:#374151">A good day to follow up on an application or practise one skill.</div>')}
{extra}
{box("📎 Attached", '<div style="font-size:13px;color:#374151;line-height:1.7"><b>job_report.pdf</b>: pie charts, skills and your best matches.<br><b>all_jobs.html</b>: every job, with search and filters.</div>')}
<div style="font-size:12px;color:#6b7280;padding:4px 6px;line-height:1.6"><b>View and apply</b> works on any device. {help_text} Matching is automatic and can be wrong; read the posting before you apply.
Feeds that failed: {len(failed)}.</div>
</div></div>"""


def rows_for_page(early):
    keys = ("title", "company", "location", "link", "category", "level", "status", "have", "missing",
            "gaps", "blockers", "notes", "bonus", "countries", "remote", "score", "employer", "tier", "pay", "warnings")
    for j in early:
        if "tier" not in j:  # saved before company details existed
            company.describe(j, match.plain(j["text"]))
    return [{k: j[k] for k in keys} | {"new": j.get("new", False), "state": j.get("state", ""), "feed": j.get("feed", ""),
                                       "advice": match.advice(j)} for j in early]


def full_page(early):
    data = json.dumps({"jobs": rows_for_page(early), "labels": match.LABELS, "tiers": company.LABELS, "app": APP}).replace("<", "\\u003c")
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>All jobs</title><body style="max-width:900px;margin:auto;padding:16px">'
            '<h2>All jobs</h2>' + LIST.replace("__DATA__", data) + "</body></html>")
