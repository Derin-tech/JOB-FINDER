import html
import json
import os
import re
import smtplib
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from pathlib import Path

import requests

import company as employers
import match
import report

ROOT = Path(__file__).parent
SEEN_FILE = ROOT / "seen.json"
PROFILE_FILE = ROOT / "data" / "profile.json"
HEADERS = {"User-Agent": "job-finder/1.0"}
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
    "remoteok": "https://remoteok.com/api",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{}?details=true",
    "remotive": "https://remotive.com/api/remote-jobs",
}


def read_list(filename):
    lines = (ROOT / filename).read_text(encoding="utf-8").splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


def get(url, **params):
    r = requests.get(url, params=params or None, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def job(company, title, location, link, text="", apply="", detail="", remote=False, hint="", pay=""):
    """apply: direct form address. detail: where to fetch a missing description.
    hint: the level the feed states, for jobs whose title does not show it."""
    return {"company": company, "title": title or "", "location": location or "", "link": link,
            "text": text or "", "apply": apply, "detail": detail, "remote": bool(remote), "hint": hint, "pay": pay or ""}


def level_hint(*labels):
    text = " ".join(str(x or "") for x in labels).lower()
    if re.search(r"\bintern(ship)?\b|apprentice", text):
        return "internship"
    return "entry" if re.search(r"entry[ _-]?level|new grads ok", text) else ""


def fetch_workday(company, searches=(("intern", 400), ("intern India", 60))):
    # company looks like: nvidia.wd5/NVIDIAExternalCareerSite
    host, site = company.split("/")
    tenant = host.split(".")[0]
    base = f"https://{host}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{tenant}/{site}"
    found = {}
    for words, limit in searches:
        for offset in range(0, limit, 20):
            r = requests.post(f"{api}/jobs", timeout=30, headers=HEADERS,
                              json={"limit": 20, "offset": offset, "searchText": words})
            r.raise_for_status()
            posts = r.json().get("jobPostings", [])
            for p in posts:
                path = p.get("externalPath", "")
                place = p.get("locationsText", "")
                if not match.countries_in(place):  # "2 Locations": the path names the first one
                    place = f"{place} ({path.split('/')[2].replace('-', ' ')})" if path.count("/") > 2 else place
                found[path] = job(tenant, p.get("title"), place, f"{base}/{site}{path}", detail=api + path)
            if len(posts) < 20:
                break
    return list(found.values())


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
    found = {}
    for search in ({"q": "intern"}, {"country": "in"}):  # everything in India: these lists state the level
        for offset in range(0, 400, 100):
            rows = get(api, limit=100, offset=offset, **search)["content"]
            for j in rows:
                place = j.get("location") or {}
                found[j["id"]] = job(company, j["name"], place.get("fullLocation") or place.get("city"),
                                     f"https://jobs.smartrecruiters.com/{company}/{j['id']}",
                                     detail=f"{api}/{j['id']}", remote=place.get("remote"),
                                     hint=level_hint((j.get("experienceLevel") or {}).get("id")))
            if len(rows) < 100:
                break
    return list(found.values())


def yc_page(url):
    """Y Combinator puts the page's data in one attribute."""
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return json.loads(html.unescape(re.search(r'data-page="([^"]+)"', r.text)[1]))["props"]


def fetch_yc(page):
    """page: 'india', or a role such as 'software-engineer' for the whole world."""
    india = page == "india"
    rows = yc_page("https://www.ycombinator.com/jobs/" + ("location/india" if india else f"role/{page}"))["jobPostings"]
    found = []
    for j in rows:
        place = j.get("location") or ""
        if india and "India" not in match.countries_in(place):
            place += " (listed for India)"
        link = "https://www.ycombinator.com" + j["url"]
        found.append(job(j["companyName"], j["title"], place, link, detail=link,
                         remote="remote" in place.lower(), hint=level_hint(j.get("type"), j.get("minExperience")), pay=j.get("salaryRange")))
    return found


def fetch_himalayas(words):
    """Remote jobs open to India. words: 'intern' for all internships, or a search word for entry-level jobs."""
    search = {"employment_type": "Intern"} if words == "intern" else {"seniority": "Entry-level", "q": words}
    found, oldest = [], time.time() - 60 * 86400  # older posts are usually filled
    for page in range(1, 11):
        data = get("https://himalayas.app/jobs/api/search", country="IN", page=page, **search)
        found += [job(j["companyName"], j["title"], "; ".join(j.get("locationRestrictions") or []) or "Remote, worldwide",
                      j["guid"], j.get("description"), remote=True,
                      hint=level_hint(j.get("employmentType"), *(j.get("seniority") or [])),
                      pay=employers.amount(j.get("minSalary"), j.get("maxSalary"), j.get("currency"), j.get("salaryPeriod")))
                  for j in data["jobs"] if (j.get("pubDate") or time.time()) > oldest]
        if page * 20 >= data.get("totalCount", 0) or not data["jobs"]:
            break
    return found


def fetch_adzuna(country):
    """Optional: free key from https://developer.adzuna.com. Collects from many Indian job sites."""
    key = {"app_id": os.environ["ADZUNA_APP_ID"], "app_key": os.environ["ADZUNA_APP_KEY"]}
    found = []
    for words in ("software intern", "developer intern", "data intern", "junior developer", "graduate software engineer"):
        for page in (1, 2):
            rows = get(f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}", **key, what=words,
                       results_per_page=50, max_days_old=30)["results"]
            # Adzuna shortens descriptions, so the skills in them are not the full list.
            found += [job((j.get("company") or {}).get("display_name") or "Unknown", match.plain(j["title"]),
                          (j.get("location") or {}).get("display_name"), j["redirect_url"]) for j in rows]
            if len(rows) < 50:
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
    if source == "workday-india":
        return fetch_workday(company, [("intern India", 100)])
    if source == "amazon":
        return fetch_amazon()
    if source == "yc":
        return fetch_yc(company)
    if source == "himalayas":
        return fetch_himalayas(company)
    if source == "adzuna":
        return fetch_adzuna(company)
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
                    apply=j.get("applyUrl") or "", remote=j.get("isRemote"),
                    hint=level_hint(j.get("employmentType")), pay=(j.get("compensation") or {}).get("compensationTierSummary")) for j in data["jobs"]]
    if source == "workable":
        return [job(data.get("name") or company, j["title"], ", ".join(x for x in (j.get("city"), j.get("country")) if x),
                    j["url"], j.get("description"), remote=j.get("telecommuting"),
                    hint=level_hint(j.get("employment_type"), j.get("experience"))) for j in data["jobs"]]
    if source == "remoteok":
        return [job(j["company"], j["position"], j.get("location") or "Remote", j["url"],
                    j.get("description"), remote=True,
                    pay=employers.amount(j.get("salary_min"), j.get("salary_max"), "USD", "annual")) for j in data if "position" in j]
    if source == "remotive":
        return [job(j["company_name"], j["title"], j.get("candidate_required_location") or "Remote", j["url"],
                    j.get("description"), remote=True, pay=j.get("salary")) for j in data["jobs"]]
    return [job(company, j["text"],
                "; ".join((j.get("categories") or {}).get("allLocations") or [(j.get("categories") or {}).get("location") or ""]),
                j["hostedUrl"],
                (j.get("description") or "") + "".join(f"<p>{p.get('text', '')}</p>{p.get('content', '')}" for p in j.get("lists") or [])
                + "<p>About us</p>" + (j.get("additional") or ""),
                apply=j.get("applyUrl") or j["hostedUrl"] + "/apply", remote=j.get("workplaceType") == "remote",
                hint=level_hint((j.get("categories") or {}).get("commitment")))
            for j in data]


