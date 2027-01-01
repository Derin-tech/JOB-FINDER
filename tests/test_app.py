import io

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
    assert site.load("status.json", {}) == {LINK: "Applied"}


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
