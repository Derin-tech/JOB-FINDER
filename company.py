"""What kind of company it is, what the job pays, and warning signs.

The lists are a hand-written starting point, not a rating. Edit them freely.
"""
import re

# Shown name -> how feeds write it. Famous companies that are hard to get into.
TOP = {
    "Google": "google deepmind", "Microsoft": "", "Amazon": "amazon", "Apple": "", "Meta": "", "Netflix": "", "NVIDIA": "", "Adobe": "",
    "Salesforce": "", "OpenAI": "", "Anthropic": "", "Databricks": "", "Stripe": "", "Airbnb": "", "Uber": "", "Lyft": "", "Figma": "",
    "Notion": "", "Snowflake": "", "Datadog": "", "Cloudflare": "", "MongoDB": "", "Coinbase": "", "Roblox": "", "Pinterest": "", "Reddit": "",
    "Discord": "", "Dropbox": "", "DoorDash": "doordashusa", "Instacart": "", "Robinhood": "", "Block": "", "Palantir": "", "SpaceX": "",
    "Waymo": "", "Scale AI": "scaleai", "Ramp": "", "Plaid": "", "Duolingo": "", "Vercel": "", "Perplexity": "", "Cohere": "",
    "ElevenLabs": "", "Cognition": "", "Rubrik": "", "Jane Street": "janestreet", "IMC Trading": "imc", "Jump Trading": "jumptrading",
    "Tower Research": "towerresearchcapital", "DRW": "drweng", "Optiver": "", "Point72": "", "Akuna Capital": "akunacapital",
    "Flow Traders": "flowtraders", "Hudson River Trading": "hudsonrivertrading", "Anduril": "andurilindustries", "Intel": "", "Qualcomm": "",
    "Cisco": "", "IBM": "", "Oracle": "", "Goldman Sachs": "", "JPMorgan Chase": "jpmorgan", "Morgan Stanley": "ms", "Mastercard": "", "Visa": "",
    "PayPal": "", "Atlassian": "", "LinkedIn": "", "Spotify": "", "Canva": "", "Binance": "", "Samsung": "", "Sony": "", "Intuit": "",
    "Flipkart": "", "Razorpay": "razorpaysoftware", "CRED": "", "PhonePe": "", "Zerodha": "", "Swiggy": "", "Zomato": "", "Meesho": "", "Groww": "",
}
KNOWN = {
    "Bosch": "boschgroup", "Citi": "", "Deutsche Bank": "db", "Wells Fargo": "wf", "HPE": "hewlettpackardenterprise", "HP": "", "Thales": "", "Philips": "",
    "Micron": "", "Marvell": "", "3M": "", "Target": "", "State Street": "", "London Stock Exchange Group": "lseg", "Cadence": "", "KLA": "",
    "CrowdStrike": "", "Autodesk": "", "eBay": "", "Motorola Solutions": "", "Guidewire": "", "Thoughtworks": "", "UiPath": "", "Elastic": "",
    "GitLab": "", "Okta": "", "Twilio": "", "Zscaler": "", "Netskope": "", "Pure Storage": "", "Commvault": "", "Samsara": "", "HackerRank": "",
    "Druva": "", "Freshworks": "", "Postman": "", "BrowserStack": "", "Zoho": "", "Chargebee": "", "InMobi": "", "Glance": "", "HighRadius": "",
    "Truecaller": "", "Zenoti": "", "Turing": "", "Paytm": "", "Zeta": "", "Mindtickle": "", "Upstox": "", "Unacademy": "", "ixigo": "", "Cars24": "",
    "NoBroker": "", "Turtlemint": "", "InterviewBit": "", "Lendingkart": "", "Whatfix": "", "Porter": "", "Navi": "", "Sarvam AI": "sarvam",
    "Atlan": "", "SigNoz": "", "CloudSEK": "", "Sigmoid": "", "Observe.AI": "observeai", "Tekion": "", "Asana": "", "Affirm": "", "Brex": "",
    "Chime": "", "SoFi": "", "Squarespace": "", "Flexport": "", "Deliveroo": "", "HelloFresh": "", "Adyen": "", "Monzo": "", "N26": "", "Celonis": "",
    "DeepL": "", "Doctolib": "", "GetYourGuide": "", "Grafana Labs": "grafanalabs", "Cockroach Labs": "cockroachlabs", "ClickHouse": "",
    "Cerebras": "", "SambaNova": "sambanovasystems", "Lightmatter": "", "Nuro": "", "Neuralink": "", "Verkada": "", "Benchling": "", "Linear": "",
    "Supabase": "", "Replit": "", "Temporal": "", "Contentsquare": "", "TCS": "tataconsultancyservices", "Infosys": "", "Wipro": "", "Accenture": "",
    "Capgemini": "", "Cognizant": "", "HCLTech": "hcl", "Tech Mahindra": "", "LTIMindtree": "", "Deloitte": "", "EY": "", "KPMG": "", "PwC": "",
    "Siemens": "", "Ericsson": "", "Nokia": "", "Dell": "", "SAP": "", "VMware": "", "Red Hat": "", "Canonical": "",
    "Jio": "", "Airtel": "", "Ola": "", "Nykaa": "", "Dream11": "dreamsports", "ShareChat": "", "Udaan": "", "Delhivery": "", "MakeMyTrip": "", "Nutanix": "",
}
LABELS = {"top": "⭐ Top company", "known": "✓ Well-known company", "startup": "🚀 Y Combinator startup",
          "own": "🏢 Smaller company, own careers page", "unknown": "❓ Unknown company, look it up"}
