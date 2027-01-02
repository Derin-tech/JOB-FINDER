import io
from datetime import date, timedelta

import pytest

import app as site
import match
from test_resume import TEXT

LINK = "https://jobs.example.com/1"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "DATA", tmp_path)
    monkeypatch.setattr(site, "start_search", lambda profile: None)
    monkeypatch.setattr(site, "HOSTS", {"localhost"})
    return site.app.test_client()


def ready(client):
    client.post("/resume", data={"file": (io.BytesIO(TEXT.encode()), "cv.txt")})
    profile = site.load("profile.json", None)
    job = {"company": "x", "title": "Backend Intern", "location": "Pune, India", "link": LINK, "apply": "", "detail": "",
           "text": "Requirements\nPython\nDocker", "category": "Backend", "level": "internship", "remote": False}
    site.save("jobs.json", {"date": "today", "feeds": 1, "failed": [], "jobs": [match.analyse(job, profile)]})


def test_from_resume_to_applied(client):
    assert client.get("/").location == "/profile"
    ready(client)
    assert b"asha@example.com" in client.get("/profile").data
    assert b"Backend Intern" in client.get("/").data
    page = client.get("/job", query_string={"link": LINK}).data
    assert b"Almost there" in page and b"Missing: Docker" in page
    client.post("/tailor", data={"link": LINK})
    assert b"Download DOCX" in client.get("/job", query_string={"link": LINK}).data
    assert client.get("/download", query_string={"link": LINK}).data[:2] == b"PK"
    client.post("/state", data={"link": LINK, "state": "Applied"})
    entry = site.load_tracker()[LINK]
    assert entry["state"] == "Applied" and entry["applied"] == date.today().isoformat()


def test_daily_profile_has_no_personal_details(client):
    ready(client)
    daily = client.get("/profile").data.decode().split('aria-label="Profile for the daily email"')[1]
    assert "skills" in daily and "asha" not in daily.lower()


