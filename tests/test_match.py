import pytest

import company
import match
import report

ME = {"skills": ["Python", "React", "SQL", "Git"], "grad_year": 2028, "degree": "bachelor", "home": "India",
      "experience": 0, "countries": [], "remote": True, "levels": ["internship", "entry"]}


def check(text, title="Software Engineer Intern", location="Bengaluru, India", profile=ME):
    job = {"title": title, "location": location, "text": text, "level": match.level(title, text)}
    return match.analyse(job, profile)


def req(*lines, more=""):
    return "<h3>Requirements</h3><ul>" + "".join(f"<li>{x}</li>" for x in lines) + "</ul>" + more


@pytest.mark.parametrize("place,expected", [
    ("Bengaluru", {"India"}), ("IN, KA, Bengaluru", {"India"}), ("US, CA, Palo Alto", {"United States"}),
    ("Austin, TX", {"United States"}), ("London, UK", {"United Kingdom"}), ("GB, NTH, Peterborough", {"United Kingdom"}),
    ("Berlin; Paris", {"Germany", "France"}), ("Remote", set()), ("Remote - US", {"United States"}),
    ("Join us remotely", set()), ("DE, BE, Berlin", {"Germany"}),
])
def test_countries(place, expected):
    assert match.countries_in(place) == expected


@pytest.mark.parametrize("title,expected", [
    ("Software Engineering Intern", "internship"), ("Internal Tools Engineer", None), ("International Data Lead", None),
    ("Software Engineer, New Grad", "entry"), ("Senior Engineer", None), ("Junior Developer", "entry"),
    ("Werkstudent Softwareentwicklung", "internship"), ("Software Engineer", None), ("Engineering Manager, University Graduate", None),
])
def test_level(title, expected):
    assert match.level(title) == expected


def test_unlabelled_title_uses_stated_years():
    assert match.level("Software Engineer", req("0-1 years of experience with Python")) == "entry"
    assert match.level("Software Engineer", req("5+ years of experience with Python")) is None


def test_eligible_almost_and_stretch():
    assert check(req("Python", "SQL"))["status"] == "eligible"
    almost = check(req("Python", "SQL", "Docker"))
    assert almost["status"] == "almost" and almost["missing"] == ["Docker"]
    assert check(req("Python", "Rust", "Kafka", "Terraform", "Scala"))["status"] == "stretch"


def test_any_one_of_several_languages_is_enough():
    assert check(req("Experience in Java, C++ or Python"))["status"] == "eligible"
    assert check(req("Experience in Java, C++ or Go"))["missing"] == ["Java or C++ or Go"]


def test_preferred_skills_are_not_missing():
    job = check(req("Python", more="<h3>Nice to have</h3><ul><li>Kubernetes</li></ul>"))
    assert job["status"] == "eligible" and job["bonus"] == ["Kubernetes"]
    assert check(req("Python", "Docker is a plus"))["status"] == "eligible"


def test_implied_skills():
    assert check(req("JavaScript"))["status"] == "eligible"


@pytest.mark.parametrize("line,status", [
    ("Graduating in 2026", "blocked"), ("Graduating in 2028", "eligible"),
    ("Graduating between December 2027 and June 2029", "eligible"), ("Expected graduation in 2027 or later", "eligible"),
    ("Must graduate by 2027", "blocked"), ("2025 batch only", "blocked"), ("Python since 2015", "eligible"),
])
def test_graduation_year(line, status):
    assert check(req("Python", line))["status"] == status


def test_one_fitting_graduation_line_is_enough():
    job = check(req("Python", "For students with Winter 2027 graduation dates", "BS graduation: Winter 2027 or Spring 2028"))
    assert job["status"] == "eligible"


def test_degree():
    assert check(req("Python", "Pursuing a PhD in Computer Science"))["status"] == "blocked"
    assert check(req("Python", "Pursuing a BS, MS or PhD"))["status"] == "eligible"
    assert check(req("Python"), title="Research Intern, PhD")["status"] == "blocked"


def test_experience():
    assert check(req("Python", "1+ years of experience"))["status"] == "almost"
    assert check(req("Python", "4+ years of experience"))["status"] == "blocked"


def test_visa_only_matters_abroad():
    text = req("Python") + "<p>We are unable to sponsor visas.</p>"
    assert check(text, location="Austin, TX")["status"] == "blocked"
    assert check(text)["status"] == "eligible"
    abroad = check(req("Python"), location="Berlin")
    assert abroad["status"] == "eligible" and "visa" in abroad["notes"][0]


@pytest.mark.parametrize("line", [
    "To conform to ITAR rules, applicant must be a (i) U.S. citizen or national", "U.S. Person status is required",
    "Must be able to obtain a security clearance", "We do not offer U.S. visa sponsorship"])
