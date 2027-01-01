"""Opens an application form in Edge or Chrome and fills in the basics. It never presses Submit.

Run by app.py:  python autofill.py <file with {"url", "resume", "profile"}>
"""
import json
import re
import sys
from pathlib import Path

FIELDS = [  # (label or name pattern, profile key); first match wins
    (r"^(legal )?first[ _]?name|given[ _-]?name", "first"), (r"^(legal )?last[ _]?name|family[ _-]?name|surname", "last"),
    (r"^(full |your |legal )?name\b|_systemfield_name", "name"), (r"e-?mail", "email"), (r"phone|mobile number", "phone"),
    (r"linkedin", "linkedin"), (r"github", "github"),
]


def value_for(label, profile):
    label = re.sub(r"[*✱]", "", label).strip()
    if len(label) > 60:  # a question, not a contact field
        return ""
    return next((profile.get(key, "") for pattern, key in FIELDS if re.search(pattern, label, re.I)), "")


def fill(page, profile, resume):
    """Fills empty contact fields and attaches the resume. Returns what was done."""
    done = []
    for box in page.locator("input[type=text], input[type=email], input[type=tel], input[type=url], input:not([type])").all():
        try:
            if not box.is_visible() or box.input_value():
                continue
            label = box.evaluate("e => (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || "
                                 "e.name || e.id || e.placeholder || ''")
            value = value_for(label, profile)
            if value:
                box.fill(value)
                done.append(label.split("\n")[0].strip("* ✱"))
        except Exception:
            continue
    files = page.locator("input[type=file]")
    for i in range(files.count()):
        hint = files.nth(i).evaluate("e => [e.id, e.name, e.getAttribute('aria-label'), e.labels && e.labels[0] && e.labels[0].innerText].join(' ')")
        if re.search(r"resume|cv\b|_systemfield_resume", hint, re.I) or files.count() == 1:
            files.nth(i).set_input_files(resume)
            done.append("Resume")
            break
    return done


def main():
    from playwright.sync_api import sync_playwright
    task = Path(sys.argv[1])
    data = json.loads(task.read_text(encoding="utf-8"))
    task.unlink()
    profile = data["profile"]
    first, _, last = profile.get("name", "").partition(" ")
    profile |= {"first": first, "last": last}
    with sync_playwright() as p:
        for channel in ("msedge", "chrome"):
            try:
                browser = p.chromium.launch(channel=channel, headless=False)
                break
            except Exception as error:
                print(channel, type(error).__name__)
        else:
            sys.exit("Edge or Chrome is needed.")
        page = browser.new_page(no_viewport=True)
        page.goto(data["url"], wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_selector("input[type=file]", state="attached", timeout=20000)
        except Exception:
            pass
        page.wait_for_timeout(1500)
        print("Filled:", ", ".join(fill(page, profile, data["resume"])) or "nothing")
        page.wait_for_event("close", timeout=0)  # the user reviews, answers the rest and submits


if __name__ == "__main__":
    main()
