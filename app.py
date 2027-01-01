"""The local app: your profile, your matches, and a tailored resume for each job.

Run:  python app.py   (or double-click start.bat). Everything you enter stays in the data folder on this computer.
"""
import json
import re
import socket
import subprocess
import sys
import tempfile
import threading
import webbrowser
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, flash, redirect, render_template, request, send_file, url_for

import jobs
import match
import report
import resume

DATA = jobs.ROOT / "data"
HOSTS = {"127.0.0.1:5000", "localhost:5000"}
LEVELS = {"internship": "Internships", "entry": "Entry-level jobs"}
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.secret_key = __import__("secrets").token_hex(16)
search = {"running": False, "text": "", "error": ""}
lock = threading.Lock()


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


@app.after_request
def no_framing(response):
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


def run_search(profile):
    try:
        early, _, working, failed = jobs.collect(profile, lambda text: search.update(text=text))
        for j in early:
            j["text"] = match.plain(j["text"])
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


def find(link):
    return next((j for j in load("jobs.json", {"jobs": []})["jobs"] if j["link"] == link), None)


def resume_path(j):
    name = re.sub(r"[^A-Za-z0-9]+", "-", f"{j['company']} {j['title']}").strip("-")[:70]
    return DATA / "resumes" / f"{name}-{__import__('hashlib').sha1(j['link'].encode()).hexdigest()[:6]}.docx"


@app.get("/")
def home():
    profile = load("profile.json", None)
    if not profile:
        return redirect(url_for("profile_page"))
    found, states = load("jobs.json", None), load("status.json", {})
    rows = []
    for j in (found or {"jobs": []})["jobs"]:
        state = states.get(j["link"], "")
        if state != "Skipped" or request.args.get("skipped"):
            rows.append({**j, "state": state})
    data = json.dumps({"jobs": report.rows_for_page(rows), "labels": match.LABELS, "app": ""}).replace("<", "\\u003c")
    table = (jobs.ROOT / "templates" / "list.html").read_text(encoding="utf-8").replace("__DATA__", data)
    return render_template("home.html", found=found, search=search, table=table, unlocks=match.unlocks(rows),
                           counts={s: sum(j["status"] == s for j in rows) for s in match.LABELS},
                           applied=sum(s == "Applied" for s in states.values()),
                           skipped=sum(s == "Skipped" for s in states.values()))


@app.get("/profile")
def profile_page():
    profile = load("profile.json", None)
    # Only what matching needs: no name, contact details or resume text.
    keys = ("skills", "grad_year", "degree", "experience", "home", "countries", "remote", "levels")
    daily = json.dumps({k: profile[k] for k in keys}) if profile else ""
    return render_template("profile.html", p=profile, skills=match.SKILLS, countries=sorted(match.COUNTRIES),
                           levels=LEVELS, daily=daily)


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
        return render_template("missing.html", link=request.args.get("link", "")), 404
    path = resume_path(j)
    draft = path.with_suffix(".json")
    return render_template("job.html", j=j, labels=match.LABELS, advice=match.advice(j), claude=resume.claude_ready(),
                           state=load("status.json", {}).get(j["link"], ""), path=path if path.exists() else None,
                           draft=json.loads(draft.read_text(encoding="utf-8")) if draft.exists() and path.exists() else None)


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


@app.post("/autofill")
def autofill():
    j, profile = chosen_job(), load("profile.json", None)
    path = resume_path(j)
    if not path.exists():
        abort(400)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as task:
        json.dump({"url": j["apply"] or j["link"], "resume": str(path),
                   "profile": {k: profile.get(k, "") for k in ("name", "email", "phone", "linkedin", "github")}}, task)
    with open(DATA / "autofill.log", "w", encoding="utf-8") as log:
        subprocess.Popen([sys.executable, str(jobs.ROOT / "autofill.py"), task.name], stdout=log, stderr=log)
    flash("A browser window is opening with the form. Check every answer, fill in the rest, and press Submit yourself.")
    return redirect(url_for("job_page", link=j["link"]) + "#apply")


@app.post("/state")
def set_state():
    j, state = chosen_job(), request.form.get("state", "")
    states = load("status.json", {})
    if state in ("Applied", "Skipped"):
        states[j["link"]] = state
    else:
        states.pop(j["link"], None)
    save("status.json", states)
    return redirect(url_for("home") if state else url_for("job_page", link=j["link"]))


def already_running():
    # Windows lets two copies share the port, and the old one would keep answering.
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", 5000)) == 0


if __name__ == "__main__":
    if already_running():
        sys.exit("\nThe app is already running in another window. Close that black window first, then start it again.\n")
    if "--no-browser" not in sys.argv:
        threading.Timer(1, webbrowser.open, ["http://127.0.0.1:5000"]).start()
    app.run(host="127.0.0.1", port=5000)
