"""Opens an application form in Edge or Chrome, fills in what it knows, and shows the answers in the app.

Run by app.py:  python autofill.py <task file>
It presses Submit only after you press Send in the app, only if the form still has the answers you were shown,
and never more than once. It leaves agreements, personal questions and CAPTCHAs to you.
"""
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import match

# Forms whose Submit button and questions this can read. On other sites it only fills in the basics.
SEND_HOSTS = re.compile(r"^(job-boards|boards)(\.eu)?\.greenhouse\.io$|^jobs(\.eu)?\.lever\.co$|^jobs\.ashbyhq\.com$")
FIELDS = [  # (label or name pattern, profile key); first match wins
    (r"^(legal )?first[ _]?name|given[ _-]?name", "first"), (r"^(legal )?last[ _]?name|family[ _-]?name|surname", "last"),
    (r"^preferred (first )?name", "preferred"), (r"^(full |your |legal )?name( \(.*\))?$|_systemfield_name", "name"),
    (r"e-?mail", "email"), (r"phone|mobile number", "phone"), (r"linkedin", "linkedin"), (r"github", "github"),
    (r"^(personal )?(website|portfolio)\b", "website"), (r"^country( of residence)?$", "home"),
    (r"^(current )?(location|city)\b", "city"), (r"^(expected )?graduation year", "grad_year"),
]
# Yours to answer: agreements, legal statements and personal details.
PRIVATE = re.compile(r"\b(agree\w*|consent\w*|certif\w*|acknowledg\w*|attest\w*|arbitration|policy|gender|sex|race|racial|ethnic\w*|disab\w*|veteran|"
                     r"pronouns?|orientation|lgbt\w*|citizen\w*|nationality|clearance|export|religio\w*|health|convicted|criminal|date of birth|how old)\b", re.I)
SUBMIT = re.compile(r"^\s*submit( (my |your )?application)?\s*$", re.I)
DONE = re.compile(r"(thank you|thanks) for (applying|your application|submitting)|"
                  r"application (has been |was |is )?(successfully )?(submitted|received)|successfully submitted", re.I)

# Every visible question with its answer. Each control gets a data-jf number, so that it can be found again.
SCAN = r"""() => {
  const text = e => (e ? e.innerText || e.textContent || "" : "").replace(/\s+/g, " ").trim();
  const seen = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden"; };
  const own = e => text(e.labels && e.labels[0]) || e.getAttribute("aria-label") || "";
  const block = e => e.closest("[data-field-path], .application-question, .field-wrapper, fieldset");
  const title = e => { const b = block(e); return text(b && b.querySelector(".ashby-application-form-question-title, .application-label .text, .application-label, legend, label")); };
  const starred = s => /[*✱]\s*$/.test(s);
  const clean = s => s.replace(/\s*[*✱]+\s*$/, "").trim();
  const must = (e, t) => e.required || e.getAttribute("aria-required") === "true" || starred(t) ||
    !!(block(e) && block(e).querySelector(".ashby-application-form-question-title[class*=_required_]"));
  document.querySelectorAll("[data-jf], [data-jf-group], [data-jf-yes]").forEach(e => { delete e.dataset.jf; delete e.dataset.jfGroup; delete e.dataset.jfYes; });
  const out = [], groups = new Map(); let n = 0;
  const add = (e, q) => { e.dataset.jf = n; q.id = n++; out.push(q); return q; };
  for (const e of document.querySelectorAll("input, select, textarea")) {
    const type = e.type;
    if (["hidden", "submit", "button", "search", "image", "reset"].includes(type) || /requiredInput/.test(e.className) || e.disabled) continue;
    if (type !== "file" && !seen(e) && !(block(e) && seen(block(e)) && /radio|checkbox/.test(type))) continue;
    if (type === "radio" || type === "checkbox") {
      const box = block(e), buttons = box ? [...box.querySelectorAll("button")].filter(b => /^(yes|no)$/i.test(text(b))) : [];
      if (buttons.length === 2) {  // Ashby shows Yes and No as buttons
        const t = title(e), on = buttons.find(b => /_active_|selected/.test(b.className) || b.getAttribute("aria-pressed") === "true");
        buttons.forEach(b => b.dataset.jfYes = n);
        add(e, {q: clean(t), kind: "buttons", required: must(e, t), value: on ? text(on) : "", options: buttons.map(text)});
        continue;
      }
      const key = type + "|" + (e.name || n);
      let g = groups.get(key);
      const t = title(e) || own(e);
      if (!g) { g = add(e, {q: clean(t), kind: type, required: false, value: "", options: []}); groups.set(key, g); }
      e.dataset.jfGroup = g.id; g.required = g.required || must(e, t);
      const label = own(e) || e.value; g.options.push(label);
      if (e.checked) g.value = g.value ? g.value + ", " + label : label;
      continue;
    }
    const t = own(e) && type !== "select-one" && type !== "file" ? own(e) : title(e) || own(e) || e.name || e.id || e.placeholder || "";
    const q = {q: clean(t) || e.name || e.id, kind: type, required: must(e, t), value: e.value || "", options: []};
    if (type === "file") { q.value = [...e.files].map(f => f.name).join(", "); q.hint = [e.id, e.name, own(e), t].join(" "); }
    else if (e.getAttribute("role") === "combobox") {
      const c = e.closest("[class*=select__control], [class*=control]");
      q.kind = "combobox"; q.value = c ? [...c.querySelectorAll("[class*=single-value], [class*=multi-value__label]")].map(text).join(", ") : e.value;
    } else if (type === "select-one") { const o = e.selectedOptions[0]; q.value = o && e.value && !/^(select|choose)\b/i.test(text(o)) ? text(o) : ""; q.options = [...e.options].map(text); }
    add(e, q);
  }
  return out;
}"""


