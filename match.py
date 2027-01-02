"""Compares one job with the user's profile: eligible, almost, stretch, blocked or check."""
import html
import re
from collections import Counter

# Skill -> pattern. Matching ignores case except inside (?-i:...).
SKILLS = {
    "Python": r"python", "Java": r"java", "C++": r"c\+\+", "C#": r"c#|\.net",
    "JavaScript": r"javascript", "TypeScript": r"typescript",
    "Go": r"golang|(?-i:Go)(?=\s*(?:[,/);.]|or\b|and\b|$))", "Rust": r"(?-i:Rust)",
    "Kotlin": r"kotlin", "Swift": r"(?-i:Swift)", "Ruby": r"ruby", "PHP": r"php",
    "Scala": r"(?-i:Scala)", "R": r"(?-i:R)(?=\s*(?:[,/)]|or\b|and\b))", "MATLAB": r"matlab",
    "HTML / CSS": r"html5?|css3?", "React": r"react(\.?js)?", "Next.js": r"next\.?js",
    "Angular": r"angular(js)?", "Vue": r"vue(\.?js)?", "Node.js": r"node(\.?js)?",
    "Django / Flask": r"django|flask|fastapi", "Spring": r"spring ?boot|(?-i:Spring) (framework|mvc)",
    "SQL": r"sql|mysql|postgres(ql)?|sqlite", "NoSQL": r"nosql|mongodb|cassandra|dynamodb|redis",
    "Data structures and algorithms": r"data structures?|algorithms?", "Git": r"git|github", "Linux": r"linux|unix",
    "AWS": r"aws|amazon web services", "Azure": r"azure", "Google Cloud": r"gcp|google cloud( platform)?",
    "Docker": r"docker|containeri[sz]ation", "Kubernetes": r"kubernetes|k8s", "Terraform": r"terraform",
    "CI/CD": r"ci ?/ ?cd|jenkins|github actions", "REST APIs": r"restful|rest(ful)? apis?",
    "GraphQL": r"graphql", "Kafka": r"kafka", "Spark": r"(?-i:Spark)|pyspark", "Airflow": r"airflow",
    "Machine learning": r"machine learning|scikit-learn|sklearn", "Deep learning": r"deep learning|neural networks?",
    "PyTorch / TensorFlow": r"pytorch|tensorflow|keras", "LLMs": r"llms?|large language models?|langchain",
    "RAG": r"(?-i:RAG)|retrieval[- ]augmented", "NLP": r"nlp|natural language processing",
    "Computer vision": r"computer vision|opencv", "Pandas / NumPy": r"pandas|numpy",
    "Statistics": r"statistics|statistical", "Tableau / Power BI": r"tableau|power ?bi", "Excel": r"(?-i:Excel)",
    "Android": r"android", "iOS": r"(?-i:iOS)", "Testing": r"selenium|unit test(s|ing)|pytest|junit|test automation",
    "System design": r"system design|distributed systems?", "Networking": r"tcp/ip|networking protocols?",
    "Cybersecurity": r"cybersecurity|penetration testing|owasp", "Figma": r"figma",
}
PATTERNS = {k: re.compile(rf"(?<![\w+#])(?:{p})(?![\w+#])", re.I) for k, p in SKILLS.items()}


def literal_starts(pattern):
    """The fixed text each alternative begins with. Looking for it first is about 10 times faster than the full pattern."""
    parts, depth = [""], 0
    for c in re.sub(r"\(\?-i:(\w+)\)", r"\1", pattern):
        depth += (c == "(") - (c == ")")
        if c == "|" and not depth:
            parts.append("")
        else:
            parts[-1] += c
    starts = []
    for part in parts:
        text = re.match(r"(?:\\.|[^\\()\[\]?*+|])*", part)[0]
        if part[len(text):len(text) + 1] in ("?", "*"):
            text = re.sub(r"\\?.$", "", text)
        starts.append(re.sub(r"\\(.)", r"\1", text).lower())
    return starts


