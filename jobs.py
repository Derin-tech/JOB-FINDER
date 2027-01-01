import html
import json
import os
import re
import smtplib
from datetime import date
from email.message import EmailMessage
from pathlib import Path

import requests

KEYWORD = r"\b(intern|internship|apprentice|trainee)\b"
SEEN_FILE = Path("seen.json")
PLACES = r"\b(india|bengaluru|bangalore|hyderabad|pune|chennai|mumbai|gurgaon|gurugram|noida|delhi|kochi|trivandrum|thiruvananthapuram)\b"
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}


def read_list(filename):
    lines = Path(filename).read_text(encoding="utf-8").splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


def job_dict(company, title, location, link, text):
    return {"company": company, "title": title, "location": location or "",
            "link": link, "text": text or ""}


def fetch(source, company):
    response = requests.get(URLS[source].format(company), timeout=30)
    response.raise_for_status()
    data = response.json()

    if source == "greenhouse":
        return [job_dict(company, j["title"], (j.get("location") or {}).get("name"),
                         j["absolute_url"], html.unescape(j.get("content") or ""))
                for j in data["jobs"]]
    if source == "ashby":
        return [job_dict(company, j["title"], j.get("location"),
                         j["jobUrl"], j.get("descriptionPlain"))
                for j in data["jobs"]]
    return [job_dict(company, j["text"], j.get("categories", {}).get("location"),
                     j["hostedUrl"],
                     j.get("descriptionPlain", "") + " ".join(
                         p.get("content", "") for p in j.get("lists", [])))
            for j in data]


def is_match(job):
    tech = r"\b(software|engineer|engineering|developer|sde|data|machine learning|ml|ai|frontend|front-end|backend|back-end|full[ -]?stack|devops|security|qa)\b"
    return bool(re.search(KEYWORD, job["title"], re.I)
                and re.search(tech, job["title"], re.I)
                and re.search(PLACES, job["location"], re.I))


def find_skills(job, skills):
    text = re.sub(r"<[^>]+>", " ", job["title"] + " " + job["text"])
    return [s for s in skills
            if re.search(rf"(?<!\w){re.escape(s)}(?!\w)", text, re.I)]


def card(job):
    e = html.escape
    chips = "".join(
        f'<span style="display:inline-block;background:#eef2ff;color:#3730a3;'
        f'border-radius:12px;padding:4px 10px;margin:0 6px 6px 0;font-size:12px">'
        f'{e(s)}</span>' for s in job["skills"])
    return f"""
    <div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;padding:18px;margin-bottom:14px">
      <div style="font-size:12px;color:#6366f1;font-weight:bold;text-transform:uppercase">{e(job['company'])}</div>
      <div style="font-size:18px;color:#111827;font-weight:bold;margin:4px 0">{e(job['title'])}</div>
      <div style="font-size:13px;color:#6b7280;margin-bottom:10px">📍 {e(job['location'])}</div>
      <div>{chips}</div>
      <a href="{e(job['link'])}" style="display:inline-block;background:#4f46e5;color:#ffffff;text-decoration:none;border-radius:8px;padding:10px 18px;margin-top:8px;font-size:14px">View and apply →</a>
    </div>"""


def build_html(new, companies, openings, failed):
    cards = "".join(card(j) for j in new) or (
        '<div style="background:#ffffff;border-radius:12px;padding:24px;text-align:center;color:#374151">'
        '🌱 Nothing new today. Good day to solve one DSA problem.</div>')
    note = (f'<div style="font-size:12px;color:#9ca3af;margin-top:8px">Could not check: '
            f'{html.escape(", ".join(failed))}</div>') if failed else ""
    return f"""
    <div style="background:#f3f4f6;padding:20px;font-family:Segoe UI,Arial,sans-serif">
      <div style="max-width:600px;margin:auto">
        <div style="background:#312e81;color:#ffffff;border-radius:14px;padding:24px;margin-bottom:16px">
          <div style="font-size:22px;font-weight:bold">🚀 Your internship radar</div>
          <div style="font-size:14px;color:#c7d2fe;margin-top:6px">{date.today():%d %B %Y}</div>
          <div style="font-size:15px;margin-top:14px"><b>{len(new)}</b> new matches from <b>{openings}</b> openings at <b>{companies}</b> companies</div>
        </div>
        {cards}
        <div style="font-size:12px;color:#6b7280;text-align:center">Check each posting's batch year before applying.</div>
        {note}
      </div>
    </div>"""


def send_email(address, password, text, page, count):
    message = EmailMessage()
    message["Subject"] = f"🚀 {count} new internship matches"
    message["From"] = address
    message["To"] = address
    message.set_content(text)
    message.add_alternative(page, subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(address, password)
        server.send_message(message)


def main():
    skills = read_list("skills.txt")
    seen = set(json.loads(SEEN_FILE.read_text() or "[]"))
    matches, failed, companies, openings = [], [], 0, 0

    for line in read_list("companies.txt"):
        try:
            source, company = line.split()
            jobs = fetch(source, company)
            companies += 1
            openings += len(jobs)
            matches += [j for j in jobs if is_match(j)]
        except Exception as error:
            print(f"{line}: {error}")
            failed.append(line)

    new = [j for j in matches if j["link"] not in seen]
    for job in new:
        job["skills"] = find_skills(job, skills)
    new.sort(key=lambda j: len(j["skills"]), reverse=True)

    text = "\n\n".join(
        f"{j['title']} - {j['company']}\n{j['location']}\n{j['link']}" for j in new
    ) or "No new matches today."
    page = build_html(new, companies, openings, failed)
    print(f"{len(new)} new matches, {openings} openings, {companies} companies")

    address = os.getenv("EMAIL_ADDRESS")
    password = os.getenv("EMAIL_APP_PASSWORD")
    if address and password:
        send_email(address, password, text, page, len(new))
        seen.update(j["link"] for j in new)
        SEEN_FILE.write_text(json.dumps(sorted(seen), indent=2))
    else:
        Path("preview.html").write_text(page, encoding="utf-8")
        print("Saved preview.html. Nothing was emailed.")


if __name__ == "__main__":
    main()