def safe_fetch(line):
    try:
        source, company = line.split()
        return line, [j | {"source": source, "feed": line} for j in fetch(source, company)]
    except Exception as error:
        print(f"{line}: {type(error).__name__}")
        return line, None


def markdown(text):
    """Enough to keep headings and list items on their own lines."""
    return "<p>" + html.escape(re.sub(r"[*_#]{1,4}", "", text)).replace("\n", "</p><p>") + "</p>"


def add_description(j):
    """Workday and SmartRecruiters leave descriptions out of their lists."""
    try:
        if "ycombinator.com" in j["detail"]:
            posting = yc_page(j["detail"])["job"]
            j["text"] = markdown(posting.get("description") or "")
            if posting.get("skills"):
                j["text"] += "<h3>Requirements</h3><p>" + "</p><p>".join(html.escape(x) for x in posting["skills"]) + "</p>"
            return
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


def prepare(j):
    """Adds the role and level. False when it is not a tech job with a web address."""
    j["category"] = report.category(j["title"])
    if not j["category"] or not j["link"].startswith("http"):
        return False
    j["level"] = match.level(j["title"], j["text"])
    if not j["level"] and not match.SENIOR.search(j["title"]):
        j["level"] = j["hint"] or None
    return True


def closed(j):
    """True only when the site clearly says the posting is gone. Sites that block scripts count as open."""
    try:
        with requests.get(j["link"], headers=HEADERS, timeout=10, stream=True) as r:
            return r.status_code in (404, 410)
    except requests.RequestException:
        return False


