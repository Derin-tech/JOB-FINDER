"""The website the daily email links to.

GitHub Pages is public, so the jobs and how they match you are encrypted. The key is only in the email's link, after the #,
a part of the address that browsers never send to a server.
"""
import base64
import gzip
import hashlib
import json
import os
import re
from datetime import date
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import company
import match
import report

PAGE = Path(__file__).parent / "templates" / "site.html"
LONGEST = 7000  # letters of a description


# Facts for the filters. Each needs clear words in the posting, so a job can be missed but is rarely mislabelled.
HYBRID = re.compile(r"\bhybrid[ -](work\w*|role|schedule|model|position|environment|set-?up|policy|arrangement|office|job|team)|\b(work\w*|role|position|is|location|workplace)\W{1,3}hybrid\b(?! cloud)|"
                    r"\b\d\+? days? (a|per|each|/) ?week (in|at|from) (the |our |an? )?\w* ?office|\bin[- ](the |our )?office (at least )?\d\+? days", re.I)
PART_TIME = re.compile(r"\bpart[- ]time (intern\w*|position|role|job|work|opportunity|basis|student)|\bwork(ing)? part[- ]time", re.I)
LEADS_ON = re.compile(r"\bPPO\b|\bpre[- ]placement offer|\breturn offer|\b(convert\w*|conversion|transition\w*|lead(s|ing)?) (in)?to (a |an )?(full[- ]time|permanent)|"
                      r"\bfull[- ]time (conversion|offer)\b", re.I)
VISA_HELP = re.compile(r"\b(offer|provide|support|sponsor|help)\w*\b[^.\n]{0,40}\bvisas?\b|\bvisa (sponsorship|support|assistance)( is)? (available|provided|offered|included)", re.I)
SEASON = re.compile(r"\b(spring|summer|fall|autumn|winter)\b\W{0,3}(20\d\d)\b|\b(20\d\d)\W{0,3}(spring|summer|fall|autumn|winter)\b", re.I)


def traits(j, text, home):
    """What the website can filter by, besides what the match already found."""
    everything = f"{j['title']}\n{j['location']}\n{text}"
    local = home in j["countries"]
    season = SEASON.search(j["title"])
    return {"place": "Remote" if j["remote"] else "Hybrid" if "hybrid" in (j["title"] + j["location"]).lower() or HYBRID.search(text) else "Office",
            "local": local, "novisa": local or j["remote"] and (not j["countries"] or "worldwide" in j["location"].lower()),
            "visahelp": bool(VISA_HELP.search(text)) and not match.NO_SPONSOR.search(text),
            "noexp": bool(text) and not match.years_needed(text), "parttime": bool(PART_TIME.search(everything)), "leads": bool(LEADS_ON.search(text)),
            "season": f"{(season[1] or season[4]).title()} {season[2] or season[3]}" if season else "", "skills": match.skills_in(text)}


def key_from(secret):
    """The same secret gives the same key, so the links in older emails keep working."""
    return hashlib.scrypt(secret.encode(), salt=b"job-finder website", n=2**14, r=8, p=1, dklen=32)


def encode(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def job_id(j):
    return hashlib.sha256(j["link"].encode()).hexdigest()[:12]


def link(address, key, j=None):
    return f"{address if address.endswith('.html') else address.rstrip('/') + '/'}#k={encode(key)}" + (f"&job={job_id(j)}" if j else "")


def contents(early, shown, feeds, has_profile, home="India"):
    today = {j["link"] for j in shown}
    rows = []
    for j, row in zip(early, report.rows_for_page(early)):
        text = match.plain(j["text"])
        rows.append(row | {"id": job_id(j), "today": j["link"] in today, "app": report.app_link(j), **traits(j, text, home),
                           "text": text[:LONGEST] + (" …" if len(text) > LONGEST else "")})
    skills, described = report.top_skills(early)
    return {"date": f"{date.today():%A, %d %B %Y}", "feeds": feeds, "profile": has_profile, "home": home, "jobs": rows,
            "labels": match.LABELS, "tiers": company.LABELS, "skills": skills, "described": described,
            "unlocks": [[s, n, match.LEARN.get(s)] for s, n in match.unlocks(early)] if has_profile else [],
            "searches": report.SEARCHES | report.CAREERS}


def make(data, key):
    nonce = os.urandom(12)
    box = nonce + AESGCM(key).encrypt(nonce, gzip.compress(json.dumps(data).encode()), None)
    return PAGE.read_text(encoding="utf-8").replace("__BOX__", base64.b64encode(box).decode())