def scan(page):
    items, names = page.evaluate(SCAN), set()
    for x in items:  # consent choices under a phone number also carry the title "Phone"
        if x["q"] in names and x["kind"] in ("radio", "checkbox") and x["options"]:
            x["q"] += f" ({x['options'][0]})"
        names.add(x["q"])
    return items


def may_work(question, job, home):
    """"Yes" or "No" for a clear question about permission to work or sponsorship, otherwise nothing."""
    if re.search(r"\bwithout\b|\bother than\b|\bif (yes|no|so)\b", question, re.I):
        return ""
    sponsor = re.search(r"\b(require|need)\w*\b.{0,80}\bsponsor", question, re.I)
    allowed = re.search(r"(authori[sz]ed|eligible|entitled|permitted|permission) to (legally |lawfully )?work|right to work", question, re.I)
    if bool(sponsor) == bool(allowed):
        return ""
    places = match.countries_in(question) or set((job or {}).get("countries") or [])
    if len(places) != 1 or not home:
        return ""
    return "Yes" if (home in places) == bool(allowed) else "No"


def answer_for(question, profile, job=None):
    """What the profile says, or nothing. A question this does not know is left to the user."""
    q = re.sub(r"[*✱]", "", question).strip()
    if PRIVATE.search(q):
        return ""
    if len(q) <= 60:
        for pattern, key in FIELDS:
            if re.search(pattern, q, re.I):
                return str(profile.get(key) or "")
    if re.search(r"\bhow did you (first )?(hear|learn|find)", q, re.I):
        return profile.get("heard", "")
    if re.search(r"notice period|when (can|could|would) you (start|join)|earliest (start|joining)|(available|preferred) start date", q, re.I):
        start = profile.get("start", "")
        return "" if re.search(r"\b(days|weeks|months)\b", q, re.I) and not re.search(r"\d+ ?(days|weeks|months)|^\d+$", start) else start
    if re.search(r"salary|compensation|stipend|\bctc\b|\bpay\b", q, re.I) and re.search(r"expect|desired|preferred|requirement", q, re.I):
        return profile.get("pay", "")
    return may_work(q, job, profile.get("home"))


def choose(options, wanted):
    """The one option that means the answer. None when it is not clear."""
    wanted = wanted.lower().strip()
    exact = [i for i, o in enumerate(options) if o.lower().strip() == wanted]
    found = exact or [i for i, o in enumerate(options) if re.match(re.escape(wanted) + r"(?!\w)", o.strip(), re.I)]
    return found[0] if len(found) == 1 else None


