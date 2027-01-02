"""The local app: your profile, your matches, and a tailored resume for each job.

Run:  python app.py   (or double-click start.bat). Everything you enter stays in the data folder on this computer.
"""
import hashlib
import html
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from flask import Flask, Response, abort, flash, g, redirect, render_template, request, send_file, url_for

import autofill
import company
import jobs
import letters
import match
import report
import resume

DATA = jobs.ROOT / "data"
HOSTS = {"127.0.0.1:5000", "localhost:5000"}
LEVELS = {"internship": "Internships", "entry": "Entry-level jobs"}
# Stages of an application, in order. "Saved" and "Skipped" are not applications.
STAGES = ["Saved", "Applied", "Replied", "Online test", "Interview", "Offer", "Rejected", "Skipped"]
WAITING = {"Applied", "Replied", "Online test", "Interview"}
FOLLOW_UP_DAYS = 10
# Saved answers for application forms: {profile key: question shown on the profile page}
ANSWERS = {"city": "City you live in", "website": "Website or portfolio", "preferred": "Preferred first name", "start": "When you can start, or notice period",
           "pay": "Expected pay", "heard": "How you usually hear about jobs"}
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
RESTART = 3  # exit code that asks the small program in the window to start the app again
app.secret_key = __import__("secrets").token_hex(16)
search = {"running": False, "text": "", "error": ""}
lock = threading.Lock()
started = None  # the files as they were when this copy started; None in tests
working = Counter()  # requests that are saving something right now


def load(name, default):
    path = DATA / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(name, value):
    DATA.mkdir(exist_ok=True)
    temporary = DATA / (name + ".tmp")
    temporary.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8")
    temporary.replace(DATA / name)


@app.before_request
def only_this_computer():
    """Other websites must not be able to read this app or press its buttons."""
    origin = request.headers.get("Origin")
    if request.host not in HOSTS or (origin and urlsplit(origin).netloc != request.host):
        abort(403)


def files():
    return {str(p): p.stat().st_mtime_ns for pattern in ("*.py", "templates/*.html") for p in jobs.ROOT.glob(pattern)}


@app.before_request
def restart_after_update():
    """Old code with new pages gives errors, so start again when the files have changed."""
    if request.method != "GET":
        g.counted = True
        working["posts"] += 1
    elif started and request.endpoint != "progress" and not search["running"] and not working["posts"] and files() != started:
        threading.Timer(0.5, os._exit, [RESTART]).start()
        return render_template("updating.html")


@app.teardown_request
def finished(error):
    if g.pop("counted", False):
        working["posts"] -= 1


@app.errorhandler(500)
def broken(error):
    return render_template("error.html", kind=type(getattr(error, "original_exception", None) or error).__name__), 500


@app.after_request
def no_framing(response):
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


def run_search(profile):
    try:
        early, _, working, failed = jobs.collect(profile, lambda text: search.update(text=text))
        before = {j["link"] for j in load("jobs.json", {"jobs": []})["jobs"]}
        for j in early:
            j["text"] = match.plain(j["text"])
            j["new"] = j["link"] not in before
        added = load("added.json", [])
        for j in added:
            match.analyse(j, profile)
        if added:
            save("added.json", added)
        save("jobs.json", {"date": f"{date.today():%d %B %Y}", "feeds": working, "failed": failed, "jobs": early})
    except Exception as error:
        search["error"] = f"The search failed ({type(error).__name__}). Check your internet connection and try again."
    finally:
        search["running"] = False


def start_search(profile):
    with lock:
        if not search["running"]:
            search.update(running=True, text="Starting", error="")
            threading.Thread(target=run_search, args=(profile,), daemon=True).start()


def found_jobs():
    """Jobs from the last search plus the ones added by hand."""
    found = load("jobs.json", {"jobs": []})["jobs"]
    added = load("added.json", [])
    links = {j["link"] for j in added}
    return added + [j for j in found if j["link"] not in links]


def load_tracker():
    """{link: {state, applied, next, next_what, note, history, job}}"""
    tracker = load("tracker.json", None)
    if tracker is None:  # the first version only stored "Applied" or "Skipped"
        tracker = {link: {"state": state, "applied": "", "next": "", "next_what": "", "note": "", "history": [], "job": find_in_search(link)}
                   for link, state in load("status.json", {}).items()}
    return tracker


