import pytest

import company


def about(name, source, text=""):
    return company.describe({"company": name, "source": source}, text)


@pytest.mark.parametrize("name,source,tier,shown", [
    ("nvidia", "workday", "top", "NVIDIA"), ("db", "workday-india", "known", "Deutsche Bank"), ("doordashusa", "greenhouse", "top", "DoorDash"),
    ("razorpaysoftwareprivatelimited", "greenhouse", "top", "Razorpay"), ("Tiny AI", "yc", "startup", "Tiny AI"),
    ("lyzr", "ashby", "own", "Lyzr"), ("Internshiphub", "himalayas", "unknown", "Internshiphub"), ("Googly Labs", "himalayas", "unknown", "Googly Labs"),
])
def test_company_type(name, source, tier, shown):
    job = about(name, source)
    assert (job["tier"], job["employer"]) == (tier, shown)


def test_famous_name_on_a_job_board_gets_a_warning():
    assert "own careers page" in about("Google", "himalayas")["warnings"][0]
    assert about("amazon", "amazon")["warnings"] == []


@pytest.mark.parametrize("args,shown", [
    ((10000, 25000, "INR", "monthly"), "₹10,000 – ₹25,000 a month"), ((600000, 1000000, "INR", "annual"), "₹6 lakh – ₹10 lakh a year"),
    ((400, 400, "EUR", "monthly"), "€400 a month"), ((None, None, None, "annual"), ""),
])
def test_amount(args, shown):
    assert company.amount(*args) == shown


@pytest.mark.parametrize("text,pay", [
    ("Pay Range\n$54 — $60 USD", "$54 — $60 an hour"), ("$150,000 — $160,000 USD", "$150,000 — $160,000 a year"), ("Annual pay\n$74 — $74 USD", "$74 an hour"),
    ("This is an hourly position with a pay rate of $60 per hour.", "$60 an hour"), ("Stipend: ₹15,000 per month", "₹15,000 a month"),
    ("CTC: 6 - 10 LPA", "6 - 10 LPA"), ("Interns get a $500 housing stipend", ""), ("We raised $11M in funding", ""),
    ("We process $1 trillion a year", ""), ("Salary: competitive", ""), ("Trusted by 5 LAKH students", ""), ("Package up to 8 lakh per annum", "8 lakh per annum"),
])
def test_pay_in_text(text, pay):
    assert company.pay_in(text) == pay


@pytest.mark.parametrize("text", ["3 months full-time internship without stipend", "Opportunity for a paid internship after 3 months",
                                  "internship with no monthly stipend", "stipend w.e.f. the completion of 3 months"])
def test_unpaid_at_first(text):
    assert about("x", "himalayas", text)["warnings"]


def test_unpaid_and_fee_warnings():
    assert about("x", "himalayas", "This is an unpaid internship.")["warnings"] == ["Unpaid, or unpaid at first, according to the posting"]
    assert about("x", "himalayas", "20 days of unpaid leave")["warnings"] == []
    assert "fee" in about("x", "himalayas", "A refundable security deposit of Rs 2000 applies")["warnings"][0]
    assert about("x", "himalayas", "We never charge a registration fee")["warnings"] == []


def test_offers_is_not_rupees():
    assert company.pay_in("SpaceX offers 10 or more paid holidays per year.") == ""
    assert company.pay_in("Stipend: Rs 10,000 per month") == "Rs 10,000 a month"
