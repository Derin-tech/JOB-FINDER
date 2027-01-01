import html
import json
import os
import re
import smtplib
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from pathlib import Path

import requests

import report

SEEN_FILE = Path("seen.json")
INTERN = r"\b(intern|internship|apprentice|trainee)\b"
PLACES = r"\b(india|bengaluru|bangalore|hyderabad|pune|chennai|mumbai|gurgaon|gurugram|noida|delhi|kochi|trivandrum|thiruvananthapuram)\b"
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{}/postings?country=in&limit=100",
    "amazon": "https://www.amazon.jobs/en/search.json?normalized_country_code%5B%5D=IND&base_query=intern&result_limit=100",
}


def read_list(filename):
    lines = Path(filename).read_text(encoding="utf-8").splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


def job(company, title, location, link, text=""):
    return {"company": company, "title": title, "location": location or "",
            "link": link, "text": text or ""}


def fetch_workday(company):
    # company looks like: nvidia.wd5/NVIDIAExternalCareerSite
    host, site = company.split("/")
    tenant = host.split(".")[0]
    base = f"https://{host}.myworkdayjobs.com"
    found = []
    for offset in range(0, 200, 20):
        r = requests.post(f"{base}/wday/cxs/{tenant}/{site}/jobs", timeout=30,
                          json={"limit": 20, "offset": offset, "searchText": "intern"})
        r.raise_for_status()
        posts = r.json().get("jobPostings", [])
        for p in posts:
            path = p.get("externalPath", "")
            place = f"{p.get('locationsText', '')} {path.replace('-', ' ').replace('/', ' ')}"
            found.append(job(tenant, p.get("title", ""), place, f"{base}/{site}{path}"))
        if len(posts) < 20:
            break
    return found


def fetch(source, company):
    if source == "workday":
        return fetch_workday(company)
    r = requests.get(URLS[source].format(company), timeout=30)
    r.raise_for_status()
    data = r.json()
    if source == "greenhouse":
        return [job(company, j["title"], (j.get("location") or {}).get("name"),
                    j["absolute_url"], html.unescape(j.get("content") or ""))
                for j in data["jobs"]]
    if source == "ashby":
        return [job(company, j["title"], j.get("location"), j["jobUrl"],
                    j.get("descriptionPlain")) for j in data["jobs"]]
    if source == "smartrecruiters":
        return [job(company, j["name"],
                    f"{j.get('location', {}).get('city', '')}, India",
                    f"https://jobs.smartrecruiters.com/{company}/{j['id']}")
                for j in data["content"]]
    if source == "amazon":
        return [job("amazon", j["title"], f"{j.get('location', '')}, India",
                    "https://www.amazon.jobs" + j["job_path"],
                    f"{j.get('description', '')} {j.get('basic_qualifications', '')}")
                for j in data["jobs"]]
    return [job(company, j["text"], j.get("categories", {}).get("location"),
                j["hostedUrl"], j.get("descriptionPlain", "") + " ".join(
                    p.get("content", "") for p in j.get("lists", [])))
            for j in data]


def safe_fetch(line):
    try:
        source, company = line.split()
        return line, fetch(source, company)
    except Exception as error:
        print(f"{line}: {error}")
        return line, None


def main():
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(safe_fetch, read_list("companies.txt")))

    failed = [line for line, jobs in results if jobs is None]
    tech = []
    for _, jobs in results:
        for j in jobs or []:
            j["category"] = report.category(j["title"])
            if j["category"] and re.search(PLACES, j["location"], re.I):
                tech.append(j)

    seen = set(json.loads(SEEN_FILE.read_text() or "[]"))
    interns = list({j["link"]: j for j in tech
                    if re.search(INTERN, j["title"], re.I)}.values())
    for j in interns:
        j["new"] = j["link"] not in seen
    new = [j for j in interns if j["new"]]

    body = report.email_page(new, interns, tech, len(results) - len(failed), failed)
    full = report.full_page(interns)
    print(f"{len(new)} new, {len(interns)} open internships, {len(tech)} tech roles")

    address = os.getenv("EMAIL_ADDRESS")
    password = os.getenv("EMAIL_APP_PASSWORD")
    if not (address and password):
        Path("preview.html").write_text(body, encoding="utf-8")
        Path("all_jobs.html").write_text(full, encoding="utf-8")
        print("Saved preview.html and all_jobs.html. Nothing was emailed.")
        return

    msg = EmailMessage()
    msg["Subject"] = f"🚀 {len(new)} new internships, {len(interns)} open"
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