"""The PDF attached to the daily email: pie charts, skills and the best matches."""
import html
import io
import unicodedata
from collections import Counter
from datetime import date

from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import match
import report

INK, SOFT, LINE = HexColor("#191919"), HexColor("#666666"), HexColor("#e7e7e7")
SLICES = list(report.CHART.values())
WIDTH = A4[0] - 92  # the page frame has 6 points of padding on each side
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=11, textColor=SOFT)
HEAD = ParagraphStyle("head", parent=BODY, fontName="Helvetica-Bold", fontSize=13, leading=17, spaceBefore=12, spaceAfter=6)


def latin(text):
    """The built-in PDF fonts only have Western European letters."""
    out = ""
    for c in str(text).replace("₹", "Rs "):
        for option in (c, unicodedata.normalize("NFKD", c)):
            kept = option.encode("cp1252", "ignore").decode("cp1252")
            if kept:
                break
        out += kept
    return " ".join(out.split())


def pie(title, rows):
    """rows: [(name, count, colour)], at most six. The legend carries names and numbers, so colour is never the only clue."""
    width, height = WIDTH / 2 - 8, 168
    d, total = Drawing(width, height), sum(n for _, n, _ in rows)
    d.add(Rect(0, 0, width, height, rx=10, ry=10, fillColor=white, strokeColor=LINE))
    d.add(String(12, height - 20, title, fontName="Helvetica-Bold", fontSize=10.5, fillColor=INK))
    p = Pie()
    p.x, p.y, p.width, p.height = 10, 30, 96, 96
    p.data, p.labels, p.startAngle = [n for _, n, _ in rows], None, 90
    p.slices.strokeColor, p.slices.strokeWidth = white, 2
    for i, (_, _, colour) in enumerate(rows):
        p.slices[i].fillColor = HexColor(colour)
    d.add(p)
    texts = [f"{name}  {n} ({round(100 * n / total)}%)" for name, n, _ in rows]
    size = min(8.4, 8.4 * (width - 136) / max(stringWidth(t, "Helvetica", 8.4) for t in texts))  # long names must stay in the box
    for i, (text, (_, _, colour)) in enumerate(zip(texts, rows)):
        y = 112 - 18 * i
        d.add(Rect(114, y, 8, 8, rx=2, ry=2, fillColor=HexColor(colour), strokeColor=None))
        d.add(String(126, y + 0.5, text, fontName="Helvetica", fontSize=size, fillColor=INK))
    return d


def skill_bars(rows, described):
    d = Drawing(WIDTH, 20 * len(rows))
    room = WIDTH - 190
    for i, (name, n) in enumerate(rows):
        y = 20 * (len(rows) - i) - 15
        d.add(String(0, y + 1, latin(name), fontName="Helvetica", fontSize=9, fillColor=INK))
        d.add(Rect(150, y, max(2, room * n / described), 9, rx=3, ry=3, fillColor=HexColor(SLICES[0]), strokeColor=None))
        d.add(String(156 + max(2, room * n / described), y + 1, str(n), fontName="Helvetica-Bold", fontSize=9, fillColor=INK))
    return d


def role_rows(early):
    roles = Counter(j["category"] for j in early).most_common()
    rows = roles[:4] + ([("Other roles", sum(n for _, n in roles[4:]))] if len(roles) > 4 else [])
    return [(name, n, SLICES[i]) for i, (name, n) in enumerate(rows)]


def make(early, shown, feeds, has_profile):
    """early: every open job. shown: the best ones, listed with links. Returns the PDF's bytes."""
    count = Counter(j["status"] for j in early)
    numbers = ([(count["eligible"], "you fit"), (count["almost"], "almost fit")] if has_profile else []) + [(len(early), "open jobs"), (feeds, "feeds checked")]
    big = ParagraphStyle("big", parent=BODY, fontName="Helvetica-Bold", fontSize=22, leading=27, textColor=white, alignment=1)
    under = ParagraphStyle("under", parent=SMALL, textColor=HexColor("#e0e7ff"), alignment=1)
    title = Paragraph(f'<font size="18"><b>Your job report</b></font><br/><font size="9" color="#e0e7ff">{date.today():%d %B %Y}</font>',
                      ParagraphStyle("title", parent=BODY, textColor=white, leading=21))
    header = Table([[title] + [""] * (len(numbers) - 1), [Paragraph(str(n), big) for n, _ in numbers], [Paragraph(t, under) for _, t in numbers]],
                   colWidths=[WIDTH / len(numbers)] * len(numbers))
    header.setStyle(TableStyle([("SPAN", (0, 0), (-1, 0)), ("BACKGROUND", (0, 0), (-1, -1), HexColor("#4338ca")), ("ROUNDEDCORNERS", [12] * 4),
                                ("TOPPADDING", (0, 0), (-1, 0), 14), ("LEFTPADDING", (0, 0), (-1, 0), 16), ("BOTTOMPADDING", (0, -1), (-1, -1), 14)]))
    story = [header, Spacer(1, 14)]
    if early:
        pies = [pie("How the jobs match you", [(match.LABELS[s], count[s], c) for s, c in report.CHART.items() if count[s]])] if has_profile else []
        pies.append(pie("Kinds of work", role_rows(early)))
        story.append(Table([pies], colWidths=[WIDTH / 2] * len(pies), hAlign="LEFT", style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    skills, described = report.top_skills(early)
    if skills:
        story.append(KeepTogether([Paragraph("Skills these jobs ask for", HEAD), skill_bars(skills, described),
                                   Paragraph(f"Number of jobs, out of {described} with a description.", SMALL)]))
    unlocks = match.unlocks(early) if has_profile else []
    if unlocks:
        story.append(KeepTogether([Paragraph("Learn one skill, become eligible for more", HEAD)] + [
            Paragraph(f"<b>{html.escape(latin(s))}</b>: {n} more job{'s' * (n > 1)}"
                      + (f' · <a href="{match.LEARN[s]}" color="#1b64be">free guide</a>' if s in match.LEARN else ""), BODY) for s, n in unlocks]))
    if shown:
        def cell(text, limit=80):
            return html.escape(latin(text)[:limit])
        rows = [[Paragraph(f"<b>{t}</b>", SMALL) for t in ("Job", "Where", "Match", "To learn")]]
        for j in shown:
            rows.append([Paragraph(f'<a href="{html.escape(j["link"])}" color="#1b64be"><b>{cell(j["title"])}</b></a><br/>{cell(j["employer"])}', BODY),
                         Paragraph(cell(j["location"], 60), SMALL), Paragraph(match.LABELS[j["status"]], SMALL),
                         Paragraph(cell(", ".join(j["missing"]) or "-"), SMALL)])
        table = Table(rows, colWidths=[WIDTH * x for x in (0.45, 0.22, 0.14, 0.19)], repeatRows=1)
        table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story += [Paragraph("Best matches" + ("" if has_profile else " (add your profile to rank them)"), HEAD), table]
    story += [Spacer(1, 10), Paragraph("Matching is automatic and can be wrong. Read the posting before you apply.", SMALL)]

    def page_number(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SOFT)
        canvas.drawRightString(A4[0] - 40, 22, f"Page {doc.page}")
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=40, rightMargin=40, topMargin=36, bottomMargin=40, title="Job report").build(
        story, onFirstPage=page_number, onLaterPages=page_number)
    return out.getvalue()
