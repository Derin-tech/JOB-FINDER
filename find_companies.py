from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re

from jobs import PLACES, fetch, read_list

CANDIDATES = """
cred meesho phonepe groww razorpay razorpaysoftwareprivatelimited postman
druva hackerrank inmobi mindtickle zeta upstox sharechat paytm dreamsports
slice jupiter zepto swiggy urbancompany navi porter spinny yellowai
observeai sarvam atlan hasura chargebee browserstack whatfix innovaccer
rubrik databricks stripe mongodb cloudflare twilio gitlab elastic okta
coinbase airbnb samsara purestorage nutanix confluent notion openai
""".split()


def check(pair):
    source, company = pair
    try:
        jobs = fetch(source, company)
    except Exception:
        return None
    india = sum(bool(re.search(PLACES, j["location"], re.I)) for j in jobs)
    if india:
        print(f"Found {source} {company}: {india} India openings")
        return f"{source} {company}"


pairs = [(s, c) for c in CANDIDATES for s in ("greenhouse", "lever", "ashby")]
with ThreadPoolExecutor(max_workers=10) as pool:
    found = [line for line in pool.map(check, pairs) if line]

if found:
    old = [x for x in read_list("companies.txt") if "postman" not in x]
    lines = sorted(set(old + found))
    Path("companies.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSaved {len(lines)} feeds to companies.txt")