def find_in_search(link):
    return next((j for j in found_jobs() if j["link"] == link), None)


def find(link):
    """Tracked jobs stay available after the company takes the posting down."""
    return find_in_search(link) or (load_tracker().get(link) or {}).get("job")


def set_stage(j, state):
    tracker, today = load_tracker(), date.today().isoformat()
    entry = tracker.get(j["link"]) or {"state": "", "applied": "", "next": "", "next_what": "", "note": "", "history": []}
    if state and state != entry["state"]:
        entry["history"].append({"date": today, "state": state})
        if state in WAITING and not entry["applied"]:
            entry["applied"] = today
    entry |= {"state": state, "job": j}
    if state or entry["note"] or entry["next"]:
        tracker[j["link"]] = entry
    else:
        tracker.pop(j["link"], None)
    save("tracker.json", tracker)


def reminders(tracker):
    """Dates coming up in a week or already past, and applications with no news for a while."""
    today, out = date.today(), []
    for link, t in tracker.items():
        if not t["job"] or t["state"] in ("Rejected", "Skipped"):
            continue
        name = f"{t['job']['title']} at {t['job']['company']}"
        if t["next"]:
            days = (date.fromisoformat(t["next"]) - today).days
            if days <= 7:
                when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days" if days > 0 else f"{-days} day{'s' * (days < -1)} ago"
                out.append((days, link, f"{t['next_what'] or 'Deadline'} {when}: {name}"))
        elif t["state"] == "Applied" and t["history"]:
            since = (today - date.fromisoformat(t["history"][-1]["date"])).days
            if since >= FOLLOW_UP_DAYS:
                out.append((99, link, f"No news for {since} days. Consider a short follow-up: {name}"))
    return [{"link": link, "text": text} for _, link, text in sorted(out)]


def resume_path(j):
    name = re.sub(r"[^A-Za-z0-9]+", "-", f"{j['company']} {j['title']}").strip("-")[:70]
    return DATA / "resumes" / f"{name}-{hashlib.sha1(j['link'].encode()).hexdigest()[:6]}.docx"


@app.get("/")
def home():
    profile = load("profile.json", None)
    if not profile:
        return redirect(url_for("profile_page"))
    record_sent()
    found, tracker = load("jobs.json", None), load_tracker()
    rows = []
    for j in found_jobs():
        state = (tracker.get(j["link"]) or {}).get("state", "")
        if state != "Skipped" or request.args.get("skipped"):
            rows.append({**j, "state": state})
    data = json.dumps({"jobs": report.rows_for_page(rows), "labels": match.LABELS, "tiers": company.LABELS, "app": ""}).replace("<", "\\u003c")
    table = report.LIST.replace("__DATA__", data)
    return render_template("home.html", found=found, search=search, table=table if rows else "", unlocks=match.unlocks(rows),
                           counts={s: sum(j["status"] == s for j in rows) for s in match.LABELS}, searches=report.SEARCHES,
                           applied=sum(t["state"] in WAITING | {"Offer", "Rejected"} for t in tracker.values()),
                           skipped=sum(t["state"] == "Skipped" for t in tracker.values()), reminders=reminders(tracker), labels=match.LABELS, chart=report.CHART)


@app.get("/applications")
def applications():
    record_sent()
    tracker = load_tracker()
    groups = [(s, sorted(((link, t) for link, t in tracker.items() if t["state"] == s and t["job"]),
                         key=lambda x: (x[1]["next"] or "9999", x[1]["applied"]))) for s in STAGES if s != "Skipped"]
    sent = [t for t in tracker.values() if t["applied"] or t["state"] in WAITING | {"Offer", "Rejected"}]
    return render_template("applications.html", groups=[g for g in groups if g[1]], reminders=reminders(tracker), sent=len(sent),
                           replies=sum(any(h["state"] in ("Replied", "Online test", "Interview", "Offer") for h in t["history"]) for t in sent),
                           interviews=sum(any(h["state"] in ("Interview", "Offer") for h in t["history"]) for t in sent))