def test_citizenship_wording(line):
    assert check(req("Python") + f"<p>{line}</p>", location="Austin, TX")["status"] == "blocked"


def test_equal_opportunity_text_is_not_a_citizenship_rule():
    text = req("Python") + "<p>We hire regardless of race, religion, citizenship or age.</p>"
    assert check(text, location="Austin, TX")["status"] == "eligible"


@pytest.mark.parametrize("title,expected", [("ASIC Engineer Intern", None), ("Data Center Operations Tech Intern", None),
                                            ("Data Engineer Intern", "Data"), ("Hardware Dev Engineer Intern", None),
                                            ("Backend Intern", "Backend")])
def test_category(title, expected):
    assert report.category(title) == expected


def test_no_description_or_profile_is_not_called_eligible():
    assert check("")["status"] == "check"
    assert check(req("Python"), profile=None)["status"] == "check"


def test_go_and_r_need_context():
    assert match.skills_in("Go the extra mile. Our R&D team") == []
    assert match.skills_in("Python, Go, R, and C++") == ["Python", "C++", "Go", "R"]


def test_location_preference():
    job = {"title": "x", "location": "Berlin", "level": "internship"}
    assert match.wanted(job, ME)
    assert not match.wanted(job, ME | {"countries": ["India"]})
    assert match.wanted(job | {"location": "Remote"}, ME | {"countries": ["India"]})


def test_unlocks():
    jobs = [check(req("Python", "Docker")), check(req("SQL", "Docker")), check(req("Python"))]
    assert match.unlocks(jobs) == [("Docker", 2)]


def test_pages_escape_job_text():
    job = check(req("Python"), title="<script>alert(1)</script> Software Intern")
    job |= {"link": "https://x.test/1", "company": "x", "category": "Backend", "new": True}
    company.describe(job, job["text"])
    assert "<script>alert" not in report.full_page([job])
    assert "<script>alert" not in report.email_page([job], [job], 1, [], True)


def test_fast_check_never_hides_a_skill():
    assert all(all(starts) for starts in match.STARTS.values())
    for name, starts in match.STARTS.items():
        for sample in ("React.js", "k8s", "CI / CD", "ci/cd", "REST API", "RESTful", "C++", ".NET", "scikit-learn", "Spring Boot", "node", "power bi"):
            if match.PATTERNS[name].search(sample):
                assert name in match.skills_in(sample)


def test_city_in_the_title():
    job = check(req("Python"), title="Software Engineer Intern - Austin, TX", location="In-Office")
    assert job["countries"] == ["United States"]


def test_a_skill_is_listed_once():
    assert check(req("Python or Docker", "Python or Kafka"))["have"] == ["Python"]


def test_more_countries():
    assert match.countries_in("LU, Luxembourg") == {"Luxembourg"} and match.countries_in("Assen, Drenthe, Nederland") == {"Netherlands"}
    assert match.countries_in("Doha, Qatar ") == {"Qatar"} and match.countries_in("IN, KA, Bengaluru") == {"India"}
    assert len(match.ISO) == len(match.COUNTRIES) and match.ISO["TR"] == "Turkey" and match.ISO["NP"] == "Nepal"


@pytest.mark.parametrize("place,expected", [
    ("DE - Wilmington", set()), ("CA, San Francisco", {"United States"}), ("IN - Indianapolis", set()), ("CA, US", {"United States"}),
    ("CA, ON, Toronto", {"Canada"}), ("IN", {"India"}), ("IN - Pune", {"India"}), ("SG, Central", {"Singapore"}), ("DE, Dresden", {"Germany"}), ("CA-Quebec-Remote", {"Canada"})])
def test_state_codes_are_not_countries(place, expected):
    assert match.countries_in(place) == expected


@pytest.mark.parametrize("line,years", [
    ("At least two years of experience", 2), ("Three (3) or more years of experience", 3), ("One to two years of experience", 1),
    ("2 or more years of experience", 2), ("Experience with one of Python or Java", None), ("2+ years of experience", 2)])
def test_years_in_words(line, years):
    assert match.years_needed("Requirements\n" + line) == years


@pytest.mark.parametrize("title,tech", [
    ("Software Engineer Intern, Finance Platform", True), ("Software Engineer, Marketing Tech", True), ("Embedded Software Engineer Intern, Radar", True),
    ("Technical Recruiter, Software Engineers", False), ("Sales Engineer", False), ("Finance Intern", False), ("Software Engineer, Data Annotation", False)])
def test_software_jobs_in_other_fields(title, tech):
    assert bool(report.category(title)) == tech