def put(page, item, value):
    box = page.locator(f'[data-jf="{item["id"]}"]')
    if item["kind"] == "combobox":
        box.click()
        box.fill(value)
        options = page.locator("[role=option]:visible")
        try:
            options.first.wait_for(timeout=2500)
            pick = choose(options.all_inner_texts(), value)
        except Exception:
            pick = None
        if pick is None:
            box.fill("")
            box.press("Escape")
        else:
            options.nth(pick).click()
    elif item["kind"] in ("select-one", "radio", "buttons"):
        pick = choose(item["options"], value)
        if pick is None:
            return
        if item["kind"] == "select-one":
            box.select_option(index=pick)
        elif item["kind"] == "radio":
            page.locator(f'[data-jf-group="{item["id"]}"]').nth(pick).check(force=True)
        else:
            page.locator(f'[data-jf-yes="{item["id"]}"]').nth(pick).click()
    elif item["kind"] in ("text", "email", "tel", "url", "textarea"):
        box.fill(value)


def attach(page, profile, resume, letter):
    """The employer sees your name on the file, not the app's file name."""
    name = re.sub(r"[^A-Za-z0-9]+", "_", profile.get("name") or "").strip("_") or "My"
    files = [x for x in scan(page) if x["kind"] == "file"]
    for x in files:
        place = page.locator(f'[data-jf="{x["id"]}"]')
        if re.search(r"cover", x["hint"], re.I):
            if letter:
                place.set_input_files({"name": f"{name}_Cover_Letter.txt", "mimeType": "text/plain", "buffer": letter.encode("utf-8")})
        elif re.search(r"resume|cv\b", x["hint"], re.I) or len(files) == 1:
            place.set_input_files({"name": f"{name}_Resume.docx", "buffer": Path(resume).read_bytes(),
                                   "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"})
            return f"{name}_Resume.docx"
    return ""


def fill(page, profile, resume, letter="", job=None):
    """Fills empty questions it has an answer for and attaches the resume. Returns the name of the attached file."""
    attached = attach(page, profile, resume, letter)
    if attached:
        page.wait_for_timeout(2500)  # some sites read the resume and fill in fields themselves
    done = set()
    while True:  # an answer can add questions and change the numbers, so look again after each one
        todo = next(((x, a) for x in scan(page) if not x["value"] and x["kind"] != "file" and x["q"] not in done
                     for a in [answer_for(x["q"], profile, job)] if a), None)
        if not todo:
            return attached
        done.add(todo[0]["q"])
        try:
            put(page, *todo)
        except Exception as error:
            print("Skipped a question:", type(error).__name__)


def review(page, attached):
    """What the user approves: every answer, and the required questions still open."""
    items, body = scan(page), page.evaluate("document.body.innerText")
    answers = [{"q": x["q"], "value": x["value"]} for x in items if x["value"] and x["kind"] != "file"]
    files = [x["value"] for x in items if x["kind"] == "file" and x["value"]]
    if attached and attached not in files and attached in body:  # some sites take the file and show only its name
        files.append(attached)
    missing = [x["q"] for x in items if x["required"] and not x["value"] and x["kind"] != "file"]
    if not any("resume" in f.lower() or f == attached for f in files):
        missing.append("Resume")
    missing += [x["q"] for x in items if x["required"] and not x["value"] and x["kind"] == "file" and re.search("cover", x["hint"], re.I)]
    answers += [{"q": "Attached file", "value": f} for f in files]
    digest = hashlib.sha256(json.dumps([page.url, answers, missing]).encode()).hexdigest()
    return {"answers": answers, "missing": missing, "digest": digest}


def submit_button(page):
    return page.get_by_role("button", name=SUBMIT).filter(visible=True)


def confirmed(page):
    """The form is gone and the page says thank you. Only ask this after the form was there."""
    return not submit_button(page).count() and bool(re.search(r"/(confirmation|thanks)\b", urlsplit(page.url).path) or DONE.search(page.evaluate("document.body.innerText")))