ORDER = list(LABELS)
BOARDS = {"himalayas", "remoteok", "remotive", "arbeitnow", "adzuna", "added"}  # anyone can post here


def key(name):
    name = re.sub(r"\b(pvt|private|ltd|limited|inc|llc|llp|corp|corporation|gmbh|co|plc)\b\.?", "", name.lower())
    return re.sub(r"[^a-z0-9]", "", name)


NAMES = {k: (shown, tier) for tier, names in (("known", KNOWN), ("top", TOP)) for shown, feeds in names.items()
         for k in [key(shown), *feeds.split()]}
NAMES["razorpaysoftwareprivatelimited"] = NAMES["razorpay"]

MONEY = r"(?:₹|\b(?:rs\.?|inr|usd|eur|gbp)|us\$|\$|£|€)\s?\d[\d,]*(?:\.\d+)?\s?(?:k\b|lakhs?|lacs?|lpa)?"
RANGE = re.compile(rf"{MONEY}(?:\s?(?:-|–|—|to)\s?(?:{MONEY}|\d[\d,]*(?:\.\d+)?\s?(?:k\b|lakhs?|lacs?|lpa)?))?", re.I)
LPA = re.compile(r"\b\d+(?:\.\d+)?(?:\s?(?:-|–|to)\s?\d+(?:\.\d+)?)?\s?(?:lpa|lakhs?(?: per annum| p\.?a\.?)?)\b", re.I)
PERIOD = re.compile(r"(?:per|an?|/)\s?(hour|hr|month|mo|year|yr|annum|week)\b|\b(hourly|monthly|annual|annually|yearly|weekly|p\.?m|p\.?a)\b", re.I)
PAY_WORD = re.compile(r"\b(salary|pay|paid|compensation|stipend|ctc|package|wage|hourly)\b", re.I)
EXTRA = re.compile(r"\b(allowance|reimburs\w*|housing|internet|wellness|travel|relocation|commut\w*|budget|revenue|funding|raised|referral|401)\b", re.I)
UNPAID = re.compile(r"\bunpaid\b|\bno (?:monthly )?stipend\b|\b(?:stipend|paid internship) (?:starts )?(?:only )?(?:after|w\.?e\.?f\.? the completion)\b|not? (?:a )?paid (?:position|internship|role)|without (?:any )?(?:pay|stipend)\b", re.I)
NOT_UNPAID = re.compile(r"unpaid (time|leave|overtime|break|pto|parental|sabbatical)|\b(not|never) (an )?unpaid", re.I)
FEE = re.compile(r"\b(registration|training|enrol?lment|application|processing|onboarding|certificate) (fee|charge)s?\b|"
                 r"\b(security|refundable) deposit\b|\bpay (a )?(fee|deposit)\b", re.I)
