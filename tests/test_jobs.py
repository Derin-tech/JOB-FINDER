import json

import company
import jobs
import match
import report

ME = {"skills": ["Python"], "grad_year": 2029, "degree": "bachelor", "home": "India", "experience": 0, "countries": [],
      "remote": True, "levels": ["internship", "entry"]}


def make(n, company="c", status="eligible"):
    j = jobs.job(f"{company}{n}", "Software Intern", "Pune, India", f"https://x.test/{status}/{n}", "Requirements<br>Python")
    return j | {"category": "Software Engineering", "level": "internship", "status": status}


def test_hints():
    assert jobs.level_hint("Internship") == "internship" and jobs.level_hint("Full-time", "Any (new grads ok)") == "entry"
    assert jobs.level_hint("FullTime") == "" and jobs.level_hint("International") == ""


def test_yc_page(monkeypatch):
    row = {"companyName": "Tiny", "title": "Engineer", "location": "Remote", "url": "/companies/t/jobs/1", "type": "Full-time",
           "minExperience": "Any (new grads ok)", "description": "# About\n\nWe're small", "skills": ["Python", "C++"]}
    monkeypatch.setattr(jobs, "yc_page", lambda url: {"jobPostings": [row], "job": row})
    j = jobs.fetch("yc", "india")[0]
    assert j["hint"] == "entry" and "India" in match.countries_in(j["location"])
    jobs.add_description(j)
    assert "We're small" in match.plain(j["text"]) and match.skills_in(match.plain(j["text"])) == ["Python", "C++"]


def test_adzuna(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "a"), monkeypatch.setenv("ADZUNA_APP_KEY", "b")
    row = {"title": "<strong>Software</strong> Intern", "company": {"display_name": "X"}, "location": {"display_name": "Pune, India"}, "redirect_url": "https://a.test"}
    monkeypatch.setattr(jobs, "get", lambda url, **p: {"results": [row]})
    assert jobs.fetch("adzuna", "in")[0]["title"] == "Software Intern"


def test_email_is_short_and_the_rest_waits(tmp_path, monkeypatch):
    early = [company.describe(match.analyse(make(n), ME), "") for n in range(30)]
    blocked = match.analyse(make(1, status="blocked") | {"text": "Requirements<br>Python<br>Pursuing a PhD"}, ME)
    company.describe(blocked, "")
    monkeypatch.setattr(jobs, "SEEN_FILE", tmp_path / "seen.json")
    monkeypatch.setattr(jobs, "load_profile", lambda: ME)
    monkeypatch.setattr(jobs, "closed", lambda j: False)
    monkeypatch.setattr(jobs, "collect", lambda *_: (early + [blocked], [], 1, []))
    monkeypatch.setenv("EMAIL_ADDRESS", "me@example.com"), monkeypatch.setenv("EMAIL_APP_PASSWORD", "x")
    sent = []

    class Mail:
        def __init__(self, *_): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def login(self, *_): pass
        def send_message(self, message): sent.append(message)
    monkeypatch.setattr(jobs.smtplib, "SMTP_SSL", Mail)
    jobs.main()
    first = set(json.loads((tmp_path / "seen.json").read_text()))
    assert len(first) == report.LIMITS["eligible"] + 1  # those shown, and the one you cannot apply for
    jobs.main()
    second = set(json.loads((tmp_path / "seen.json").read_text()))
    assert len(second - first) == report.LIMITS["eligible"] and len(sent) == 2
    assert "8 jobs you fit" in sent[0]["Subject"]
    assert [x.get_filename() for x in sent[0].iter_attachments()] == ["all_jobs.html", "job_report.pdf"]


def test_old_himalayas_posts_are_left_out(monkeypatch):
    import time
    row = {"companyName": "X", "title": "Software Intern", "locationRestrictions": ["India"], "guid": "https://h.test/1", "description": "",
           "employmentType": "Intern", "seniority": ["Entry-level"]}
    rows = [row | {"pubDate": time.time() - 200 * 86400}, row | {"pubDate": time.time() - 86400}]
    monkeypatch.setattr(jobs, "get", lambda *a, **k: {"jobs": rows, "totalCount": 2})
    assert len(jobs.fetch("himalayas", "intern")) == 1


def test_rating_gigs_are_not_tech_jobs():
    assert report.category("Shape the Future of AI - Malayalam Talent Hub") is None
    assert report.category("Test Job") is None and report.category("Mapping Test 1") is None and report.category("Test Engineer") == "QA / Testing"


def test_level_is_read_from_the_description_when_the_list_has_none(monkeypatch):
    def unclear(title, place, n):
        j = jobs.job("c", title, place, f"https://x.test/{n}", detail=f"https://x.test/api/{n}")
        jobs.prepare(j)
        return j
    read = []
    def add(j):
        read.append(j["title"])
        j["text"] = "Requirements<br>0-1 years of experience" if j["title"] == "Software Engineer" else "Requirements<br>5+ years of experience"
    monkeypatch.setattr(jobs, "add_description", add)
    rows = [unclear("Software Engineer", "Pune, India", 1), unclear("Backend Engineer", "Pune, India", 2), unclear("Senior Software Engineer", "Pune, India", 3),
            unclear("Data Engineer", "Berlin, Germany", 4)]
    jobs.add_levels(rows, ME | {"countries": ["India"]})
    assert sorted(read) == ["Backend Engineer", "Software Engineer"] and [j["level"] for j in rows] == ["entry", None, None, None]


def test_network_trouble_does_not_drop_companies(monkeypatch):
    import find_companies
    import requests
    def offline(*_): raise requests.ConnectionError
    monkeypatch.setattr(find_companies, "fetch", offline)
    assert find_companies.check("lever cred", {"lever cred"}) and not find_companies.check("lever other", {"lever cred"})
    gone = requests.Response()
    gone.status_code = 404
    def missing(*_): raise requests.HTTPError(response=gone)
    monkeypatch.setattr(find_companies, "fetch", missing)
    assert not find_companies.check("lever cred", {"lever cred"})
