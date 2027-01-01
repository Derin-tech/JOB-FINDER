import html
import json
import re
from collections import Counter
from datetime import date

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
NOT_TECH = r"\b(sales|marketing|recruit\w*|hr|finance|legal|mechanical|civil|electrical)\b"
SKILLS = {
    "Python": r"python", "Java": r"java", "C++": r"c\+\+",
    "JavaScript": r"javascript", "TypeScript": r"typescript",
    "React": r"react(\.?js)?", "Node.js": r"node\.?js", "Go": r"golang",
    "SQL": r"sql|mysql|postgres(ql)?", "DSA": r"data structures?|algorithms?",
    "Git": r"git", "Linux": r"linux", "AWS": r"aws", "Docker": r"docker",
    "Kubernetes": r"kubernetes", "REST APIs": r"rest(ful)?|apis?",
    "Machine learning": r"machine learning", "LLMs": r"llms?|large language models?",
    "PyTorch / TensorFlow": r"pytorch|tensorflow",
    "System design": r"system design|distributed systems?",
}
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


def skills_in(job):
    text = re.sub(r"<[^>]+>", " ", job["text"])
    return [name for name, p in SKILLS.items()
            if re.search(rf"(?<!\w)({p})(?!\w)", text, re.I)]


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
    described = [(j, skills_in(j)) for j in tech if j["text"]]
    skills = Counter(s for _, found in described for s in found)
    out = bars("📊 Most wanted roles", roles.most_common(), len(tech))
    out += bars("🔥 Skills that matter most", skills.most_common(10), len(described))
    out += '<h3 style="color:#111827">🧭 Top skills by role</h3>'
    for role, _ in roles.most_common(5):
        c = Counter(s for j, found in described if j["category"] == role for s in found)
        top = ", ".join(s for s, _ in c.most_common(5)) or "not enough data"
        out += f'<p style="font-size:13px;color:#374151"><b>{role}:</b> {top}</p>'
    if skills:
        first = ", ".join(s for s, _ in skills.most_common(3))
        out += (f'<p style="font-size:14px;color:#111827"><b>Takeaway:</b> {first} '
                f'appear most across {len(described)} job descriptions.</p>')
    return out + ('<p style="font-size:11px;color:#9ca3af">Based on all India tech openings '
                  'fetched today, including experienced roles. Not the whole market.</p>')


def card(j):
    e = html.escape
    return (f'<div style="background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:12px;margin-bottom:8px">'
            f'<a href="{e(j["link"])}" style="color:#312e81;font-weight:bold;text-decoration:none">{e(j["title"])} →</a>'
            f'<div style="font-size:12px;color:#6b7280">{e(j["company"].title())} · {e(j["location"][:60])}</div></div>')


def email_page(new, interns, tech, companies, failed):
    sections = ""
    for name, _ in CATEGORIES:
        group = [j for j in new if j["category"] == name]
        if group:
            sections += f'<h3 style="color:#4f46e5">{name} ({len(group)})</h3>'
            sections += "".join(card(j) for j in group[:6])
            if len(group) > 6:
                sections += f'<p style="font-size:12px">+{len(group) - 6} more in the attachment</p>'
    links = " · ".join(f'<a href="{url}">{name}</a>' for name, url in CAREERS.items())
    return f"""<div style="background:#f3f4f6;padding:16px;font-family:Segoe UI,Arial,sans-serif">
<div style="max-width:600px;margin:auto">
<div style="background:#312e81;color:#fff;border-radius:14px;padding:22px">
<div style="font-size:22px;font-weight:bold">🚀 Your internship radar</div>
<div style="color:#c7d2fe">{date.today():%d %B %Y}</div>
<p><b>{len(new)}</b> new · <b>{len(interns)}</b> open internships · <b>{companies}</b> company feeds</p>
<div style="font-size:13px">📎 Open all_jobs.html to search and filter everything.</div></div>
{sections or '<p>No new internships today.</p>'}
{trends(tech)}
<p style="font-size:13px">Check these yourself: {links}</p>
<p style="font-size:11px;color:#9ca3af">Feeds that failed: {len(failed)}. Check batch year before applying.</p>
</div></div>"""


def full_page(interns):
    keys = ("title", "company", "location", "link", "category", "new")
    data = json.dumps([{k: j[k] for k in keys} for j in interns]).replace("<", "\\u003c")
    return """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>All internships</title>
<style>
body{font-family:Segoe UI,Arial,sans-serif;background:#f3f4f6;max-width:800px;margin:auto;padding:16px}
input,select{padding:10px;margin:0 6px 8px 0;border:1px solid #d1d5db;border-radius:8px}
.c{background:#fff;border-radius:10px;padding:12px;margin-bottom:8px}
.c a{color:#312e81;font-weight:bold;text-decoration:none}
.c div{font-size:12px;color:#6b7280}
</style>
<h2>All internships</h2>
<input id="q" placeholder="Search title, company, city">
<select id="category"><option value="">All roles</option></select>
<select id="company"><option value="">All companies</option></select>
<label><input type="checkbox" id="fresh"> New only</label>
<p id="n"></p><div id="list"></div>
<script>
const jobs = __DATA__;
const $ = id => document.getElementById(id);
for (const key of ["category", "company"])
  [...new Set(jobs.map(j => j[key]))].sort().forEach(v => $(key).add(new Option(v, v)));
function show() {
  const q = $("q").value.toLowerCase();
  const rows = jobs.filter(j =>
    (j.title + " " + j.company + " " + j.location).toLowerCase().includes(q) &&
    (!$("category").value || j.category === $("category").value) &&
    (!$("company").value || j.company === $("company").value) &&
    (!$("fresh").checked || j.new));
  $("n").textContent = rows.length + " results";
  $("list").replaceChildren(...rows.map(j => {
    const box = document.createElement("div"), a = document.createElement("a"),
          info = document.createElement("div");
    box.className = "c";
    a.textContent = (j.new ? "🆕 " : "") + j.title;
    a.href = j.link; a.target = "_blank";
    info.textContent = j.company + " · " + j.location + " · " + j.category;
    box.append(a, info);
    return box;
  }));
}
document.addEventListener("input", show);
show();
</script>""".replace("__DATA__", data)