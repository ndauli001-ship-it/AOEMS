import base64, io, os
from datetime import timedelta
from typing import Literal
from xml.sax.saxutils import escape
from fastapi import APIRouter, Depends, HTTPException, Response
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from reportlab.lib.utils import ImageReader
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import CondPageBreak, Image, Paragraph, SimpleDocTemplate, Spacer, Table
from sqlalchemy import select
from .academic import names, row, scoped
from pydantic import BaseModel, Field
from .ca import AssessmentIn, create, listing, offering
from .db import *
from .exams import AUTO, arrange, points
from .institution import institution
from .deps import admin, db, log, ready
from .results import view

router = APIRouter(prefix="/api/reports")
local = lambda t: (t + timedelta(hours=3)).strftime("%d/%m/%Y %H:%M")  # East Africa Time

def download(data, name, kind):
    return Response(data, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{name}"'})

def excel(name, header, rows, title="", info=None):
    book = Workbook(); ws = book.active; width = len(header)
    edge = Border(*[Side(style="thin", color="C3CAE8")] * 4)
    heads = [h for h in ((info or {}).get("name"), title or name.rsplit(".", 1)[0].replace("-", " ").title(), f"Generated {local(now())} EAT") if h]
    for i, text in enumerate(heads, 1):
        ws.append([text]); ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=width)
        c = ws.cell(i, 1); c.alignment = Alignment(horizontal="center", vertical="center")
        c.font = Font(bold=i < len(heads), size=16 if i == 1 else 12, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0B1340" if i == 1 else "3730A3")
        ws.row_dimensions[i].height = 24
    start = len(heads) + 2
    ws.append([])
    for n, values in enumerate([header, *rows]):
        ws.append(list(values))
        for c in ws[ws.max_row]:
            if isinstance(c.value, str):
                c.data_type = "s"  # never run text as a formula
            c.border = edge
            c.alignment = Alignment(horizontal="center" if n == 0 or not isinstance(c.value, str) else "justify", vertical="center", wrap_text=True)
            c.fill = PatternFill("solid", fgColor="3730A3" if n == 0 else "F1F3FC" if n % 2 == 0 else "FFFFFF")
            if n == 0:
                c.font = Font(bold=True, color="FFFFFF")
    for i, label in enumerate(header):
        longest = max([len(str(label)), *[len(str(r[i])) for r in rows]])
        ws.column_dimensions[get_column_letter(i + 1)].width = min(45, max(14, longest + 4))
    ws.freeze_panes = ws.cell(start + 1, 2)
    ws.print_title_rows = f"{start}:{start}"
    ws.page_setup.orientation = "landscape"; ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.page_setup.fitToHeight = 0
    out = io.BytesIO(); book.save(out)
    return download(out.getvalue(), name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

NAVY, INDIGO, SKY, PALE, LINE = (colors.HexColor(c) for c in ("#0B1340", "#3730A3", "#38BDF8", "#F1F3FC", "#C3CAE8"))

def styles():
    st = getSampleStyleSheet()
    st["Normal"].alignment = TA_JUSTIFY; st["Normal"].leading = 15
    st["Heading2"].textColor = INDIGO; st["Heading2"].alignment = 1
    return st

def build(info, story, name):
    out = io.BytesIO()
    def page(c, d):
        w, h = A4
        c.setFillColor(NAVY); c.rect(0, h - 82, w, 82, fill=1, stroke=0)
        c.setFillColor(SKY); c.rect(0, h - 87, w, 5, fill=1, stroke=0)
        if info.get("logo"):
            try:
                c.drawImage(ImageReader(io.BytesIO(base64.b64decode(info["logo"].split(",", 1)[1]))), 45, h - 70, 56, 56, preserveAspectRatio=True, mask="auto")
            except Exception:
                pass
        c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 16)
        c.drawCentredString(w / 2, h - 36, (info.get("name") or "University name not set").upper()[:55])
        c.setFont("Helvetica", 9)
        c.drawCentredString(w / 2, h - 52, " | ".join(filter(None, (info.get(k) for k in ("address", "phone")))))
        c.drawCentredString(w / 2, h - 65, " | ".join(filter(None, (info.get(k) for k in ("email", "website")))))
        c.setStrokeColor(LINE); c.line(45, 40, w - 45, 40)
        c.setFillColor(colors.grey); c.setFont("Helvetica", 8)
        c.drawString(45, 27, f"Generated {local(now())} EAT by AOEMS")
        c.drawRightString(w - 45, 27, f"Page {d.page}")
    SimpleDocTemplate(out, pagesize=A4, leftMargin=45, rightMargin=45, topMargin=105, bottomMargin=55, title=name).build(story, onFirstPage=page, onLaterPages=page)
    return download(out.getvalue(), name, "application/pdf")

def grid(header, rows, widths):
    st = styles()
    cell = ParagraphStyle("c", parent=st["Normal"], fontSize=9, leading=12, alignment=0)
    head = ParagraphStyle("h", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)
    return Table([[Paragraph(escape(str(v)), head) for v in header]] + [[Paragraph(escape(str(v)), cell) for v in r] for r in rows], colWidths=widths, repeatRows=1,
                 style=[("BACKGROUND", (0, 0), (-1, 0), INDIGO), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]), ("GRID", (0, 0), (-1, -1), 0.5, LINE),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)])

