from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


import report

from jobs import fetch, read_list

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


def check(line):
    try:
        source, company = line.split()
        count = sum(bool(report.category(j["title"]))
                    for j in fetch(source, company))
    except Exception:
        return None
    if count:
        print(f"Found {line}: {count}")
        return line


candidates = [f"{s} {n}" for n in NAMES for s in ("greenhouse", "lever", "ashby")]
candidates += [f"smartrecruiters {n}" for n in SMART] + EXTRA
candidates = sorted(set(candidates + read_list("companies.txt")))

with ThreadPoolExecutor(max_workers=10) as pool:
    found = [x for x in pool.map(check, candidates) if x]

# These need a key or often have no openings for a while, so an empty result does not remove them.
found = sorted(set(found) | {x for x in candidates if x.startswith(("adzuna", "workday-india", "yc", "himalayas", "workable"))})

if found:
    Path("companies.txt").write_text("\n".join(found) + "\n", encoding="utf-8")
    print(f"\nSaved {len(found)} feeds")