@app.get("/calendar.ics")
def calendar():
    """Every next date, for Google Calendar, Outlook or a phone."""
    def safe(text):
        return re.sub(r"([\\;,])", r"\\\1", " ".join(text.split()))
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//job-finder//EN"]
    for link, t in load_tracker().items():
        if t["next"] and t["job"] and t["state"] not in ("Rejected", "Skipped"):
            day = date.fromisoformat(t["next"])
            lines += ["BEGIN:VEVENT", f"UID:{hashlib.sha1(link.encode()).hexdigest()}@job-finder", f"DTSTAMP:{date.today():%Y%m%d}T000000Z",
                      f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                      "SUMMARY:" + safe(f"{t['next_what'] or 'Deadline'}: {t['job']['title']} at {t['job']['company']}"),
                      "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Job application", "TRIGGER:-P1D", "END:VALARM", "END:VEVENT"]
    # The format wants short lines; a continued line starts with a space.
    text = "\r\n".join("\r\n ".join(x[i:i + 60] for i in range(0, len(x), 60)) for x in lines + ["END:VCALENDAR"]) + "\r\n"
    return Response(text, mimetype="text/calendar", headers={"Content-Disposition": "attachment; filename=job-dates.ics"})


@app.get("/report.pdf")
def pdf():
    import pdf_report
    found = found_jobs()
    if not found:
        return redirect(url_for("home"))
    report.rows_for_page(found)  # fills in company details that older searches did not save
    order = list(match.LABELS)
    best = sorted((j for j in found if j["status"] in report.LIMITS), key=lambda j: (order.index(j["status"]), -j["score"]))
    data = pdf_report.make(found, best[:17], load("jobs.json", {}).get("feeds", 0), True)
    return Response(data, mimetype="application/pdf", headers={"Content-Disposition": "inline; filename=job_report.pdf"})


@app.post("/track")
def track():
    """Stage, next date and notes for one job."""
    j, form = chosen_job(), request.form
    state = form.get("state", "")
    set_stage(j, state if state in STAGES else "")
    tracker = load_tracker()
    entry = tracker.get(j["link"]) or {"state": "", "applied": "", "history": [], "job": j}
    applied = entry.get("applied", "")
    for key in ("applied", "next"):
        try:
            entry[key] = date.fromisoformat(form.get(key, "")).isoformat()
        except ValueError:
            entry[key] = entry.get("applied", "") if key == "applied" and key not in form else ""
    if state in WAITING and not entry["applied"]:
        entry["applied"] = applied or date.today().isoformat()
    entry["next_what"] = form.get("next_what", "").strip()[:80]
    entry["note"] = form.get("note", "").strip()[:5000]
    if entry["state"] or entry["next"] or entry["note"]:
        tracker[j["link"]] = entry
    else:
        tracker.pop(j["link"], None)
    save("tracker.json", tracker)
    flash("Saved.")
    return redirect(url_for("job_page", link=j["link"]) + "#track")


@app.get("/add")
def add_page():
    if not load("profile.json", None):
        return redirect(url_for("profile_page"))
    return render_template("add.html", searches=report.SEARCHES, form={})


@app.post("/add")
def add_job():
    """A job copied from LinkedIn, Internshala or anywhere else."""
    form = {k: request.form.get(k, "").strip() for k in ("title", "company", "location", "link", "text")}
    problem = ("Fill in the job title and company." if not form["title"] or not form["company"] else
               "The link must start with https:// or http://" if form["link"] and not re.match(r"https?://\S+$", form["link"]) else
               "Paste the full job description, so the skills can be checked." if len(form["text"]) < 80 else "")
    if problem:
        flash(problem)
        return render_template("add.html", searches=report.SEARCHES, form=form), 400
    text = form["text"][:30000]
    link = form["link"] or f"added:{hashlib.sha1((form['company'] + form['title'] + text).encode()).hexdigest()[:12]}"
    j = jobs.job(form["company"], form["title"], form["location"], link, html.escape(text).replace("\n", "<br>"))
    j |= {"category": report.category(j["title"]) or "Other", "level": match.level(j["title"], text) or "entry", "new": True}
    match.analyse(j, load("profile.json", None))
    j["text"] = match.plain(j["text"])
    j = company.describe(j | {"source": "added"}, j["text"])
    save("added.json", [j] + [x for x in load("added.json", []) if x["link"] != link])
    return redirect(url_for("job_page", link=link))


