import pytest

import autofill

sync = pytest.importorskip("playwright.sync_api")
FORM = """<form onsubmit="window.sent=true;return false">
<label for=a>First Name*</label><input id=a><label for=b>Last Name*</label><input id=b>
<label for=c>Email</label><input type=email id=c><label for=d>LinkedIn Profile</label><input id=d>
<label for=e>Preferred First Name</label><input id=e>
<label for=f>Why do you want to join us?</label><input id=f>
<label for=resume>Attach</label><input type=file id=resume><input type=file id=cover_letter>
<button>Submit</button></form>"""


def test_fills_contact_fields_and_never_submits(tmp_path):
    cv = tmp_path / "cv.docx"
    cv.write_bytes(b"x")
    with sync.sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:
            pytest.skip("Edge is not installed")
        page = browser.new_page()
        page.set_content(FORM)
        autofill.fill(page, {"first": "Asha", "last": "Rao", "email": "a@example.com", "linkedin": "linkedin.com/in/a"}, str(cv))
        values = [page.input_value("#" + x) for x in "abcdef"]
        assert values == ["Asha", "Rao", "a@example.com", "linkedin.com/in/a", "", ""]
        assert page.evaluate("[resume.files.length, cover_letter.files.length, !!window.sent]") == [1, 0, False]
        browser.close()


ME = {"first": "Asha", "last": "Rao", "name": "Asha Rao", "email": "a@example.com", "phone": "9999999999", "home": "India", "heard": "LinkedIn", "start": "June 2027"}
LEVER = """<div class="posting">Thank you for applying yourself</div><form id=f>
<label>Resume<input type=file name=resume></label><label>Full name ✱<input name=name required></label><label>Email ✱<input type=email name=email required></label>
<div class="application-question"><div class="application-label"><div class="text">Are you authorized to work in India?✱</div></div>
<label><input type=radio name=c1 value=y required>Yes</label><label><input type=radio name=c1 value=n required>No</label></div>
<div class="application-question"><div class="application-label"><div class="text">How did you hear about us?✱</div></div>
<select name=c2 required><option value="">Select...</option><option>Indeed</option><option>LinkedIn</option></select></div>
<div class="application-question"><div class="application-label"><div class="text">Why us?✱</div></div><textarea name=c3 required></textarea></div>
<label>I agree to the policy ✱<input type=checkbox name=ok required></label>
<button type=button id=s onclick="window.clicks=(window.clicks||0)+1;AFTER">Submit application</button></form>"""
THANKS = "document.body.innerHTML='<h1>Application submitted!</h1>'"


@pytest.mark.parametrize("q, job, answer", [
    ("Are you legally authorized to work in the United States?", None, "No"), ("Are you authorized to work in India?", None, "Yes"),
    ("Will you require visa sponsorship to work in the United States?", None, "Yes"), ("Do you need sponsorship?", {"countries": ["India"]}, "No"),
    ("Will you require sponsorship?", {"countries": ["India", "Japan"]}, ""), ("Are you authorized to work in India without sponsorship?", None, ""),
    ("Are you authorized to work in India or Japan?", None, ""), ("I agree to work in India", None, ""), ("Are you a U.S. citizen?", None, ""),
    ("Have you worked here before?", None, ""), ("How did you hear about this job?", None, "LinkedIn"), ("What is your notice period?", None, "June 2027"),
    ("Country", None, "India"), ("Name Pronunciation", None, ""), ("Notice Period (In days)", None, ""), ("Name", None, "Asha Rao"), ("Gender", None, "")])
def test_answers(q, job, answer):
    assert autofill.answer_for(q, ME, job) == answer


def test_choose_needs_one_clear_option():
    assert autofill.choose(["India +91", "Indiana"], "India") == 0 and autofill.choose(["Yes, now", "Yes, later"], "Yes") is None
    assert autofill.choose(["No", "Not sure"], "No") == 0


@pytest.fixture(scope="module")
def browser():
    with sync.sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="msedge")
        except Exception:
            pytest.skip("Edge is not installed")
        yield b
        b.close()


