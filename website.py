"""The website the daily email links to.

GitHub Pages is public, so the jobs and how they match you are encrypted. The key is only in the email's link, after the #,
a part of the address that browsers never send to a server.
"""
import base64
import gzip
import hashlib
import json
import os
from datetime import date
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import company
import match
import report

PAGE = Path(__file__).parent / "templates" / "site.html"
LONGEST = 7000  # letters of a description


def key_from(secret):
    """The same secret gives the same key, so the links in older emails keep working."""
    return hashlib.scrypt(secret.encode(), salt=b"job-finder website", n=2**14, r=8, p=1, dklen=32)


def encode(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def job_id(j):
    return hashlib.sha256(j["link"].encode()).hexdigest()[:12]


def link(address, key, j=None):
    return f"{address if address.endswith('.html') else address.rstrip('/') + '/'}#k={encode(key)}" + (f"&job={job_id(j)}" if j else "")


def contents(early, shown, feeds, has_profile):
    today = {j["link"] for j in shown}
    rows = []
    for j, row in zip(early, report.rows_for_page(early)):
        text = match.plain(j["text"])
        rows.append(row | {"id": job_id(j), "today": j["link"] in today, "app": report.app_link(j),
                           "text": text[:LONGEST] + (" …" if len(text) > LONGEST else "")})
    skills, described = report.top_skills(early)
    return {"date": f"{date.today():%A, %d %B %Y}", "feeds": feeds, "profile": has_profile, "jobs": rows,
            "labels": match.LABELS, "tiers": company.LABELS, "skills": skills, "described": described,
            "unlocks": [[s, n, match.LEARN.get(s)] for s, n in match.unlocks(early)] if has_profile else [],
            "searches": report.SEARCHES | report.CAREERS}


def make(data, key):
    nonce = os.urandom(12)
    box = nonce + AESGCM(key).encrypt(nonce, gzip.compress(json.dumps(data).encode()), None)
    return PAGE.read_text(encoding="utf-8").replace("__BOX__", base64.b64encode(box).decode())