@app.get("/profile")
def profile_page():
    profile = load("profile.json", None)
    # Only what matching needs: no name, contact details or resume text.
    keys = ("skills", "grad_year", "degree", "experience", "home", "countries", "remote", "levels")
    daily = json.dumps({k: profile[k] for k in keys}) if profile else ""
    return render_template("profile.html", p=profile, skills=match.SKILLS, countries=sorted(match.COUNTRIES),
                           levels=LEVELS, daily=daily, answers=ANSWERS, checks=resume.check(profile["resume"]) if profile else [])


@app.post("/resume")
def upload():
    file, text = request.files.get("file"), request.form.get("text", "").strip()
    try:
        if file and file.filename:
            text = resume.extract_text(file.filename, file.read())
        elif len(text) < 80:
            raise ValueError("Choose a file, or paste the text of your resume.")
    except ValueError as error:
        flash(str(error))
        return redirect(url_for("profile_page"))
    except Exception:
        flash("That file could not be read. Try a DOCX, or paste the text.")
        return redirect(url_for("profile_page"))
    old = load("profile.json", {"home": "India", "countries": [], "remote": True, "levels": list(LEVELS), "experience": 0})
    fresh = {k: v for k, v in resume.guess_details(text).items() if v}
    save("profile.json", {"name": "", "email": "", "phone": "", "linkedin": "", "github": "", "grad_year": "",
                          "degree": "bachelor", "skills": []} | old | fresh | {"resume": text})
    flash("Resume read. Check the details below, especially your graduation year, then save.")
    return redirect(url_for("profile_page"))


@app.post("/profile")
def save_profile():
    profile, form = load("profile.json", None), request.form
    if not profile:
        return redirect(url_for("profile_page"))
    for key in ("name", "email", "phone", "linkedin", "github"):
        profile[key] = form.get(key, "").strip()
    for key in ANSWERS:
        profile[key] = form.get(key, profile.get(key, "")).strip()[:200]
    year = form.get("grad_year", "").strip()
    profile["grad_year"] = int(year) if re.fullmatch(r"20\d\d", year) else ""
    try:
        profile["experience"] = max(0.0, min(50.0, float(form.get("experience") or 0)))
    except ValueError:
        profile["experience"] = 0
    profile["degree"] = form.get("degree") if form.get("degree") in match.DEGREES else "bachelor"
    profile["home"] = form.get("home") if form.get("home") in match.COUNTRIES else "India"
    profile["skills"] = [s for s in form.getlist("skills") if s in match.SKILLS]
    profile["countries"] = [c for c in form.getlist("countries") if c in match.COUNTRIES]
    profile["levels"] = [x for x in form.getlist("levels") if x in LEVELS] or list(LEVELS)
    profile["remote"] = "remote" in form
    save("profile.json", profile)
    if form.get("next") == "find":
        start_search(profile)
        return redirect(url_for("home"))
    flash("Saved. Press Find jobs to update your matches, and paste the new Daily email text into PROFILE_JSON on GitHub.")
    return redirect(url_for("profile_page"))


@app.post("/search")
def search_now():
    profile = load("profile.json", None)
    if profile:
        start_search(profile)
    return redirect(url_for("home"))


@app.get("/progress")
def progress():
    return search


