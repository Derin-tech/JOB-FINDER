import io

import pypdf

import company
import jobs
import letters
import match
import pdf_report
import report
import resume
from test_jobs import ME, make
from test_resume import TEXT


def some_jobs():
    out = []
    for n, (title, text) in enumerate([("Software Intern", "Requirements<br>Python"), ("Zażółć Dev Intern ₹ 東京", "Requirements<br>Python<br>Docker")] * 4):
        j = make(n) | {"title": title, "text": text, "category": ["Backend", "Data", "QA / Testing"][n % 3], "feed": "lever a&b"}
        out.append(company.describe(match.analyse(j, ME), ""))
    return out


def test_pdf_has_charts_links_and_odd_letters():
    early = some_jobs()
    doc = pypdf.PdfReader(io.BytesIO(pdf_report.make(early, early, 3, True)))
    text = "\n".join(p.extract_text() for p in doc.pages)
    assert "How the jobs match you" in text and "Kinds of work" in text and "Eligible  4 (50%)" in text and "Rs" in text
    links = [a.get_object()["/A"]["/URI"] for p in doc.pages for a in p.get("/Annots", [])]
    assert early[0]["link"] in links


def test_pdf_with_nothing_found_or_no_profile():
    assert pdf_report.make([], [], 0, True)[:4] == b"%PDF"
    assert pdf_report.make(some_jobs(), [], 1, False)[:4] == b"%PDF"


def test_email_buttons_go_to_the_posting_and_the_app():
    early = some_jobs()
    page = report.email_page(early, early, 3, [], True)
    assert f'href="{early[0]["link"]}"' in page and "&amp;feed=lever%20a%26b" in page and "job_report.pdf" in page
    assert len(page.encode()) < 100_000  # Gmail cuts longer emails


def test_dead_links_are_replaced(monkeypatch):
    new = [company.describe(match.analyse(make(n), ME), "") for n in range(12)]
    monkeypatch.setattr(jobs, "closed", lambda j: j["link"] == new[0]["link"])
    shown, dead = jobs.pick_open(new, True)
    assert dead == {new[0]["link"]} and len(shown) == report.LIMITS["eligible"] and new[0] not in shown


def test_resume_check():
    assert len(resume.check(TEXT)) == 9 and not any(c["ok"] for c in resume.check("hello there")[:6])


def test_cover_letter_quotes_work_not_courses():
    profile = ME | {"resume": "Asha\nPROJECTS\n• Built a chat app in React\nCERTIFICATIONS\n• Python for everybody, a Python course\n"}
    job = make(1) | {"title": "Python Intern"}
    assert letters.best_point(profile, job) == ""
    assert "chat app" in letters.best_point(profile, job | {"text": "Requirements<br>React"})
