import json
import os
import smtplib
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from pathlib import Path

import requests

import match
import report

ROOT = Path(__file__).parent
SEEN_FILE = ROOT / "seen.json"
PROFILE_FILE = ROOT / "data" / "profile.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (job-finder)"}
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
    "remoteok": "https://remoteok.com/api",
    "remotive": "https://remotive.com/api/remote-jobs",
}


def read_list(filename):
    lines = (ROOT / filename).read_text(encoding="utf-8").splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


def get(url, **params):
    r = requests.get(url, params=params or None, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def job(company, title, location, link, text="", apply="", detail="", remote=False):
    """apply: direct form address. detail: where to fetch a missing description."""
    return {"company": company, "title": title or "", "location": location or "", "link": link,
            "text": text or "", "apply": apply, "detail": detail, "remote": bool(remote)}


def fetch_workday(company):
    # company looks like: nvidia.wd5/NVIDIAExternalCareerSite
    host, site = company.split("/")
    tenant = host.split(".")[0]
    base = f"https://{host}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{tenant}/{site}"
    found = []
    for offset in range(0, 400, 20):
        r = requests.post(f"{api}/jobs", timeout=30,
                          json={"limit": 20, "offset": offset, "searchText": "intern"})
        r.raise_for_status()
        posts = r.json().get("jobPostings", [])
        for p in posts:
            path = p.get("externalPath", "")
            place = p.get("locationsText", "")
            if not match.countries_in(place):  # "2 Locations": the path names the first one
                place = f"{place} ({path.split('/')[2].replace('-', ' ')})" if path.count("/") > 2 else place
            found.append(job(tenant, p.get("title"), place, f"{base}/{site}{path}", detail=api + path))
        if len(posts) < 20:
            break
    return found


def fetch_amazon():
    found = []
    for offset in range(0, 600, 100):
        rows = get("https://www.amazon.jobs/en/search.json", base_query="intern",
                   result_limit=100, offset=offset)["jobs"]
        found += [job("amazon", j["title"], j.get("location"), "https://www.amazon.jobs" + j["job_path"],
                      f"{j.get('description', '')}<p>Basic qualifications</p>{j.get('basic_qualifications', '')}"
                      f"<p>Preferred qualifications</p>{j.get('preferred_qualifications', '')}") for j in rows]
        if len(rows) < 100:
            break
    return found


def fetch_smartrecruiters(company):
    api = f"https://api.smartrecruiters.com/v1/companies/{company}/postings"
    found = []
    for offset in range(0, 400, 100):
        rows = get(api, q="intern", limit=100, offset=offset)["content"]
        for j in rows:
            place = j.get("location") or {}
            found.append(job(company, j["name"], place.get("fullLocation") or place.get("city"),
                             f"https://jobs.smartrecruiters.com/{company}/{j['id']}",
                             detail=f"{api}/{j['id']}", remote=place.get("remote")))
        if len(rows) < 100:
            break
    return found


def fetch_arbeitnow():
    found = []
    for page in range(1, 4):
        found += [job(j["company_name"], j["title"], j.get("location"), j["url"],
                      j.get("description"), remote=j.get("remote"))
                  for j in get("https://www.arbeitnow.com/api/job-board-api", page=page)["data"]]
    return found


def fetch(source, company):
    if source == "workday":
        return fetch_workday(company)
    if source == "amazon":
        return fetch_amazon()
    if source == "smartrecruiters":
        return fetch_smartrecruiters(company)
    if source == "arbeitnow":
        return fetch_arbeitnow()
    data = get(URLS[source].format(company))
    if source == "greenhouse":
        return [job(company, j["title"], (j.get("location") or {}).get("name"), j["absolute_url"], j.get("content"),
                    apply=f"https://job-boards.greenhouse.io/embed/job_app?for={company}&token={j['id']}")
                for j in data["jobs"]]
    if source == "ashby":
        return [job(company, j["title"],
                    "; ".join([j.get("location") or ""] + [x.get("location", "") for x in j.get("secondaryLocations") or []]),
                    j["jobUrl"], j.get("descriptionHtml") or j.get("descriptionPlain"),
                    apply=j.get("applyUrl") or "", remote=j.get("isRemote")) for j in data["jobs"]]
    if source == "remoteok":
        return [job(j["company"], j["position"], j.get("location") or "Remote", j["url"],
                    j.get("description"), remote=True) for j in data if "position" in j]
    if source == "remotive":
        return [job(j["company_name"], j["title"], j.get("candidate_required_location") or "Remote", j["url"],
                    j.get("description"), remote=True) for j in data["jobs"]]
    return [job(company, j["text"],
                "; ".join((j.get("categories") or {}).get("allLocations") or [(j.get("categories") or {}).get("location") or ""]),
                j["hostedUrl"],
                (j.get("description") or "") + "".join(f"<p>{p.get('text', '')}</p>{p.get('content', '')}" for p in j.get("lists") or [])
                + "<p>About us</p>" + (j.get("additional") or ""),
                apply=j.get("applyUrl") or j["hostedUrl"] + "/apply", remote=j.get("workplaceType") == "remote")
            for j in data]


def safe_fetch(line):
    try:
        source, company = line.split()
        return line, fetch(source, company)
    except Exception as error:
        print(f"{line}: {type(error).__name__}")
        return line, None


def add_description(j):
    """Workday and SmartRecruiters leave descriptions out of their lists."""
    try:
        data = get(j["detail"])
        if "jobPostingInfo" in data:
            j["text"] = data["jobPostingInfo"].get("jobDescription") or ""
        else:
            sections = data["jobAd"]["sections"]
            j["text"] = "".join(f"<p>{sections.get(k, {}).get('title', '')}</p>{sections.get(k, {}).get('text', '')}"
                                for k in ("jobDescription", "qualifications", "additionalInformation"))
    except Exception:
        pass  # Shown as "Check yourself"


def load_profile():
    """The daily workflow passes the profile as a secret; the app saves it in data/."""
    raw = os.getenv("PROFILE_JSON")
    if not raw and PROFILE_FILE.exists():
        raw = PROFILE_FILE.read_text(encoding="utf-8")
    return json.loads(raw) if raw else None


def collect(profile, progress=lambda text: None):
    """Returns early-career matches, all tech roles, the number of working feeds and the failed feeds."""
    feeds = read_list("companies.txt")
    progress(f"Checking {len(feeds)} job feeds")
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(safe_fetch, feeds))
    failed = [line for line, found in results if found is None]
    tech = {}
    for _, found in results:
        for j in found or []:
            j["category"] = report.category(j["title"])
            if j["category"] and j["link"].startswith("http"):
                j["level"] = match.level(j["title"], j["text"])
                tech[j["link"]] = j
    early = [j for j in tech.values() if j["level"] and match.wanted(j, profile)]
    thin = [j for j in early if j["detail"] and not j["text"]]
    progress(f"Reading {len(early)} early-career jobs")
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(add_description, thin))
    for j in early:
        match.analyse(j, profile)
    order = list(match.LABELS)
    home = (profile or {}).get("home")
    # Within each group: jobs you can take without a visa, then internships, then the best skill match.
    early.sort(key=lambda j: (order.index(j["status"]), not (home in j["countries"] or j["remote"] and not j["countries"]),
                              j["level"] != "internship", -j["score"], j["company"].lower()))
    return early, list(tech.values()), len(feeds) - len(failed), failed


