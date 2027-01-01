import io

import pytest
from docx import Document

import resume

TEXT = """ASHA RAO
asha@example.com | +91 98765 43210 | github.com/asharao | linkedin.com/in/asharao
Education
B.Tech Computer Science, Example University, 2024 - 2028
Skills
Languages: JavaScript, Python, SQL
Tools: Git, React
Projects
Chat app
• Built a React front end used by 40 students
• Wrote a Python service with a SQL database
Achievements
• Won a college hackathon"""
PROFILE = {"name": "Asha Rao", "email": "asha@example.com", "phone": "", "linkedin": "", "github": "",
           "skills": ["Python", "SQL", "JavaScript", "React", "Git", "Docker"], "resume": TEXT}
JOB = {"company": "x", "title": "Backend Intern", "text": "<h3>Requirements</h3><li>Python</li><li>SQL</li><li>Docker</li><li>Kafka</li>"}


def test_details():
    d = resume.guess_details(TEXT)
    assert (d["name"], d["email"], d["grad_year"], d["degree"]) == ("Asha Rao", "asha@example.com", 2028, "bachelor")
    assert d["phone"] == "+91 98765 43210" and d["github"] == "github.com/asharao"
    assert {"Python", "React", "SQL", "Git"} <= set(d["skills"])


def test_basic_tailoring_reorders_but_keeps_every_fact():
    out = resume.tailor_basic(PROFILE, JOB)
    sections = {s["title"]: [l["text"] for l in s["lines"]] for s in out["sections"]}
    assert sections["Skills"][0] == "Languages: Python, SQL, JavaScript"
    assert sections["Projects"][1].startswith("Wrote a Python")
    assert "Also: Docker" in sections["Skills"]  # ticked by the user
    everything = str(sections)
    assert "Kafka" not in everything  # wanted by the job, never claimed
    assert "40 students" in everything and "hackathon" in everything


def test_wrapped_pdf_bullets_are_joined():
    text = "Projects\n• Built a service that collects job posts from many companies and\nsends them by email\nOther project"
    lines = resume.parse(text)["sections"][0]["lines"]
    assert lines[0]["text"].endswith("sends them by email") and lines[1]["text"] == "Other project"


def test_invented_claims_are_caught():
    assert resume.invented("Used Kafka for 5000 users", PROFILE) == ["Kafka", "5000"]
    assert resume.invented("Python service used by 40 students, with Docker", PROFILE) == []


def test_claude_failure_falls_back(monkeypatch):
    def broken(*_):
        raise ValueError("Claude's draft mentioned things your resume does not: Kafka")
    monkeypatch.setattr(resume, "tailor_claude", broken)
    out = resume.tailor(PROFILE, JOB, use_claude=True)
    assert out["method"] == "basic" and "Kafka" in out["warning"]


def test_docx_round_trip(tmp_path):
    path = tmp_path / "r.docx"
    resume.save_docx(resume.tailor_basic(PROFILE, JOB), PROFILE, path)
    text = resume.extract_text("r.docx", path.read_bytes())
    assert "Asha Rao" in text and "• Wrote a Python service" in text
    assert Document(io.BytesIO(path.read_bytes())).paragraphs


def test_unreadable_files():
    with pytest.raises(ValueError):
        resume.extract_text("photo.png", b"x")
    with pytest.raises(ValueError):
        resume.extract_text("empty.txt", b"hi")


def test_bullets_without_marks_and_marks_on_their_own_line():
    lines = resume.parse("Projects\nChat app\nBuilt a front end\nWrote a service")["sections"][0]["lines"]
    assert [l["bullet"] for l in lines] == [False, True, True]
    lines = resume.parse("Projects\nChat app\n•\nFront end in React")["sections"][0]["lines"]
    assert [l["text"] for l in lines] == ["Chat app", "Front end in React"] and lines[1]["bullet"]


def fake_claude(monkeypatch, bullet, sent):
    import json

    import anthropic
    import httpx2
    draft = {"summary": "Computer science student who builds Python services.", "changes": ["Moved Python first."], "interview_prep": ["Kafka"],
             "sections": [{"title": "Projects", "entries": [{"heading": "Chat app", "bullets": [bullet]}]}]}

    def reply(request):
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json={"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
                                          "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
                                          "content": [{"type": "text", "text": json.dumps(draft)}]})
    real = anthropic.Anthropic
    monkeypatch.setattr(anthropic, "Anthropic", lambda **k: real(
        api_key="test", http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(reply)), **k))


def test_claude_request_and_reply(monkeypatch):
    sent = []
    fake_claude(monkeypatch, "Wrote a Python service with a SQL database", sent)
    out = resume.tailor(PROFILE, JOB, use_claude=True)
    assert out["method"] == "claude" and out["warning"] == ""
    assert "asha" not in str(sent[0]).lower() and "98765" not in str(sent[0])
    assert sent[0]["model"] == "claude-opus-5-6"


def test_claude_draft_with_an_invented_skill_is_not_used(monkeypatch):
    fake_claude(monkeypatch, "Wrote a Kafka pipeline", [])
    out = resume.tailor(PROFILE, JOB, use_claude=True)
    assert out["method"] == "basic" and "Kafka" in out["warning"] and "Kafka" not in str(out["sections"])


@pytest.mark.parametrize("education,year", [
    ("Example College 2025 – Present\nB.Tech in Computer Science\nHigher Secondary Education\n", 2029),
    ("Example College 2025 - Present\nB.Sc Computer Science", 2028),
    ("Example University 2026 - Present\nM.Tech in AI", 2028),
    ("B.Tech, Example College, 2025-29", 2029), ("B.Tech, Example College, 2024 - 2028", 2028),
    ("B.Tech, Example College, 2025 - Present (expected 2029)", 2029),
    ("B.Tech, Example College, Aug 2025 - May 2029\nExample School, Class 12, 2025", 2029), ("B.Tech, Example College", ""),
])
def test_graduation_year(education, year):
    text = "Asha Rao\nExperience\nCollege club lead May 2026 – Present\nEducation\n" + education + "\nSkills\nPython"
    assert resume.guess_details(text)["grad_year"] == year
