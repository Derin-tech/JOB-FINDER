"""Tests candidate feeds and rewrites companies.txt with the ones that have tech jobs. Run by hand: python find_companies.py"""
from concurrent.futures import ThreadPoolExecutor

import requests

import report
from jobs import ROOT, fetch, read_list

NAMES = """
cred meesho phonepe groww razorpaysoftwareprivatelimited druva hackerrank inmobi
mindtickle zeta upstox sharechat paytm dreamsports slice jupiter zepto swiggy
urbancompany navi porter spinny yellowai observeai sarvam atlan hasura chargebee
browserstack whatfix innovaccer postman rubrik databricks stripe mongodb
cloudflare twilio gitlab elastic okta coinbase airbnb samsara purestorage
nutanix confluent notion openai anthropic figma snowflake datadog pinterest
reddit dropbox roblox lyft instacart discord scaleai cohere mistral perplexity
glean harness zscaler netskope thoughtspot commvault tekion sprinklr clevertap
moengage leadsquared darwinbox apna unacademy eightfold uniphore krutrim
rocketlane signoz appsmith tooljet composio smallest
ramp plaid brex vercel linear supabase replit cursor elevenlabs deepmind xai
duolingo asana hubspot squarespace spotify palantir waymo spacex neuralink
andurilindustries janestreet imc optiver akunacapital point72 drweng
hudsonrivertrading jumptrading towerresearchcapital flowtraders
monzo wise deliveroo revolut n26 adyen getyourguide hellofresh celonis
deepl traderepublic mistral doctolib contentsquare canva grab gojek
verkada affirm robinhood chime sofi block doordashusa flexport benchling
grafanalabs cockroachlabs temporal clickhouse wandb huggingface cerebras
sambanovasystems lightmatter zipline nuro aurorainnovation
""".split()
SMART = ["Freshworks", "Visa", "ServiceNow", "BoschGroup", "Sandisk"]
EXTRA = [
    "arbeitnow all",
    "remoteok all",
    "remotive all",
    "amazon amazon",
    "workday nvidia.wd5/NVIDIAExternalCareerSite",
    "workday adobe.wd5/external_experienced",
    "workday adobe.wd5/external_university",
    "workday salesforce.wd12/External_Career_Site",
]


# These need a key or often have no openings for a while, so an empty result does not remove them.
ALWAYS = ("adzuna", "workday-india", "yc", "himalayas", "workable")


def check(line, listed):
    """Whether to keep a feed. One that is already listed is not dropped because of a network problem."""
    if line in listed and line.startswith(ALWAYS):
        return True
    try:
        source, company = line.split()
        count = sum(bool(report.category(j["title"])) for j in fetch(source, company))
    except requests.HTTPError as error:
        return line in listed and error.response.status_code not in (404, 410)
    except Exception:
        return line in listed
    if count:
        print(f"Found {line}: {count}")
    return bool(count)


def main():
    listed = set(read_list("companies.txt"))
    candidates = {f"{s} {n}" for n in NAMES for s in ("greenhouse", "lever", "ashby")} | {f"smartrecruiters {n}" for n in SMART}
    candidates = sorted(candidates | set(EXTRA) | listed)
    with ThreadPoolExecutor(max_workers=10) as pool:
        found = [x for x, keep in zip(candidates, pool.map(lambda x: check(x, listed), candidates)) if keep]
    (ROOT / "companies.txt").write_text("\n".join(found) + "\n", encoding="utf-8")
    print(f"\nSaved {len(found)} feeds. Removed: {', '.join(sorted(listed - set(found))) or 'none'}")


if __name__ == "__main__":
    main()
