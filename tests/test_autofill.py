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