def main():
    profile = load_profile()
    early, tech, working, failed = collect(profile, print)
    seen = set(json.loads(SEEN_FILE.read_text() or "[]")) if SEEN_FILE.exists() else set()
    for j in early:
        j["new"] = j["link"] not in seen
    new = [j for j in early if j["new"]]

    body = report.email_page(new, early, working, failed, bool(profile))
    full = report.full_page(early)
    print(f"{len(new)} new, {len(early)} open early-career jobs, {len(tech)} tech roles")

    address = os.getenv("EMAIL_ADDRESS")
    password = os.getenv("EMAIL_APP_PASSWORD")
    if not (address and password):
        (ROOT / "preview.html").write_text(body, encoding="utf-8")
        (ROOT / "all_jobs.html").write_text(full, encoding="utf-8")
        print("Saved preview.html and all_jobs.html. Nothing was emailed.")
        return

    fits = sum(j["status"] == "eligible" for j in new)
    close = sum(j["status"] == "almost" for j in new)
    msg = EmailMessage()
    msg["Subject"] = (f"🚀 {fits} new jobs you fit, {close} you almost fit" if profile
                      else f"🚀 {len(new)} new jobs, {len(early)} open")
    msg["From"] = msg["To"] = address
    msg.set_content("Open this email in HTML view.")
    msg.add_alternative(body, subtype="html")
    msg.add_attachment(full.encode("utf-8"), maintype="text", subtype="html",
                       filename="all_jobs.html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(address, password)
        server.send_message(msg)
    seen.update(j["link"] for j in new)
    SEEN_FILE.write_text(json.dumps(sorted(seen), indent=2))


if __name__ == "__main__":
    main()