def run(browser, tmp_path, steps, after=THANKS, url="https://jobs.lever.co/x/1/apply", form=LEVER):
    """steps(page, status) acts as the user: it may change the page and returns a digest to send."""
    (tmp_path / "cv.docx").write_bytes(b"x")
    page, log = browser.new_page(), []
    page.route("**/*", lambda route: route.fulfill(body=form.replace("AFTER", after), content_type="text/html; charset=utf-8"))
    page.goto(url)

    class Stop(Exception):
        pass

    def write(status):
        log.append(status)
        if len(log) > 12:
            raise Stop
    try:
        autofill.session(page, {"profile": ME, "resume": str(tmp_path / "cv.docx"), "job": {}}, write, lambda: steps(page, log), pause=0.05)
    except Stop:
        pass
    clicks = page.evaluate("window.clicks || 0")
    page.close()
    return log, clicks


def finish(page):
    page.fill("[name=c3]", "I like your work")
    page.check("[name=ok]")


def test_waits_for_the_user_and_never_sends_by_itself(browser, tmp_path):
    log, clicks = run(browser, tmp_path, lambda page, log: "")
    last = log[-1]
    assert clicks == 0 and last["state"] == "review" and last["missing"] == ["Why us?", "I agree to the policy"]
    got = {a["q"]: a["value"] for a in last["answers"]}
    assert got["Are you authorized to work in India?"] == "Yes" and got["How did you hear about us?"] == "LinkedIn" and got["Attached file"] == "Asha_Rao_Resume.docx"


def test_sends_once_after_approval(browser, tmp_path):
    def steps(page, log):
        if len(log) == 1:
            finish(page)
        return log[-1]["digest"] if len(log) > 2 and "digest" in log[-1] else ""
    log, clicks = run(browser, tmp_path, steps)
    assert clicks == 1 and log[-1] == {"state": "sent"}
    log, clicks = run(browser, tmp_path, steps, after="0")  # the site never confirms
    assert clicks == 1 and log[-1]["state"] == "sending"


def test_does_not_send_what_was_not_shown_or_is_incomplete(browser, tmp_path):
    def changed(page, log):
        if len(log) == 1:
            finish(page)
        if len(log) == 4:
            page.evaluate("document.querySelector('[name=c3]').value = 'Something else'")
        return log[-2]["digest"] if len(log) == 5 else log[-1]["digest"] if len(log) == 4 else ""
    log, clicks = run(browser, tmp_path, changed)
    assert clicks == 0 and "changed" in log[-1]["note"]
    log, clicks = run(browser, tmp_path, lambda page, log: log[-1]["digest"] if log else "")
    assert clicks == 0 and log[-1]["missing"]


def test_other_sites_and_closed_jobs_are_never_sent(browser, tmp_path):
    def steps(page, log):
        if len(log) == 1:
            finish(page)
        return log[-1]["digest"] if len(log) > 2 else ""
    log, clicks = run(browser, tmp_path, steps, url="https://jobs.lever.co.evil.example/apply")
    assert clicks == 0 and not log[-1]["can_send"]
    log, _ = run(browser, tmp_path, lambda page, log: "", form="<p>This job is closed. Thank you for applying.</p>")
    assert log[-1]["state"] == "review"


def test_greenhouse_menus_and_ashby_buttons(browser, tmp_path):
    form = """<label for=country>Country*</label><div class="select__control"><span class=v></span><input id=country role=combobox aria-required=true></div><div id=menu></div>
<div data-field-path=x><label class="ashby-application-form-question-title _required_1">Will you require sponsorship to work in India?</label>
<button type=button>Yes</button><button type=button>No</button><input type=checkbox></div><label>Resume<input type=file id=resume></label><button>Submit application</button>
<script>country.oninput=()=>{menu.innerHTML=['India +91','Indiana','Indonesia +62'].filter(x=>country.value&&x.toLowerCase().startsWith(country.value.toLowerCase())).map(x=>'<div role=option>'+x+'</div>').join('');
menu.querySelectorAll('div').forEach(d=>d.onclick=()=>{const v=document.querySelector('.v');v.className='select__single-value';v.textContent=d.textContent;country.value='';menu.innerHTML=''})};
document.querySelectorAll('[data-field-path] button').forEach(b=>b.onclick=()=>b.className='_active_1')</script>"""
    log, _ = run(browser, tmp_path, lambda page, log: "", form=form)
    got = {a["q"]: a["value"] for a in log[-1]["answers"]}
    assert got["Country"] == "India +91" and got["Will you require sponsorship to work in India?"] == "No" and log[-1]["missing"] == []