def signatures():
    return [Spacer(1, 40), Table([["____________________", "____________________", "____________________"], ["Lecturer", "Head of Department", "Date"]],
                                 colWidths=[168] * 3, style=[("ALIGN", (0, 0), (-1, -1), "CENTER"), ("FONTSIZE", (0, 0), (-1, -1), 9)])]

def pdf(info, title, status, header, rows):
    st = styles()
    story = [Paragraph(escape(title), st["Heading2"]), Paragraph(f"This report lists the results of {len(rows)} student(s). Current status: <b>{escape(status)}</b>.", st["Normal"]),
             Spacer(1, 12), grid(header, rows, [217, 72, 72, 72, 72]), *signatures()]
    return build(info, story, "results.pdf")

@router.get("/results/{oid}")
def results(oid: int, format: Literal["pdf", "xlsx"] = "pdf", u=Depends(ready), s=Depends(db)):
    data = view(oid, u, s)  # applies the same visibility rules as the screen
    if not data["rows"]:
        raise HTTPException(404, "No results are available to you yet")
    o = s.get(Offering, oid); c = s.get(Course, o.course_id)
    header = ["Student", "CA", "UE", "Total", "Grade"]
    rows = [[r["name"], r["ca"], r["ue"], r["total"], r["grade"]] for r in data["rows"]]
    log(s, u.id, "report", f"results:{oid} {format}"); s.commit()
    if format == "xlsx":
        return excel("results.xlsx", header, rows, f"{c.code} {c.name}: results", institution(s))
    return pdf(institution(s), f"{c.code} {c.name}, {o.academic_year} semester {o.semester}", data["status"], header, rows)

@router.get("/ca/{oid}")
def ca(oid: int, u=Depends(ready), s=Depends(db)):
    if u.role == "student":
        raise HTTPException(403, "Not allowed")
    data = listing(oid, u, s)
    header = ["Student", *[f"{a['title']} ({a['max_marks']:g})" for a in data["items"]], "Total"]
    rows = []
    for p in data["students"]:
        got = [next((m["score"] for m in a["marks"] if m["student_id"] == p["id"]), None) for a in data["items"]]
        rows.append([p["name"], *["Missing" if g is None else g for g in got], sum(g or 0 for g in got)])
    log(s, u.id, "report", f"ca:{oid}"); s.commit()
    return excel("ca.xlsx", header, rows)

@router.get("/audit")
def audit(u=Depends(admin), s=Depends(db)):
    q = select(Audit, User.name).outerjoin(User, User.id == Audit.user_id).order_by(Audit.id.desc()).limit(10000)
    rows = [[local(a.at), name or "Unknown", a.action, a.record] for a, name in s.execute(q)]
    return excel("audit.xlsx", ["Time (EAT)", "User", "Action", "Record"], rows)

def lettered(q, value):
    return f"{chr(65 + q['options'].index(value))}. {value}" if value in q["options"] else value

