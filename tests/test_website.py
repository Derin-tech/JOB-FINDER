import base64
import gzip
import json
import re

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import jobs
import report
import website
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
    assert jobs.make_site(early, early, 3, True, "password") is None and not (tmp_path / "site").exists()
    monkeypatch.setenv("SITE_URL", "https://me.test/jobs")
    assert jobs.make_site(early, early, 3, True, "password")().startswith("https://me.test/jobs/#k=")
    assert (tmp_path / "site" / "index.html").exists()
    monkeypatch.setattr(website, "make", lambda *_: 1 / 0)
    assert jobs.make_site(early, early, 3, True, "password") is None