@app.get("/job")
def job_page():
    profile, j = load("profile.json", None), find(request.args.get("link", ""))
    if not profile:
        return redirect(url_for("profile_page"))
    if not j:
        feed = request.args.get("feed", "")
        return render_template("missing.html", link=request.args.get("link", ""), feed=feed if feed in jobs.read_list("companies.txt") else ""), 404
    record_sent()
    if "tier" not in j:
        company.describe(j, match.plain(j["text"]))
    path = resume_path(j)
    draft = path.with_suffix(".json")
    return render_template("job.html", j=j, sends=sends(j), sent=already_sent(j["link"]), letter=letters.cover(profile, j), follow_up=letters.follow_up(profile, j, load_tracker().get(j["link"]) or {}), tier=company.LABELS[j["tier"]], labels=match.LABELS, advice=match.advice(j), claude=resume.claude_ready(),
                           t=load_tracker().get(j["link"]) or {}, stages=STAGES, path=path if path.exists() else None,
                           draft=json.loads(draft.read_text(encoding="utf-8")) if draft.exists() and path.exists() else None)


@app.post("/fetch")
def fetch_job():
    """A job from the daily email that this computer's last search did not have."""
    link, feed, profile = request.form.get("link", ""), request.form.get("feed", ""), load("profile.json", None)
    if not profile or feed not in jobs.read_list("companies.txt"):
        abort(400)
    j = find(link) or next((x for x in jobs.safe_fetch(feed)[1] or [] if x["link"] == link), None)
    if not j:
        flash("That job is no longer in the company's list, so it has probably closed.")
    elif not find(link):
        jobs.prepare(j)
        if j["detail"] and not j["text"]:
            jobs.add_description(j)
        j |= {"category": j["category"] or "Other", "level": j.get("level") or "entry", "new": True}
        match.analyse(j, profile)
        j["text"] = match.plain(j["text"])
        company.describe(j, j["text"])
        found = load("jobs.json", {"date": f"{date.today():%d %B %Y}", "feeds": 1, "failed": [], "jobs": []})
        found["jobs"].insert(0, j)
        save("jobs.json", found)
    return redirect(url_for("job_page", link=link))


def chosen_job():
    j = find(request.form.get("link", ""))
    if not j:
        abort(404)
    return j


@app.post("/tailor")
def tailor():
    j, profile = chosen_job(), load("profile.json", None)
    result, path = resume.tailor(profile, j, "claude" in request.form), resume_path(j)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        resume.save_docx(result, profile, path)
    except PermissionError:
        flash("Close the resume in Word, then try again.")
        return redirect(url_for("job_page", link=j["link"]))
    path.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return redirect(url_for("job_page", link=j["link"]) + "#resume")


@app.get("/download")
def download():
    j = find(request.args.get("link", ""))
    if not j or not resume_path(j).exists():
        abort(404)
    return send_file(resume_path(j), as_attachment=True)


def apply_file(link):
    return DATA / "apply" / f"{hashlib.sha1(link.encode()).hexdigest()[:16]}.json"


def sends(j):
    return bool(autofill.SEND_HOSTS.match(urlsplit(j["apply"]).hostname or ""))


def apply_status(link):
    """What the browser window last reported. A window that stopped reporting was closed."""
    path = apply_file(link)
    if not path.exists():
        return {"state": ""}
    status = json.loads(path.read_text(encoding="utf-8"))
    quiet = time.time() - status["time"]
    if status["state"] == "opening" and quiet > 120 or status["state"] == "review" and quiet > 20:
        return {"state": "closed"}
    if status["state"] == "sending" and quiet > 20:
        return {"state": "unsure"}
    return status


def record_sent():
    """Marks confirmed applications as Applied, also when the job's page was not open."""
    for path in (DATA / "apply").glob("*.json"):
        status = json.loads(path.read_text(encoding="utf-8"))
        if status["state"] == "sent" and not status.get("recorded"):
            j = find(status["link"])
            if j and not already_sent(status["link"]):
                set_stage(j, "Applied")
            path.write_text(json.dumps(status | {"recorded": True}), encoding="utf-8")


def already_sent(link):
    return (load_tracker().get(link) or {}).get("state") in WAITING | {"Offer", "Rejected"}