def pick_open(new, has_profile):
    """Today's jobs for the email, without dead links. Returns them and the links that are dead."""
    dead, checked = set(), set()
    for _ in range(3):  # a dead one frees a place for the next best job
        shown = report.pick([j for j in new if j["link"] not in dead], has_profile)
        unchecked = [j for j in shown if j["link"] not in checked]
        if not unchecked:
            break
        with ThreadPoolExecutor(max_workers=8) as pool:
            dead |= {j["link"] for j, gone in zip(unchecked, pool.map(closed, unchecked)) if gone}
        checked |= {j["link"] for j in unchecked}
    return [j for j in shown if j["link"] not in dead], dead


def add_levels(rows, profile, most=200):
    """Some lists have no descriptions. Reads them for titles that do not show a level, for jobs in the places the user wants."""
    levels = (profile or {}).get("levels") or ["entry"]
    unclear = [j for j in rows if not j["level"] and j["detail"] and not j["text"] and not match.SENIOR.search(j["title"])
               and match.wanted(j | {"level": levels[0]}, profile)]
    home = (profile or {}).get("home")
    unclear.sort(key=lambda j: home not in match.job_countries(j))
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(add_description, unclear[:most]))
    for j in unclear[:most]:
        prepare(j)


def collect(profile, progress=lambda text: None):
    """Returns early-career matches, all tech roles, the number of working feeds and the failed feeds."""
    feeds = read_list("companies.txt")
    if not (os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY")):
        feeds = [x for x in feeds if not x.startswith("adzuna")]
    progress(f"Checking {len(feeds)} job feeds")
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(safe_fetch, feeds))
    failed = [line for line, found in results if found is None]
    tech = {}
    for _, found in results:
        for j in found or []:
            if prepare(j):
                tech[j["link"]] = j
    progress("Reading jobs that do not state a level")
    add_levels(list(tech.values()), profile)
    early = {}
    for j in tech.values():
        if j["level"] and match.wanted(j, profile):  # job boards repeat what companies list themselves
            early.setdefault((j["company"].lower(), j["title"].lower(), j["location"].lower()), j)
    early = list(early.values())
    thin = [j for j in early if j["detail"] and not j["text"]]
    progress(f"Reading {len(early)} early-career jobs")
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(add_description, thin))
    for j in early:
        match.analyse(j, profile)
        employers.describe(j, match.plain(j["text"]))
    order = list(match.LABELS)
    home = (profile or {}).get("home")
    # Within each group: jobs you can take without a visa, paid before unpaid, better-known companies, internships, best skill match.
    early.sort(key=lambda j: (order.index(j["status"]), not (home in j["countries"] or j["remote"] and not j["countries"]),
                              bool(j["warnings"]) and not j["pay"], employers.ORDER.index(j["tier"]), j["level"] != "internship", -j["score"], j["company"].lower()))
    return early, list(tech.values()), len(feeds) - len(failed), failed