def test_other_sites_are_refused(client):
    assert client.post("/search", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/profile", headers={"Host": "evil.example:5000"}).status_code == 403


def test_job_that_is_not_here(client):
    ready(client)
    response = client.get("/job", query_string={"link": "javascript:alert(1)"})
    assert response.status_code == 404 and b'href="javascript' not in response.data


def test_daily_text_follows_unsaved_choices_and_matches_the_saved_profile(client):
    import json
    sync = pytest.importorskip("playwright.sync_api")
    ready(client)
    with sync.sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:
            pytest.skip("Edge is not installed")
        page = browser.new_page()
        page.set_content(client.get("/profile").data.decode())
        page.check("input[name=skills][value=Docker]")
        page.check("input[name=countries][value=Japan]")
        page.fill("input[name=grad_year]", "2029")
        page.uncheck("input[name=remote]")
        live = json.loads(page.input_value("#daily"))
        form = page.evaluate("[...new FormData(document.getElementById('details'))]")
        browser.close()
    assert "Docker" in live["skills"] and live["countries"] == ["Japan"] and live["grad_year"] == 2029 and not live["remote"]
    data = {}
    for key, value in form:
        data.setdefault(key, []).append(value)
    client.post("/profile", data=data)
    saved = site.load("profile.json", None)
    assert live == {k: saved[k] for k in live}


def test_save_and_find_jobs_are_separate(client, monkeypatch):
    searches = []
    ready(client)
    monkeypatch.setattr(site, "start_search", searches.append)
    assert client.post("/profile", data={"grad_year": "2028", "next": "save"}).location == "/profile"
    assert searches == [] and site.load("profile.json", None)["grad_year"] == 2028
    assert client.post("/profile", data={"grad_year": "2029", "next": "find"}).location == "/"
    assert searches[0]["grad_year"] == 2029


def test_tracking_stage_dates_and_reminders(client):
    ready(client)
    soon = (date.today() + timedelta(days=1)).isoformat()
    client.post("/track", data={"link": LINK, "state": "Interview", "applied": "2026-12-20", "next": soon, "next_what": "Interview", "note": "Ask about <team>"})
    page = client.get("/applications").data.decode()
    assert "Interview tomorrow: Backend Intern at x" in page and "2026-12-20" in page and "Ask about &lt;team&gt;" in page
    assert "Interview tomorrow" in client.get("/").data.decode()
    client.post("/track", data={"link": LINK, "state": "Offer", "applied": "2026-12-20", "next": "", "note": ""})
    entry = site.load_tracker()[LINK]
    assert [h["state"] for h in entry["history"]] == ["Interview", "Offer"] and entry["next"] == ""


def test_going_straight_to_interview_counts_as_sent(client):
    ready(client)
    client.post("/track", data={"link": LINK, "state": "Interview", "applied": "", "next": "", "note": ""})
    assert "<b>1</b> <span>sent</span>" in client.get("/applications").data.decode()


def test_follow_up_after_silence(client):
    ready(client)
    client.post("/state", data={"link": LINK, "state": "Applied"})
    tracker = site.load_tracker()
    assert site.reminders(tracker) == []
    tracker[LINK]["history"][-1]["date"] = (date.today() - timedelta(days=12)).isoformat()
    assert "No news for 12 days" in site.reminders(tracker)[0]["text"]


def test_tracked_job_survives_a_new_search(client):
    ready(client)
    client.post("/state", data={"link": LINK, "state": "Applied"})
    site.save("jobs.json", {"date": "today", "feeds": 1, "failed": [], "jobs": []})
    assert client.get("/job", query_string={"link": LINK}).status_code == 200


def test_clearing_and_old_status_file(client):
    ready(client)
    site.save("status.json", {LINK: "Skipped"})
    assert site.load_tracker()[LINK]["state"] == "Skipped"
    client.post("/track", data={"link": LINK, "state": ""})
    assert site.load_tracker() == {}


def test_added_job_is_matched_and_kept(client):
    ready(client)
    text = "Requirements\nStrong Python skills\nExperience with Docker\n<script>alert(1)</script> and a friendly attitude to learning new things"
    form = {"title": "ML Intern", "company": "Tiny Startup", "location": "Kochi, India", "link": "", "text": text}
    assert client.post("/add", data=form | {"link": "javascript:alert(1)"}).status_code == 400
    assert client.post("/add", data=form | {"text": "short"}).status_code == 400
    page = client.get(client.post("/add", data=form).location).data.decode()
    assert "Almost there" in page and "Missing: Docker" in page and "<script>alert(1)" not in page and "Apply by hand" not in page
    assert "Tiny Startup" in client.get("/").data.decode()
    client.post("/tailor", data={"link": site.load("added.json", [])[0]["link"]})
    assert list((site.DATA / "resumes").glob("*.docx"))


def test_email_link_fetches_a_job_the_last_search_did_not_have(client, monkeypatch):
    ready(client)
    link, feed = "https://jobs.example.com/new", site.jobs.read_list("companies.txt")[0]
    row = site.jobs.job("y", "Data Intern", "Pune, India", link, "Requirements<br>Python") | {"source": "lever", "feed": feed}
    monkeypatch.setattr(site.jobs, "safe_fetch", lambda line: (line, [row]))
    assert b'action="/fetch"' in client.get("/job", query_string={"link": link, "feed": feed}).data
    assert b'action="/fetch"' not in client.get("/job", query_string={"link": link, "feed": "lever not-listed"}).data
    assert client.post("/fetch", data={"link": link, "feed": "lever not-listed"}).status_code == 400
    page = client.get(client.post("/fetch", data={"link": link, "feed": feed}).location)
    assert page.status_code == 200 and b"Data Intern" in page.data
    closed = client.post("/fetch", data={"link": link + "/gone", "feed": feed})
    assert client.get(closed.location).status_code == 404


def test_restarts_only_when_files_changed_and_nothing_is_running(client, monkeypatch):
    started = []
    monkeypatch.setattr(site.threading, "Timer", lambda *a: type("T", (), {"start": lambda self: started.append(a)})())
    ready(client)
    monkeypatch.setattr(site, "started", site.files())
    assert b"The app was updated" not in client.get("/").data and not started
    monkeypatch.setattr(site, "started", {"app.py": 0})
    monkeypatch.setitem(site.search, "running", True)
    client.get("/")
    assert not started
    monkeypatch.setitem(site.search, "running", False)
    client.get("/progress")
    client.post("/state", data={"link": LINK, "state": "Saved"})
    assert not started and not site.working["posts"]
    assert b"The app was updated" in client.get("/").data and started[0][2] == [site.RESTART]


def test_error_page_is_friendly(client, monkeypatch):
    ready(client)
    monkeypatch.setattr(site.match, "advice", lambda j: 1 / 0)
    response = client.get("/job", query_string={"link": LINK})
    assert response.status_code == 500 and b"ZeroDivisionError" in response.data and b"start.bat" in response.data


def test_calendar_report_and_letters(client):
    ready(client)
    client.post("/track", data={"link": LINK, "state": "Interview", "next": "2027-02-03", "next_what": "Call, online"})
    text = client.get("/calendar.ics").data.decode()
    assert "DTSTART;VALUE=DATE:20270203" in text and "Call\\, online: Backend Intern" in text and text.endswith("END:VCALENDAR\r\n")
    assert client.get("/report.pdf").data[:5] == b"%PDF-"
    page = client.get("/job", query_string={"link": LINK}).data.decode()
    letter = page.split('id="cover"')[1].split("</textarea>")[0]
    assert "Python" in letter and "Docker" not in letter.split("One example")[0]


def test_prepare_review_and_send(client, monkeypatch):
    import json
    import time
    opened = []
    monkeypatch.setattr(site.subprocess, "Popen", lambda args, **k: opened.append(json.loads(open(args[2], encoding="utf-8").read())))
    ready(client)
    client.post("/profile", data={"name": "Asha Rao", "home": "India", "city": "Kochi", "grad_year": "2029"})
    client.post("/tailor", data={"link": LINK})
    client.post("/autofill", data={"link": LINK, "use_letter": "on", "letter": "Hi [One sentence: why them?]"})
    assert not opened
    client.post("/autofill", data={"link": LINK, "letter": "not ticked"})
    assert opened[0]["profile"]["city"] == "Kochi" and opened[0]["letter"] == ""
    client.post("/autofill", data={"link": LINK})
    assert len(opened) == 1  # one window for each job
    path, order = site.apply_file(LINK), site.apply_file(LINK).with_suffix(".send")
    status = {"state": "review", "time": time.time(), "link": LINK, "can_send": True, "missing": ["Why us?"], "answers": [], "digest": "abc"}
    path.write_text(json.dumps(status))
    assert client.post("/send", data={"link": LINK, "digest": "abc"}).status_code == 409
    path.write_text(json.dumps(status | {"missing": []}))
    assert client.post("/send", data={"link": LINK, "digest": "old"}).status_code == 409 and not order.exists()
    assert client.post("/send", data={"link": LINK, "digest": "abc"}).status_code == 200 and order.read_text() == "abc"
    path.write_text(json.dumps(status | {"time": time.time() - 60}))
    assert client.get("/apply-status", query_string={"link": LINK}).json["state"] == "closed"
    path.write_text(json.dumps({"state": "sent", "time": time.time(), "link": LINK}))
    client.get("/")
    assert site.load_tracker()[LINK]["state"] == "Applied"
    client.post("/autofill", data={"link": LINK})
    assert len(opened) == 1  # never twice for the same job
    assert client.post("/send", data={"link": LINK, "digest": "abc"}).status_code == 409


def test_saved_answers_stay_out_of_the_daily_text(client):
    ready(client)
    client.post("/profile", data={"grad_year": "2029", "city": "Kochi", "pay": "30000 a month"})
    daily = client.get("/profile").data.decode().split('aria-label="Profile for the daily email"')[1].split("</textarea>")[0]
    assert "Kochi" not in daily and "30000" not in daily and site.load("profile.json", None)["city"] == "Kochi"


def test_website_link_opens_only_a_job(monkeypatch):
    home = "http://127.0.0.1:5000"
    url = lambda raw: site.address(["app.py", "--open", raw])
    assert url("jobradar:job?link=https%3A%2F%2Fx.test%2F1%3Fa%3D1%26b&feed=lever%20a") == home + "/job?link=https%3A%2F%2Fx.test%2F1%3Fa%3D1%26b&feed=lever%20a"
    assert url("jobradar:job?link=file%3A%2F%2Fx") == url("https://x.test") == url("") == site.address(["app.py"]) == site.address(["app.py", "--open"]) == home
    opened = []
    monkeypatch.setattr(site, "already_running", lambda: True), monkeypatch.setattr(site.webbrowser, "open", opened.append)
    monkeypatch.setattr(site.sys, "argv", ["app.py", "--open", "jobradar:job?link=https%3A%2F%2Fx.test"])
    site.main()
    assert opened == [home + "/job?link=https%3A%2F%2Fx.test"]


def test_app_starts(monkeypatch):
    ran = []
    monkeypatch.setattr(site.app, "run", lambda **options: ran.append(options)), monkeypatch.setattr(site, "started", None)
    site.serve()  # loads every page of the app
    assert ran == [{"host": "127.0.0.1", "port": 5000}]


def test_interview_keeps_an_applied_date(client):
    ready(client)
    client.post("/track", data={"link": LINK, "state": "Interview", "applied": ""})
    assert site.load_tracker()[LINK]["applied"] == date.today().isoformat()
    client.post("/track", data={"link": LINK, "state": "Interview", "applied": "2026-12-20"})
    client.post("/track", data={"link": LINK, "state": "Offer", "applied": "2026-12-20"})
    client.post("/track", data={"link": LINK, "state": "Interview", "applied": ""})
    assert site.load_tracker()[LINK]["applied"] == "2026-12-20"


def test_search_marks_new_jobs(client, monkeypatch):
    ready(client)
    old = site.load("jobs.json", None)["jobs"][0]
    monkeypatch.setattr(site.jobs, "collect", lambda *_: ([dict(old), old | {"link": LINK + "1"}], [], 1, []))
    site.run_search(site.load("profile.json", None))
    assert [j["new"] for j in site.load("jobs.json", None)["jobs"]] == [False, True]