STARTS = {k: literal_starts(p) for k, p in SKILLS.items()}
# Knowing the first skill is fair evidence of the others.
IMPLIES = {
    "TypeScript": ["JavaScript"], "React": ["JavaScript"], "Angular": ["JavaScript"], "Vue": ["JavaScript"],
    "Node.js": ["JavaScript"], "Next.js": ["React", "JavaScript"], "Django / Flask": ["Python"],
    "Spring": ["Java"], "Pandas / NumPy": ["Python"], "PyTorch / TensorFlow": ["Deep learning", "Machine learning"],
    "Deep learning": ["Machine learning"], "RAG": ["LLMs"], "Kubernetes": ["Docker"],
}
PRACTISE = {"Data structures and algorithms", "System design", "Statistics"}  # learned by practice, not by a project
LEARN = {
    "Data structures and algorithms": "https://leetcode.com/studyplan/leetcode-75/",
    "System design": "https://github.com/donnemartin/system-design-primer",
    "Statistics": "https://www.khanacademy.org/math/statistics-probability",
    "Python": "https://docs.python.org/3/tutorial/", "Java": "https://dev.java/learn/",
    "C++": "https://www.learncpp.com/", "JavaScript": "https://javascript.info/",
    "TypeScript": "https://www.typescriptlang.org/docs/", "Go": "https://go.dev/tour/",
    "Rust": "https://doc.rust-lang.org/book/", "React": "https://react.dev/learn",
    "Next.js": "https://nextjs.org/learn", "Node.js": "https://nodejs.org/en/learn",
    "SQL": "https://sqlbolt.com/", "Git": "https://git-scm.com/book/en/v2", "AWS": "https://skillbuilder.aws/",
    "Azure": "https://learn.microsoft.com/training/azure/", "Docker": "https://docs.docker.com/get-started/",
    "Google Cloud": "https://www.skills.google/", "Kubernetes": "https://kubernetes.io/docs/tutorials/",
    "Terraform": "https://developer.hashicorp.com/terraform/tutorials",
    "CI/CD": "https://docs.github.com/actions", "GraphQL": "https://graphql.org/learn/",
    "PyTorch / TensorFlow": "https://pytorch.org/tutorials/", "Spark": "https://spark.apache.org/docs/latest/",
    "Kafka": "https://kafka.apache.org/quickstart", "Linux": "https://linuxjourney.com/",
    "Machine learning": "https://developers.google.com/machine-learning/crash-course",
    "LLMs": "https://huggingface.co/learn", "RAG": "https://huggingface.co/learn",
    "Pandas / NumPy": "https://pandas.pydata.org/docs/getting_started/",
    "HTML / CSS": "https://developer.mozilla.org/docs/Learn_web_development",
}

INTERN = re.compile(r"\b(interns?|internships?|apprentice(ship)?|co-?op|working student|werkstudent\w*|"
                    r"praktik\w+|summer analyst|industrial placement)\b", re.I)
ENTRY = re.compile(r"\b(new grad(uate)?s?|graduate|junior|jr|entry[- ]level|early[- ]career|fresher|campus|"
                   r"university grad\w*|trainee)\b", re.I)
SENIOR = re.compile(r"\b(senior|sr|staff|principal|lead|manager|director|head|architect|vp|president|"
                    r"expert|distinguished|fellow|ii|iii|iv)\b", re.I)