def marked(eid, u, s):  # a student's own paper, only after release
    e = s.get(Exam, eid)
    a = s.scalar(select(Attempt).where(Attempt.exam_id == eid, Attempt.student_id == u.id))
    if u.role != "student" or not e or not e.released or not a:
        raise HTTPException(403, "This marked paper is not available to you")
    w = s.get(WrittenMarks, a.id)
    items = []
    for q in arrange(e.questions, a.id):
        key, auto = str(q["id"]), q["kind"] in AUTO
        got = points(type(e)(questions=[q]), a.answers) if auto else (w.marks.get(key) if w else None)
        verdict = "Not marked" if got is None else "Correct" if got >= q["marks"] else "Partly correct" if got > 0 else "Missed"
        items.append({"section": q.get("section", "A"), "verdict": verdict, "id": q["id"], "text": q["text"], "options": q["options"], "max": q["marks"], "got": got,
                      "answer": a.answers.get(key, ""), "correct": "" if q["answer"] == "-" else q["answer"]})
    return {"title": e.title, "name": u.name, "score": a.score, "total": sum(q["marks"] for q in e.questions), "items": items}

@router.get("/paper/{eid}")
def paper(eid: int, u=Depends(ready), s=Depends(db)):
    return marked(eid, u, s)

@router.get("/paper/{eid}/pdf")
def paper_pdf(eid: int, u=Depends(ready), s=Depends(db)):
    d, st = marked(eid, u, s), styles()
    body = st["Normal"]
    red = ParagraphStyle("c", parent=body, textColor=colors.red, fontName="Helvetica-Oblique")
    head = ParagraphStyle("h", parent=body, textColor=colors.white, fontName="Helvetica-Bold", alignment=0)
    big = ParagraphStyle("b", parent=st["Title"], textColor=colors.HexColor("#C00000"), fontSize=24, leading=28)
    text = lambda x: escape(x).replace("\n", "<br/>")
    top = Table([[[Paragraph(f"<b>Student:</b> {text(d['name'])}", body), Paragraph(f"<b>Examination:</b> {text(d['title'])}", body)],
                  Paragraph(f"{d['score']:g} / {d['total']:g}", big)]], colWidths=[350, 155],
                style=[("BOX", (0, 0), (-1, -1), 1, INDIGO), ("BACKGROUND", (0, 0), (-1, -1), PALE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")])
    story = [Paragraph("Marked examination paper", st["Heading2"]), top]
    shade = {"Correct": "#047857", "Partly correct": "#B45309", "Missed": "#B91C1C"}
    for n, q in enumerate(d["items"], 1):
        got = "-" if q["got"] is None else f"{q['got']:g}"
        bar = Table([[Paragraph(f"Section {q['section']}, question {n}: {q['verdict']}", head), Paragraph(f"{got} of {q['max']:g} marks", head)]], colWidths=[380, 125],
                    style=[("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(shade.get(q["verdict"], "#475569")))])
        story += [Spacer(1, 16), CondPageBreak(110), bar, Spacer(1, 6), Paragraph(text(q["text"]), body)]
        story += [Paragraph(f"<b>{chr(65 + i)}.</b> {text(o)}", body) for i, o in enumerate(q["options"])]
        story.append(Paragraph("<b>Your answer:</b> " + text(lettered(q, q["answer"]) or "No answer"), body))
        if q["correct"]:
            story.append(Paragraph("Correct answer: " + text(lettered(q, q["correct"])), red))
    log(s, u.id, "report", f"paper:{eid}"); s.commit()
    return build(institution(s), story, "marked-paper.pdf")

@router.get("/department")
def department(u=Depends(ready), s=Depends(db)):
    if u.role not in ("hod", "admin"):
        raise HTTPException(403, "Not allowed")
    rows = []
    for o, c in s.execute(scoped(s, u)):
        sheet = s.get(ResultSheet, o.id)
        marks = [r["total"] for r in sheet.rows if r["grade"] != "Incomplete"] if sheet else []
        rows.append([s.get(Department, c.department_id).name, c.code, c.name, o.academic_year, o.semester,
                     ", ".join(names(s, Allocation, "lecturer_id", o.id)), len(names(s, Enrolment, "student_id", o.id)),
                     sheet.status if sheet else "not submitted", round(sum(marks) / len(marks), 1) if marks else "",
                     round(100 * sum(m >= 40 for m in marks) / len(marks)) if marks else ""])
    log(s, u.id, "report", "department"); s.commit()
    return excel("department.xlsx", ["Department", "Code", "Course", "Year", "Semester", "Lecturers", "Students", "Results", "Average", "Pass %"], rows)

def regs(s):
    return dict(s.execute(select(Profile.user_id, Profile.reg_no)).all())

def sheet_file(s, info, title, header, rows, format, name):
    if format == "xlsx":
        return excel(name + ".xlsx", header, rows, title, info)
    share = 265 / max(1, len(header) - 2)
    story = [Paragraph(escape(title), styles()["Heading2"]), Spacer(1, 8), grid(header, rows, [140, 100] + [share] * (len(header) - 2)), *signatures()]
    return build(info, story, name + ".pdf")

@router.get("/class/{eid}")
def class_report(eid: int, format: Literal["pdf", "xlsx"] = "pdf", u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, eid)
    if not e or u.role == "student":
        raise HTTPException(403, "Not allowed")
    offering(s, u, e.offering_id)
    c, total, reg = s.get(Course, s.get(Offering, e.offering_id).course_id), sum(q["marks"] for q in e.questions), regs(s)
    q = select(User).join(Enrolment, Enrolment.student_id == User.id).where(Enrolment.offering_id == e.offering_id).order_by(User.name)
    rows = []
    for x in s.scalars(q):
        a = s.scalar(select(Attempt).where(Attempt.exam_id == eid, Attempt.student_id == x.id))
        mark = "Did not sit" if not a else "Not marked" if a.score is None else f"{a.score:g}"
        rows.append([x.name, reg.get(x.id, ""), mark, total])
    log(s, u.id, "report", f"class:{eid}"); s.commit()
    return sheet_file(s, institution(s), f"{c.code} {c.name}: {e.title} class results", ["Name", "Reg No", "Marks", "Out of"], rows, format, "class-results")

def ca_table(oid, u, s):
    if u.role == "student":
        raise HTTPException(403, "Not allowed")
    data, reg = listing(oid, u, s), regs(s)
    header = ["Name", "Reg No", *[f"{a['title']} ({a['max_marks']:g})" for a in data["items"]], "Total CA"]
    rows = []
    for p in data["students"]:
        got = [next((m["score"] for m in a["marks"] if m["student_id"] == p["id"]), None) for a in data["items"]]
        rows.append([p["name"], reg.get(p["id"], ""), *["-" if g is None else g for g in got], sum(g or 0 for g in got)])
    return header, rows

@router.get("/ca-sheet/{oid}")
def ca_sheet(oid: int, format: Literal["json", "pdf", "xlsx"] = "json", u=Depends(ready), s=Depends(db)):
    header, rows = ca_table(oid, u, s)
    if format == "json":
        return {"header": header, "rows": rows}
    o = s.get(Offering, oid); c = s.get(Course, o.course_id)
    log(s, u.id, "report", f"ca-sheet:{oid}"); s.commit()
    return sheet_file(s, institution(s), f"{c.code} {c.name}: CA marks {o.academic_year}", header, rows, format, "ca-marks")

class Weight(BaseModel):
    max_marks: float = Field(gt=0, le=100)

@router.post("/class/{eid}/to-ca")
def to_ca(eid: int, d: Weight, u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, eid)
    if not e or u.role != "lecturer":
        raise HTTPException(403, "Not allowed")
    offering(s, u, e.offering_id)
    if s.scalar(select(PlanItem.id).where(PlanItem.exam_id == eid)):
        raise HTTPException(409, "This examination is linked to the CA plan: its marks enter CA when you release the results")
    attempts = list(s.scalars(select(Attempt).where(Attempt.exam_id == eid)))
    if now() < e.ends or not attempts or any(a.score is None for a in attempts):
        raise HTTPException(409, "Wait until the examination ends and every paper is marked")
    if s.scalar(select(Assessment.id).where(Assessment.offering_id == e.offering_id, Assessment.title == e.title)):
        raise HTTPException(409, "An assessment with this title is already in CA")
    made = create(e.offering_id, AssessmentIn(kind="Test", title=e.title, max_marks=d.max_marks, deadline=now() + timedelta(hours=3)), u, s)
    total = sum(q["marks"] for q in e.questions)
    for a in attempts:
        s.merge(Mark(assessment_id=made["id"], student_id=a.student_id, score=round(a.score / total * d.max_marks, 1)))
    log(s, u.id, "exam_to_ca", f"exam:{eid} assessment:{made['id']}"); s.commit()
    return {}
