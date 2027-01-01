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
    assert "<b>1</b> sent" in client.get("/applications").data.decode()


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