COUNTRIES = {
    "India": r"india|bengaluru|bangalore|hyderabad|pune|chennai|mumbai|gurgaon|gurugram|noida|delhi|kochi|"
             r"trivandrum|thiruvananthapuram|kolkata|ahmedabad|jaipur|coimbatore",
    "United States": r"united states|usa|u\.s\.a?\.?|(?-i:US)|san francisco|new york|nyc|seattle|austin|boston|chicago|"
                     r"los angeles|san jose|palo alto|mountain view|sunnyvale|santa clara|san mateo|denver|atlanta|"
                     r"bellevue|redmond|san diego|california|texas|washington|north america",
    "Canada": r"canada|toronto|vancouver|montr[eé]al|ottawa|waterloo|calgary|qu[eé]bec|north america",
    "United Kingdom": r"united kingdom|uk|england|scotland|london|manchester|edinburgh|cambridge, uk",
    "Ireland": r"ireland|dublin|cork", "Germany": r"germany|deutschland|berlin|munich|münchen|hamburg|frankfurt|stuttgart|darmstadt|cologne|köln",
    "Netherlands": r"netherlands|nederland|amsterdam|rotterdam|eindhoven|the hague|den haag|utrecht|delft", "France": r"france|paris|toulouse|grenoble|lyon",
    "Spain": r"spain|madrid|barcelona", "Portugal": r"portugal|lisbon|porto", "Italy": r"italy|milan|rome|turin",
    "Switzerland": r"switzerland|zurich|zürich|geneva|lausanne|basel", "Austria": r"austria|vienna", "Belgium": r"belgium|brussels",
    "Sweden": r"sweden|stockholm|gothenburg", "Denmark": r"denmark|copenhagen|aarhus", "Norway": r"norway|oslo",
    "Finland": r"finland|helsinki", "Poland": r"poland|warsaw|krakow|kraków|wroclaw", "Czechia": r"czech\w*|prague|brno",
    "Romania": r"romania|bucharest|cluj", "Hungary": r"hungary|budapest", "Serbia": r"serbia|belgrade",
    "Israel": r"israel|tel aviv|haifa|yokneam|raanana", "United Arab Emirates": r"united arab emirates|uae|dubai|abu dhabi",
    "Saudi Arabia": r"saudi arabia|riyadh", "Singapore": r"singapore", "Japan": r"japan|tokyo|osaka",
    "South Korea": r"korea|seoul", "China": r"china|beijing|shanghai|shenzhen", "Hong Kong": r"hong kong",
    "Taiwan": r"taiwan|taipei|hsinchu", "Malaysia": r"malaysia|kuala lumpur|penang", "Indonesia": r"indonesia|jakarta",
    "Vietnam": r"vietnam|hanoi|ho chi minh", "Thailand": r"thailand|bangkok", "Philippines": r"philippines|manila",
    "Australia": r"australia|sydney|melbourne|brisbane", "New Zealand": r"new zealand|auckland|wellington",
    "Brazil": r"brazil|brasil|s[aã]o paulo", "Mexico": r"mexico|guadalajara", "Argentina": r"argentina|buenos aires",
    "Colombia": r"colombia|bogot[aá]", "Costa Rica": r"costa rica", "South Africa": r"south africa|cape town|johannesburg",
    "Egypt": r"egypt|cairo", "Nigeria": r"nigeria|lagos", "Kenya": r"kenya|nairobi", "Turkey": r"turkey|türkiye|istanbul",
    "Luxembourg": r"luxembourg", "Qatar": r"qatar|doha", "Iceland": r"iceland|reykjav[ií]k", "Armenia": r"armenia|yerevan",
    "Greece": r"greece|athens", "Estonia": r"estonia|tallinn", "Lithuania": r"lithuania|vilnius", "Latvia": r"latvia|riga",
    "Bulgaria": r"bulgaria|sofia", "Croatia": r"croatia|zagreb", "Ukraine": r"ukraine|kyiv", "Pakistan": r"pakistan|karachi|lahore",
    "Bangladesh": r"bangladesh|dhaka", "Sri Lanka": r"sri lanka|colombo", "Nepal": r"nepal|kathmandu",
}
COUNTRY_RE = {k: re.compile(rf"(?<!\w)(?:{p})(?!\w)", re.I) for k, p in COUNTRIES.items()}
ISO = dict(zip("IN US CA GB IE DE NL FR ES PT IT CH AT BE SE DK NO FI PL CZ RO HU RS IL AE SA SG JP KR CN HK TW MY ID "
               "VN TH PH AU NZ BR MX AR CO CR ZA EG NG KE TR LU QA IS AM GR EE LT LV BG HR UA PK BD LK NP".split(), COUNTRIES))
STATES = re.compile(r",\s*(A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADL]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|"
                    r"S[CD]|T[NX]|UT|V[AT]|W[AIVY])\b")
EUROPE = {"Ireland", "Germany", "Netherlands", "France", "Spain", "Portugal", "Italy", "Austria", "Belgium", "Sweden",
          "Denmark", "Finland", "Poland", "Czechia", "Romania", "Hungary",
          "Luxembourg", "Greece", "Estonia", "Lithuania", "Latvia", "Bulgaria", "Croatia"}
