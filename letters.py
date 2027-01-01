"""Short drafts to copy: a cover letter and a follow-up. They use only what the resume and profile say."""
import re

import resume

DEGREE = {"bachelor": "bachelor’s", "master": "master’s", "phd": "PhD"}


def listed(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def best_point(profile, job):
    """The resume's bullet point that fits this job best, or nothing."""
    wanted = resume.job_skills(job)
    points = [l["text"] for s in resume.parse(profile["resume"])["sections"]
              if re.search("project|experience|employment|intern", s["title"], re.I) for l in s["lines"] if l["bullet"]]
    best = max(points, key=lambda p: resume.relevance(p, wanted), default="")
    return best if best and resume.relevance(best, wanted) else ""


def sign_off(profile):
    return "\n".join(x for x in ("Kind regards,", profile.get("name"), profile.get("email"), profile.get("phone"), profile.get("linkedin")) if x)


def cover(profile, job):
    employer = job.get("employer") or job["company"]
    skills = list(dict.fromkeys(s for group in job["have"] for s in group.split(" / ")))[:5]
    year = profile.get("grad_year")
    intro = f"I would like to apply for the {job['title']} role."
    if year:
        intro += f" My {DEGREE.get(profile.get('degree'), 'bachelor’s')} graduation year is {year}."
    if skills:
        intro += f" The posting asks for {listed(skills)}, which I have worked with."
    point = best_point(profile, job)
    example = f"One example from my resume: {point.rstrip('.')}." if point else "[Describe one project that fits this job, in two sentences.]"
    return "\n\n".join([f"Dear {employer} hiring team,", intro, example,
                        f"[One sentence: why {employer}? Name a product or a piece of work of theirs that you like.]",
                        "I would be glad to talk about how I can help. Thank you for your time.", sign_off(profile)])


def follow_up(profile, job, tracked):
    when = f" on {tracked['applied']}" if tracked.get("applied") else ""
    return "\n\n".join([f"Subject: Following up on my {job['title']} application", "Hello,",
                        f"I applied for the {job['title']} role{when} and am still very interested. Could you tell me whether there is any news, "
                        "or whether I can send anything else that would help?", "Thank you for your time.", sign_off(profile)])