def make_site(early, shown, working, profile, password):
    """Writes site/index.html. Returns what gives its address, or None when the website is off or could not be made."""
    address = os.getenv("SITE_URL") or ("" if password else (ROOT / "site" / "index.html").as_uri())
    if not address:
        return None
    if os.getenv("SITE_URL") and not password:  # a public page must never use the preview key, which is in this public code
        print("No website: EMAIL_APP_PASSWORD is missing, so the page cannot be made private")
        return None
    try:
        import website
        key = website.key_from(password or "preview")
        page = website.make(website.contents(early, shown, working, bool(profile), (profile or {}).get("home") or "India"), key)
        (ROOT / "site").mkdir(exist_ok=True)
        (ROOT / "site" / "index.html").write_text(page, encoding="utf-8")
        return lambda j=None: website.link(address, key, j)
    except Exception as error:  # the email matters more than the website
        print(f"No website: {type(error).__name__}: {error}")
        return None


def main(site_only=False):
    """site_only refreshes the website: no email, and no job counts as seen."""
    profile = load_profile()
    early, tech, working, failed = collect(profile, print)
    seen = set(json.loads(SEEN_FILE.read_text() or "[]")) if SEEN_FILE.exists() else set()
    for j in early:
        j["new"] = j["link"] not in seen
    new = [j for j in early if j["new"]]

    shown, dead = pick_open(new, bool(profile))
    early, new = ([j for j in rows if j["link"] not in dead] for rows in (early, new))
    address = os.getenv("EMAIL_ADDRESS")
    password = os.getenv("EMAIL_APP_PASSWORD")
    page = make_site(early, [] if site_only else shown, working, profile, password)
    if site_only:
        if not page:
            raise SystemExit("The website could not be made. Is GitHub Pages switched on, and is the EMAIL_APP_PASSWORD secret set?")
        return
    body = report.email_page(shown, early, working, failed, bool(profile), page)
    full = report.full_page(early)
    try:
        import pdf_report
        pdf = pdf_report.make(early, shown, working, bool(profile))
    except Exception as error:  # the jobs matter more than the charts
        print(f"No PDF report: {type(error).__name__}: {error}")
        pdf = None
    print(f"{len(shown)} in the email, {len(new)} new, {len(early)} open early-career jobs, {len(tech)} tech roles")

    if not (address and password):
        (ROOT / "preview.html").write_text(body, encoding="utf-8")
        (ROOT / "all_jobs.html").write_text(full, encoding="utf-8")
        if pdf:
            (ROOT / "report.pdf").write_bytes(pdf)
        print("Saved preview.html, site/index.html, all_jobs.html and report.pdf. Nothing was emailed.")
        return

    fits = sum(j["status"] == "eligible" for j in shown)
    close = sum(j["status"] == "almost" for j in shown)
    msg = EmailMessage()
    msg["Subject"] = (f"🚀 {fits} jobs you fit, {close} you almost fit" if profile
                      else f"🚀 {len(shown)} jobs to check, {len(early)} open")
    msg["From"] = msg["To"] = address
    msg.set_content("Open this email in HTML view.")
    msg.add_alternative(body, subtype="html")
    msg.add_attachment(full.encode("utf-8"), maintype="text", subtype="html",
                       filename="all_jobs.html")
    if pdf:
        msg.add_attachment(pdf, maintype="application", subtype="pdf", filename="job_report.pdf")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(address, password)
        server.send_message(msg)
    # Jobs that did not fit in this email stay new, so they appear in the next ones.
    waiting = {j["link"] for j in new if j["status"] in report.LIMITS} - {j["link"] for j in shown}
    seen.update(dead | {j["link"] for j in new if j["link"] not in waiting})
    SEEN_FILE.write_text(json.dumps(sorted(seen), indent=2))


if __name__ == "__main__":
    main("--site" in sys.argv)