DEGREES = {"bachelor": 1, "master": 2, "phd": 3}
LABELS = {"eligible": "Eligible", "almost": "Almost there", "stretch": "Bigger skill gap",
          "check": "Check yourself", "blocked": "Not eligible"}


def plain(text):
    """HTML (possibly escaped) to text, one line per block element."""
    text = html.unescape(text or "")
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?i)<(br|/?p|/?div|/?li|/?ul|/?ol|/?h\d|/?tr)\b[^>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\xa0", " ")
    lines = (re.sub(r"[ \t]+", " ", x).strip() for x in text.splitlines())
    return "\n".join(x for x in lines if x)


def skills_in(text):
    text = text or ""
    low = text.lower()
    return [name for name, p in PATTERNS.items() if any(s in low for s in STARTS[name]) and p.search(text)]


def with_implied(skills):
    out, todo = set(), list(skills)
    while todo:
        s = todo.pop()
        if s not in out:
            out.add(s)
            todo += IMPLIES.get(s, [])
    return out


def countries_in(location):
    found = {c for c, p in COUNTRY_RE.items() if p.search(location or "")}
    first = re.match(r"\s*([A-Z]{2})\s*(,|-|$)", location or "")  # Amazon writes "IN, KA, Bengaluru"
    if first and first[1] in ISO:
        # CA, DE and IN are also US states: "CA, San Francisco", "DE - Wilmington"
        state = (first[1] == "IN" or STATES.match("," + first[1])) and ("United States" in found or first[2] == "-")
        if not state:
            return {ISO[first[1]]}
    if not found and STATES.search(location or ""):
        found.add("United States")
    if re.search(r"\b(emea|europe|eu)\b", location or "", re.I):
        found |= EUROPE
    return found


def job_countries(job):
    """Some feeds say only "In-Office" and put the city in the title."""
    return countries_in(job["location"]) or countries_in(job["title"])


def is_remote(job):
    return bool(job.get("remote") or re.search(r"\b(remote|anywhere|worldwide)\b", job["location"], re.I))


def level(title, text=""):
    """internship, entry or None (experienced, or not stated)."""
    if INTERN.search(title):
        return "internship"
    if SENIOR.search(title):
        return None
    if ENTRY.search(title):
        return "entry"
    years = years_needed(plain(text)) if text else None
    return "entry" if years is not None and years <= 1 else None


PREFERRED = re.compile(r"\b(prefer\w*|nice[- ]to[- ]have\w*|good to have|bonus|desir(ed|able)|(is|are|be) a plus|a (big )?plus|"
                       r"stand out|ideally|optional)\b", re.I)
REQUIRED_HEAD = re.compile(r"\b(requirements?|required|qualifications?|must[- ]haves?|what you.{0,12}(bring|need|have)|"
                           r"skills|who you are|about you|looking for|you have|you bring|what we need|eligibility|your profile)\b", re.I)
OTHER_HEAD = re.compile(r"\b(benefits?|perks|about (us|the (team|company|role))|who we are|responsibilit\w+|what you.{0,6}(do|work)|"
                        r"the role|equal opportunity|compensation|we offer|your tasks|what we offer|how to apply)\b", re.I)


def split_lines(text):
    """Lines that state requirements, and lines that state preferences."""
    mode, required, preferred, everything = "other", [], [], []
    for line in text.splitlines():
        heading = len(line) < 70 and len(line.split()) <= 9 and not re.search(r"[.,;]\s*$", line)
        # A short bullet such as "Python (preferred)" names a skill, so it is not a heading.
        if heading and not skills_in(line):
            new = ("preferred" if PREFERRED.search(line) else "other" if OTHER_HEAD.search(line)
                   else "required" if REQUIRED_HEAD.search(line) else None)
            if new:
                mode = new
                continue
        if mode == "preferred" or PREFERRED.search(line):
            preferred.append(line)
        else:
            everything.append(line)
            if mode == "required":
                required.append(line)
    return (required or everything), preferred


def skill_groups(lines):
    """Each group is a list of skills of which any one is enough."""
    groups = []
    for line in lines:
        for part in re.split(r"(?<=[a-z)])\. ", line):
            found = skills_in(part)
            any_of = re.search(r"\b(or|one of|any of|such as|like|similar|including|at least one|preferably)\b|e\.g|/", part, re.I)
            if len(found) > 1 and any_of:
                groups.append(found)
            else:
                groups += [[s] for s in found]
    singles = {g[0] for g in groups if len(g) == 1}
    out = []
    for g in groups:
        if (len(g) == 1 or not singles & set(g)) and g not in out:
            out.append(g)
    return out


NUMBERS = "zero one two three four five six seven eight nine ten".split()
NUMBER = re.compile(rf"\b({'|'.join(NUMBERS)})\b", re.I)


def digits(line):
    """"two (2) or more years" -> "2+ years\""""
    line = NUMBER.sub(lambda m: str(NUMBERS.index(m[1].lower())), line)
    line = re.sub(r"(\d\+?)\s*\(\d{1,2}\+?\)", r"\1", line)
    return re.sub(r"(\d) or more(?= (?:years?|yrs?))", r"\1+", line)


def years_needed(text):
    """Highest minimum experience stated on a requirement line."""
    wanted = []
    for line in split_lines(text)[0]:
        if "experience" in line.lower():
            numbers = [int(n) for n in re.findall(r"(?<![\d.])(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d{1,2}\s*\+?)?\s*(?:years?|yrs?)", digits(line), re.I)]
            numbers = [n for n in numbers if n <= 15]
            if numbers:
                wanted.append(min(numbers))  # "MS and 2 years or BS and 5 years"
    return max(wanted) if wanted else None


def degree_needed(title, lines):
    def levels(s):
        found = set()
        if re.search(r"\b(bachelor\w*|undergrad\w*|b\.?\s?tech|b\.?e\.?\s*/|b\.?sc)\b", s, re.I) or re.search(r"\bB\.?[SA]\b", s):
            found.add(1)
        if re.search(r"\b(master[’']?s|m\.?\s?tech|m\.?sc|mba)\b", s, re.I) or re.search(r"\bM\.?S\b(?! (Office|Excel|SQL|Teams|Word))", s):
            found.add(2)
        if re.search(r"\b(ph\.?\s?d|doctora\w+)\b", s, re.I):
            found.add(3)
        return found
    found = levels(title) or set().union(*(levels(x) for x in lines), set())
    return min(found) if found else None


def graduation_problem(text, year):
    """A reason only if graduation years are stated and none of the statements fits."""
    if not year:
        return None
    wanted = set()
    for line in text.splitlines():
        for part in re.split(r"(?<=[a-z\d)])\. ", line):
            if not re.search(r"\b(graduat\w+|class of|batch|passing out|pass[- ]?out)\b", part, re.I):
                continue
            years = [int(y) for y in re.findall(r"\b(20[2-3]\d)\b", part)]
            if not years:
                continue
            low, high = min(years), max(years)
            if len(years) == 1 and re.search(r"or (later|after|beyond)|onwards?|\bafter\b|no earlier", part, re.I):
                high = 9999
            elif len(years) == 1 and re.search(r"or (earlier|before)|\b(before|by|no later)\b", part, re.I):
                low = 0
            if low <= year <= high:
                return None
            wanted.update(years)
    return f"Wants graduation year {', '.join(map(str, sorted(wanted)))}; yours is {year}" if wanted else None


NO_SPONSOR = re.compile(r"\b(not|unable|cannot|can't|won't|no|without)\b(?:[^.\n]|(?<=[A-Z])\.){0,70}\bsponsor", re.I)
CITIZEN = re.compile(r"\b(must be|required|only|requires?|applicants?)\b[^\n]{0,50}\b(citizens?|citizenship|clearance|u\.?s\.? persons?)\b|"
                     r"\b(citizens?|citizenship|clearance|u\.?s\.? persons?)\b[^\n]{0,30}\b(required|only)\b|\bITAR\b", re.I)


def analyse(job, profile):
    """Adds the match result to the job and returns it."""
    text = plain(job["text"])
    required, preferred = split_lines(text)
    groups = skill_groups(required)
    where = job_countries(job)
    result = {"status": "check", "have": [], "missing": [], "gaps": [], "blockers": [], "notes": [],
              "bonus": [], "countries": sorted(where), "remote": is_remote(job), "score": 0}
    job.update(result)
    if not profile:
        job["notes"] = ["Add your profile to see whether you match."]
        return job

    mine = with_implied(profile.get("skills", []))
    label = " or ".join
    job["have"] = list(dict.fromkeys(" / ".join(s for s in g if s in mine) for g in groups if mine & set(g)))
    missing = [g for g in groups if not mine & set(g)]
    job["missing"] = [label(g) for g in missing]
    job["missing_groups"] = missing
    job["bonus"] = [s for s in skills_in("\n".join(preferred)) if s not in mine]

    years, have_years = years_needed(text), float(profile.get("experience") or 0)
    if years and years > have_years:
        line = f"Asks for {years}+ years of experience; you have {have_years:g}"
        (job["gaps"] if years - have_years <= 1 else job["blockers"]).append(line)
    need = degree_needed(job["title"], required)
    if need and need > DEGREES.get(profile.get("degree"), 1):
        job["blockers"].append(f"Wants a {['', 'bachelor', 'master’s', 'PhD'][need]} degree")
    problem = graduation_problem(text, int(profile.get("grad_year") or 0))
    if problem:
        job["blockers"].append(problem)

    home = profile.get("home") or "India"
    if where and home not in where:
        place = ", ".join(sorted(where)[:3])
        if NO_SPONSOR.search(text):
            job["blockers"].append(f"Based in {place} and says it does not sponsor visas")
        elif CITIZEN.search(text):
            job["blockers"].append(f"Based in {place} and seems to need citizenship or clearance")
        else:
            job["notes"].append(f"Based in {place}. Ask whether they sponsor a visa or hire from {home}.")
    elif "worldwide" in job["location"].lower():
        job["notes"].append("Remote and open worldwide, according to the listing.")
    elif not where:
        job["notes"].append("Country not clear. Check that they hire from where you live.")

    if job["blockers"]:
        job["status"] = "blocked"
    elif not text:
        job["notes"].append("The feed has no description, so skills could not be checked.")
    elif not groups:
        job["notes"].append("No skills recognised in the requirements. Read the posting.")
    elif not missing:
        job["status"] = "almost" if job["gaps"] else "eligible"
    elif len(missing) == 1 or (len(missing) <= 3 and len(groups) >= 2 * len(missing)):
        job["status"] = "almost"
    else:
        job["status"] = "stretch"
    job["score"] = round(100 * (len(groups) - len(missing)) / len(groups)) if groups else 0
    return job


def wanted(job, profile):
    """Location and level preferences."""
    if not profile:
        return True
    levels = profile.get("levels")
    if levels and job["level"] not in levels:
        return False
    chosen, where = set(profile.get("countries", [])), job_countries(job)
    if not chosen or not where or chosen & where:
        return True
    return bool(profile.get("remote") and is_remote(job) and (profile.get("home") in where))


def unlocks(jobs):
    """Skills that would, on their own, turn an 'almost' job into an eligible one."""
    count = Counter()
    for j in jobs:
        if j["status"] == "almost" and not j["gaps"] and len(j["missing_groups"]) == 1:
            count.update(j["missing_groups"][0])
    return count.most_common(6)


def advice(job):
    """Short, practical suggestions for one job."""
    out = []
    for group in job.get("missing_groups", []):
        pick = next((s for s in group if s in LEARN), group[0])
        tail = f" (any one of {', '.join(group)} is enough)" if len(group) > 1 else ""
        text = ("Practise {}{}. Expect it in the interview, and tick it in your profile once you are comfortable." if pick in PRACTISE
                else "Learn {}{}. Build one small project with it, put it on GitHub, then tick it in your profile.")
        out.append({"text": text.format(pick, tail),
                    "link": LEARN.get(pick)})
    if job["bonus"]:
        out.append({"text": "Not required, but they would like: " + ", ".join(job["bonus"][:6]) + ".", "link": None})
    if job["gaps"]:
        out.append({"text": "You are close on experience. Count internships, freelance and substantial project work, and apply anyway if the skills fit.", "link": None})
    if job["have"]:
        out.append({"text": "Lead with the experience that shows " + ", ".join(job["have"][:4]) + ".", "link": None})
    return out