@app.post("/autofill")
def start_form():
    """Opens the form in a browser window and fills it in. Nothing is sent here."""
    j, profile = chosen_job(), load("profile.json", None)
    path, letter = resume_path(j), request.form.get("letter", "").strip() if "use_letter" in request.form else ""
    back = url_for("job_page", link=j["link"]) + "#apply"
    if not path.exists():
        abort(400)
    if already_sent(j["link"]):
        flash("You already applied for this job.")
        return redirect(back)
    if re.search(r"\[[^\]]{12,}\]", letter):
        flash("Replace the parts in [brackets] in the cover letter first, or untick it.")
        return redirect(back)
    if apply_status(j["link"])["state"] in ("opening", "review", "sending"):
        flash("The form for this job is already open in a browser window.")
        return redirect(back)
    status = apply_file(j["link"])
    status.parent.mkdir(parents=True, exist_ok=True)
    order = status.with_suffix(".send")
    order.unlink(missing_ok=True)
    status.write_text(json.dumps({"state": "opening", "time": time.time(), "link": j["link"]}), encoding="utf-8")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as task:
        json.dump({"url": j["apply"] or j["link"], "link": j["link"], "resume": str(path), "letter": letter, "status": str(status),
                   "command": str(order), "job": {"countries": j["countries"]},
                   "profile": {k: profile.get(k, "") for k in ("name", "email", "phone", "linkedin", "github", "home", "grad_year", *ANSWERS)}}, task)
    with open(DATA / "autofill.log", "w", encoding="utf-8") as log:
        subprocess.Popen([sys.executable, str(jobs.ROOT / "autofill.py"), task.name], stdout=log, stderr=log)
    return redirect(back)


@app.get("/apply-status")
def apply_progress():
    record_sent()
    return apply_status(request.args.get("link", ""))


@app.post("/send")
def send():
    """You pressed Send: allow the browser window to press Submit, for exactly the answers shown."""
    j, digest = chosen_job(), request.form.get("digest", "")
    status = apply_status(j["link"])
    if already_sent(j["link"]) or status["state"] != "review" or not status["can_send"] or status["missing"] or digest != status["digest"]:
        return {"ok": False, "note": "The form changed or is not ready. Check the answers and try again."}, 409
    temporary = apply_file(j["link"]).with_suffix(".send.tmp")
    temporary.write_text(digest, encoding="utf-8")
    temporary.replace(apply_file(j["link"]).with_suffix(".send"))
    return {"ok": True}


@app.post("/state")
def set_state():
    """The quick buttons."""
    j, state = chosen_job(), request.form.get("state", "")
    set_stage(j, state if state in STAGES else "")
    if state == "Skipped":
        return redirect(url_for("home"))
    return redirect(url_for("job_page", link=j["link"]) + "#track")


def already_running():
    # Windows lets two copies share the port, and the old one would keep answering.
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", 5000)) == 0


def serve():
    global started
    started = files()
    app.jinja_env.auto_reload = False
    for name in app.jinja_env.list_templates(filter_func=lambda name: name not in ("list.html", "site.html")):
        app.jinja_env.get_template(name)  # keep the pages that belong to this code
    app.run(host="127.0.0.1", port=5000)


def address(argv):
    """The page to open. The website starts the app with a jobradar: link, which any other site could imitate, so only a job's link and feed are taken from it."""
    home = "http://127.0.0.1:5000"
    raw = argv[argv.index("--open") + 1] if "--open" in argv[:-1] else ""
    if not raw.startswith("jobradar:job?"):
        return home
    asked = {k: v[0] for k, v in parse_qs(raw.split("?", 1)[1]).items()}
    if not re.match(r"https?://", asked.get("link", "")):
        return home
    return f"{home}/job?link={quote(asked['link'], safe='')}" + (f"&feed={quote(asked['feed'], safe='')}" if asked.get("feed") else "")


def open_when_ready(page):
    for _ in range(120):
        if already_running():
            return webbrowser.open(page)
        time.sleep(0.5)


def main():
    """Runs the app in a second process, and starts it again when its files were updated."""
    page = address(sys.argv)
    if already_running():
        if "--open" in sys.argv:
            webbrowser.open(page)
            return
        sys.exit("\nThe app is already running in another window. Close that black window first, then start it again.\n")
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, args=[page], daemon=True).start()
    try:
        while (code := subprocess.call([sys.executable, str(jobs.ROOT / "app.py"), "--serve"])) == RESTART:
            print("The app was updated. Starting it again.")
        sys.exit(code)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    serve() if "--serve" in sys.argv else main()