NO_FEE = re.compile(r"\b(no|not|never|without|free|zero|don.t|doesn.t)\b", re.I)


def amount(low, high, currency, period):
    """10000, 25000, INR, monthly -> ₹10,000 – ₹25,000 a month"""
    low, high = float(low or 0), float(high or 0)
    if not low and not high:
        return ""
    sign = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get(currency or "", (currency or "") + " ")
    unit = {"hourly": "an hour", "weekly": "a week", "monthly": "a month", "annual": "a year", "yearly": "a year"}.get(period or "annual", "")
    def show(n):
        return f"₹{n / 100000:g} lakh" if sign == "₹" and n >= 100000 and unit == "a year" else f"{sign}{n:,.0f}"
    values = [show(n) for n in dict.fromkeys(x for x in (low, high) if x)]
    return f"{' – '.join(values)} {unit}".strip()


def pay_in(text):
    """Pay as the posting states it, or nothing."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        nearby = " ".join(lines[max(0, i - 2):i + 1])
        found = LPA.search(line) or RANGE.search(line)
        if not found:
            continue
        alone = len(line) < 45  # Greenhouse writes "$54 — $60 USD" on its own line
        around = line[max(0, found.start() - 70):found.end() + 40]
        if EXTRA.search(around) or not (PAY_WORD.search(around) or re.search(r"\d\s?lpa\b", line, re.I) or alone and (re.search(r"[—–-]", found[0]) or PAY_WORD.search(nearby))):
            continue
        shown, period = found[0].strip(" ,."), PERIOD.search(line[found.end():found.end() + 40]) or PERIOD.search(around)
        ends = [x.strip() for x in re.split(r"\s?[—–]\s?", shown)]
        if len(ends) == 2 and ends[0] == ends[1]:
            shown = ends[0]
        if "lpa" in shown.lower() or "lakh" in shown.lower():
            return shown
        number = float(re.sub(r"[^\d.]", "", re.search(r"\d[\d,]*(\.\d+)?", shown)[0]))
        word = (period[1] or period[2]).lower()[:2] if period else ""
        unit = {"ho": "an hour", "hr": "an hour", "mo": "a month", "pm": "a month", "p.": "", "ye": "a year", "yr": "a year", "an": "a year",
                "we": "a week", "pa": "a year"}.get(word, "")
        if not unit and re.match(r"us\$|\$|€|£", shown, re.I):
            unit = "an hour" if 10 <= number < 300 else "a year" if number >= 20000 else ""
        return f"{shown} {unit}".strip()
    return ""


def describe(job, text):
    """Adds the company type, pay and warnings to a job. text: the plain description."""
    source = job.get("source", "")
    shown, tier = NAMES.get(key(job["company"]), ("", ""))
    if not tier:
        tier = "startup" if source == "yc" else "unknown" if source in BOARDS or not source else "own"
    job["employer"] = shown or (job["company"] if job["company"] != job["company"].lower() else job["company"].title())
    job["tier"] = tier
    job["pay"] = job.get("pay") or pay_in(text)
    warnings = []
    lines = text.splitlines()
    if any(UNPAID.search(x) and not NOT_UNPAID.search(x) for x in lines):
        warnings.append("Unpaid, or unpaid at first, according to the posting")
        job["pay"] = ""
    if any(FEE.search(x) and not NO_FEE.search(x) for x in lines):
        warnings.append("Mentions a fee or deposit. Real employers do not charge you to work")
    if source in BOARDS and tier in ("top", "known"):
        warnings.append(f"Listed on a job board. Check that it is also on {job['employer']}'s own careers page")
    job["warnings"] = warnings
    return job
