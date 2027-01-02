# JOB-FINDER

Finds internships and entry-level tech jobs worldwide, shows which ones you are eligible for or almost eligible for, and
makes a version of your resume for each job you choose. A daily email lists the new matches.

## Use it on your computer

Double-click `start.bat` (Windows), or:

```
python -m pip install -r requirements.txt -r requirements-app.txt
python app.py
```

It opens http://127.0.0.1:5000.

1. **Upload your resume** and check the details and skills it found.
2. **Browse matches.** Each job shows what you have, what is missing, what blocks you (degree, graduation year, visa) and suggestions.
3. **Choose "Yes, make my resume for this job".** You get a DOCX you can edit.
4. **Apply.** "Prepare my application" opens the form in Edge or Chrome, attaches the resume and fills in what your profile answers.
   The job's page lists every answer and what is still open. On Greenhouse, Lever and Ashby forms, **Send my application** then
   presses Submit once, only if the form still has the answers you were shown, and marks the job as Applied when the site confirms it.
   Agreements, personal questions and CAPTCHAs are always yours. Save common answers (city, start date, expected pay) under **My profile**.

5. **Track it.** Set the stage, next date and notes on the job's page. **Applications** shows everything, with reminders for dates in the
   next week and for applications with no news after 10 days.

The profile page also checks your resume for common gaps, each job has a cover letter and follow-up draft, **Applications** can export your dates
to a calendar, and **PDF report** on the matches page shows your search as pie charts.

**Add a job** takes a posting you copied from LinkedIn, Internshala, Unstop or anywhere else and gives the same match and resume.

### Better resumes with Claude (optional)

Without it, your own resume is reordered so the most relevant skills and points come first. With it, Claude rewrites the
wording too. A draft that mentions a skill or number you never gave is rejected. It costs money per resume.

```
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

## Daily email

GitHub Actions runs `jobs.py` at 7 PM IST. Repository secrets (Settings → Secrets and variables → Actions):

| Secret | Value |
|---|---|
| `EMAIL_ADDRESS`, `EMAIL_APP_PASSWORD` | Gmail address and app password |
| `PROFILE_JSON` | Copy it from the bottom of **My profile** in the app. It has no name, contact details or resume text |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Optional. A free key from https://developer.adzuna.com adds jobs from many Indian job sites |

Each email shows at most 17 jobs: the best matches that were not in an earlier email. The rest wait for the next day, and the attachments
are `job_report.pdf` (pie charts, skills, best matches) and `all_jobs.html` (every job). Postings that are already closed are left out.

Without `PROFILE_JSON` the email still arrives, but nothing is matched to you. **View and apply** in the
email opens the posting on any device. **Tailor my resume**, in the email or on the website, opens the app on your computer, so start it first.

To preview the email without sending it, run `python jobs.py` with no email variables and open `preview.html` (its button opens the website) and `report.pdf`.

### The website

The button at the top of the email opens a website with every job in full detail: a globe of where they are, an overview of how well each one fits, search, over 20 filters, light and dark mode, the
whole posting, and Save / I applied / Hide. It works on a phone, with the laptop off. Switch it on once: **Settings → Pages → Build and
deployment → Source: GitHub Actions**. Until then the email arrives without the button.

It is rebuilt with every daily email, and by the **Update website** workflow after every code change that passes the tests. Run that one by hand to refresh the jobs
without an email. The address stays the same, so after opening it once from the email you can bookmark it.

The page is public but encrypted, and the key is only in the email's link, so do not forward the email. The key is made from
`EMAIL_APP_PASSWORD`; changing that password changes the link. Saved and applied marks stay in that browser and are not shared with the app.
Tailoring a resume and filling in forms still happen on the laptop, because your resume never leaves it. Run `start.bat` once: it also registers
`jobradar:` links for your Windows account, so **Tailor my resume** on the website can start the app by itself from then on.

## Privacy

This repository is public. Your resume, profile and tailored resumes are saved in `data/`, which Git ignores. Never commit that folder.

## Files

| File | Purpose |
|---|---|
| `app.py`, `templates/` | The local app |
| `jobs.py` | Fetches the feeds and sends the email |
| `match.py` | Skills, countries and eligibility rules |
| `company.py` | Company types (edit the lists here), pay and warnings about unpaid work or fees |
| `resume.py` | Reads resumes and tailors them |
| `autofill.py` | Fills in application forms and sends them after you approve |
| `letters.py` | Cover letter and follow-up drafts |
| `report.py`, `pdf_report.py` | The email, the filter page and the PDF |
| `website.py`, `templates/site.html` | The encrypted website |
| `find_companies.py` | Tests candidate feeds and rewrites `companies.txt` |
| `tests/` | `python -m pip install -r requirements-dev.txt`, then `python -m pytest` |

## Limits

- Matching reads words in the posting, so it can be wrong. Read the posting before you apply.
- Only the feeds in `companies.txt` are checked. LinkedIn and Internshala do not allow automated
  reading, and Unstop blocks it, so they get search links and **Add a job** instead. Google, Microsoft, Meta and Apple are not covered.
- Sending works on Greenhouse, Lever and Ashby forms. Workday, Amazon and others need a sign-in, so you finish those yourself.
