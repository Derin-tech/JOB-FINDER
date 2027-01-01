import html
import json
import os
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path

import requests

KEYWORD = r"\bintern(ship)?\b"   # change this line to test
SEEN_FILE = Path("seen.json")
PLACES = r"\b(india|bengaluru|bangalore|hyderabad|pune|chennai|mumbai|gurgaon|gurugram|noida|delhi|kochi|trivandrum|thiruvananthapuram)\b"


def read_list(filename):
    lines = Path(filename).read_text(encoding="utf-8").splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


def fetch(source, company):
    if source == "greenhouse":
        url = f"https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true"
    elif source == "lever":
        url = f"https://api.lever.co/v0/postings/{company}?mode=json"
    else:
        raise ValueError(f"Unknown source: {source}")

    response = requests.get(url, timeout=30)
    response.raise_for_status()
    data = response.json()

    if source == "greenhouse":
        return [{
            "company": company,
            "title": job["title"],
            "location": (job.get("location") or {}).get("name") or "",
            "link": job["absolute_url"],
            "text": html.unescape(job.get("content") or ""),
        } for job in data["jobs"]]

    return [{
        "company": company,
        "title": job["text"],
        "location": job.get("categories", {}).get("location") or "",
        "link": job["hostedUrl"],
        "text": job.get("descriptionPlain", "") + " ".join(
            part.get("content", "") for part in job.get("lists", [])),
    } for job in data]


def is_match(job):
    has_keyword = re.search(KEYWORD, job["title"], re.I)
    in_india = re.search(PLACES, job["location"], re.I)
    return bool(has_keyword and in_india)


def find_skills(job, skills):
    text = re.sub(r"<[^>]+>", " ", job["title"] + " " + job["text"])
    return [s for s in skills
            if re.search(rf"(?<!\w){re.escape(s)}(?!\w)", text, re.I)]


def send_email(address, password, body, count):
    message = EmailMessage()
    message["Subject"] = f"Job finder: {count} new matches"
    message["From"] = address
    message["To"] = address
    message.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(address, password)
        server.send_message(message)


def main():
    skills = read_list("skills.txt")
    seen = set(json.loads(SEEN_FILE.read_text() or "[]"))
    matches, failed = [], []

    for line in read_list("companies.txt"):
        try:
            source, company = line.split()
            jobs = fetch(source, company)
            print(f"{company}: {len(jobs)} openings")
            matches += [j for j in jobs if is_match(j)]
        except Exception as error:
            failed.append(f"{line} ({error})")

    new = [j for j in matches if j["link"] not in seen]
    for job in new:
        job["skills"] = find_skills(job, skills)
    new.sort(key=lambda j: len(j["skills"]), reverse=True)

    body = "\n\n".join(
        f"{j['title']} - {j['company']}\n{j['location']}\n"
        f"Skills matched: {', '.join(j['skills']) or 'none'}\n{j['link']}"
        for j in new
    ) or "No new matches today."
    if failed:
        body += "\n\nCould not check:\n" + "\n".join(failed)
    print(body)

    address = os.getenv("EMAIL_ADDRESS")
    password = os.getenv("EMAIL_APP_PASSWORD")
    if address and password:
        send_email(address, password, body, len(new))
        seen.update(j["link"] for j in new)
        SEEN_FILE.write_text(json.dumps(sorted(seen), indent=2))
    else:
        print("\nEmail not set up, so nothing was sent or saved.")


if __name__ == "__main__":
    main()