import base64
import gzip
import json
import re

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import company
import jobs
import match
import report
import website
from test_jobs import ME, make
from test_report import some_jobs

KEY = website.key_from("secret")


def opened(page, key):
    box = base64.b64decode(re.search(r'id="box">([^<]+)<', page)[1])
    return json.loads(gzip.decompress(AESGCM(key).decrypt(box[:12], box[12:], None)))


def test_page_is_unreadable_without_the_key():
    early = some_jobs()
    page = website.make(website.contents(early, early[:1], 3, True), KEY)
    assert early[0]["link"] not in page and early[0]["title"] not in page and website.encode(KEY) not in page
    data = opened(page, KEY)
    assert [j["link"] for j in data["jobs"]] == [j["link"] for j in early] and [j["today"] for j in data["jobs"]].count(True) == 1
    with pytest.raises(InvalidTag):
        opened(page, website.key_from("other"))


def test_email_links_to_the_website():
    early = some_jobs()
    page = report.email_page(early, early, 3, [], True, lambda j=None: website.link("https://me.test/jobs", KEY, j))
    assert "https://me.test/jobs/#k=" in page and f"&amp;job={website.job_id(early[0])}" in page
    assert page.index("Open my job website") < page.index("View and apply")


def test_no_website_without_an_address_or_after_an_error(monkeypatch, tmp_path):
    early = some_jobs()
    monkeypatch.setattr(jobs, "ROOT", tmp_path)
    monkeypatch.delenv("SITE_URL", raising=False)
    assert jobs.make_site(early, early, 3, ME, "password") is None and not (tmp_path / "site").exists()
    monkeypatch.setenv("SITE_URL", "https://me.test/jobs")
    assert jobs.make_site(early, early, 3, ME, "password")().startswith("https://me.test/jobs/#k=")
    assert (tmp_path / "site" / "index.html").exists()
    monkeypatch.setattr(website, "make", lambda *_: 1 / 0)
    assert jobs.make_site(early, early, 3, ME, "password") is None


def test_filter_facts():
    def facts(text="", title="Software Intern", place="Pune, India", remote=False):
        j = make(1) | {"text": text, "title": title, "location": place, "remote": remote}
        company.describe(match.analyse(j, ME), text)
        return website.traits(j, match.plain(text), "India")
    plain = facts("We build hybrid cloud tools. Part-time and full-time employees get benefits.")
    assert plain["place"] == "Office" and plain["local"] and plain["novisa"] and plain["noexp"] and not plain["parttime"]
    assert facts("This is a hybrid role.")["place"] == "Hybrid" and facts("3 days a week in the office")["place"] == "Hybrid"
    assert facts(remote=True, place="Remote")["place"] == "Remote" and facts(remote=True, place="Remote")["novisa"]
    away = facts("We provide visa sponsorship, and the internship can convert to full-time.", "Intern, Summer 2027", "Berlin, Germany")
    assert away["visahelp"] and away["leads"] and away["season"] == "Summer 2027" and not away["novisa"]
    assert not facts("We do not provide visa sponsorship.")["visahelp"]
    assert facts("This is a part-time role.")["parttime"] and not facts("Requirements<br>2+ years of experience")["noexp"]


def test_site_only_sends_nothing_and_marks_nothing(monkeypatch, tmp_path):
    early = some_jobs()
    monkeypatch.setattr(jobs, "ROOT", tmp_path), monkeypatch.setattr(jobs, "SEEN_FILE", tmp_path / "seen.json")
    monkeypatch.setattr(jobs, "load_profile", lambda: ME), monkeypatch.setattr(jobs, "closed", lambda j: False)
    monkeypatch.setattr(jobs, "collect", lambda *_: (early, [], 1, []))
    monkeypatch.setattr(jobs.smtplib, "SMTP_SSL", lambda *_: pytest.fail("sent an email"))
    monkeypatch.setenv("EMAIL_ADDRESS", "me@example.com"), monkeypatch.setenv("EMAIL_APP_PASSWORD", "secret"), monkeypatch.setenv("SITE_URL", "https://me.test")
    jobs.main(site_only=True)
    data = opened((tmp_path / "site" / "index.html").read_text(encoding="utf-8"), KEY)
    assert len(data["jobs"]) == len(early) and not any(j["today"] for j in data["jobs"]) and not (tmp_path / "seen.json").exists()


def test_every_country_is_on_the_globe():
    assert set(website.PLACES) == set(match.COUNTRIES)


def test_nothing_is_published_without_a_password(monkeypatch, tmp_path):
    early = some_jobs()
    monkeypatch.setattr(jobs, "ROOT", tmp_path), monkeypatch.setenv("SITE_URL", "https://me.test")
    for password in (None, ""):
        assert jobs.make_site(early, early, 3, ME, password) is None
    assert not (tmp_path / "site").exists()