def session(page, task, write, command, pause=1.5):
    """Keeps the app up to date until the application is sent or the window is closed.

    write(status) saves the status. command() returns the digest the user approved, once, or nothing."""
    host = urlsplit(page.url).hostname or ""
    attached = fill(page, task["profile"], task["resume"], task.get("letter", ""), task.get("job"))
    can_send = bool(SEND_HOSTS.match(host))
    clicked, note = 0, ""
    while True:
        if submit_button(page).count():
            task["had_form"] = True  # a page about a closed job must not count as sent
        elif task.get("had_form") and confirmed(page):
            write({"state": "sent"})
            return "sent"
        if clicked:
            write({"state": "sending" if time.time() - clicked < 20 else "unsure"})
        else:
            approved = command()  # read this first, so the form is checked after the approval
            now = review(page, attached)
            if approved:
                button = submit_button(page)
                if approved != now["digest"]:
                    note = "The form changed after you looked at it, so nothing was sent. Check the answers and press Send again."
                elif now["missing"] or not can_send or button.count() != 1:
                    note = "This form cannot be sent from here. Finish it in the browser window."
                else:
                    clicked = time.time()  # set first: whatever happens next, it is never pressed twice
                    write({"state": "sending"})
                    try:
                        button.click(timeout=10000)
                    except Exception as error:
                        print("Submit:", type(error).__name__)
                    continue
            write({"state": "review", "can_send": can_send, "note": note} | now)
        page.wait_for_timeout(int(pause * 1000))


def main():
    from playwright.sync_api import sync_playwright
    path = Path(sys.argv[1])
    task = json.loads(path.read_text(encoding="utf-8"))
    path.unlink()
    status, order = Path(task["status"]), Path(task["command"])
    last = {"state": "opening"}

    def write(value):
        last.clear()
        last.update(value)
        temporary = status.with_suffix(".tmp")
        temporary.write_text(json.dumps(value | {"time": time.time(), "link": task["link"]}, ensure_ascii=False), encoding="utf-8")
        for _ in range(20):  # Windows refuses while the app is reading the file
            try:
                return temporary.replace(status)
            except PermissionError:
                time.sleep(0.05)

    def command():
        if not order.exists():
            return ""
        text = order.read_text(encoding="utf-8")
        order.unlink()
        return text

    first, _, surname = task["profile"].get("name", "").partition(" ")
    task["profile"] |= {"first": first, "last": surname}
    write({"state": "opening"})
    with sync_playwright() as p:
        for channel in ("msedge", "chrome"):
            try:
                browser = p.chromium.launch(channel=channel, headless=False)
                break
            except Exception as error:
                print(channel, type(error).__name__)
        else:
            write({"state": "failed", "note": "Edge or Chrome is needed."})
            return
        page = browser.new_page(no_viewport=True)
        try:
            page.goto(task["url"], wait_until="domcontentloaded", timeout=60000)
            try:
                page.wait_for_selector("input[type=file]", state="attached", timeout=20000)
            except Exception:
                pass
            page.wait_for_timeout(1500)
            while True:
                try:
                    session(page, task, write, command)
                    break
                except Exception as error:
                    # Moving to the next page interrupts a scan. After Submit, only look for the confirmation.
                    if page.is_closed() or "navigation" not in str(error):
                        raise
                    page.wait_for_load_state("domcontentloaded")
                    page.wait_for_timeout(1000)
                    if last["state"] in ("sending", "unsure"):
                        for _ in range(200):
                            try:
                                if confirmed(page):
                                    write({"state": "sent"})
                                    break
                            except Exception:
                                if page.is_closed():
                                    raise
                            write({"state": "unsure"})
                            page.wait_for_timeout(1500)
                        break
            page.wait_for_event("close", timeout=0)
        except Exception as error:
            print(type(error).__name__, str(error)[:300])
            if last["state"] in ("sending", "unsure"):
                write({"state": "unsure", "closed": True})
            elif last["state"] != "sent":
                write({"state": "closed"})


if __name__ == "__main__":
    main()
