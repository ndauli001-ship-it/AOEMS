from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .ca import ca_limit, offering
from .db import *
from .flow import notify
from .deps import db, log, ready
from .exams import AUTO, expire, lecturer, points

router = APIRouter(prefix="/api")
# Placeholder scale: verify against the university's approved grading policy.
GRADES = ((70, "A"), (60, "B+"), (50, "B"), (40, "C"), (35, "D"), (0, "E"))

class Marking(BaseModel):
    marks: dict[str, float]

class Submit(BaseModel):
    exam_id: int

class Decision(BaseModel):
    action: Literal["approve", "return"]
    comment: str = Field("", max_length=1000)

@router.get("/exams/{eid}/marking")
def to_mark(eid: int, u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, eid)
    if not e: raise HTTPException(404, "Not found")
    lecturer(s, u, e.offering_id)
    rows = [expire(s, a) for a in s.scalars(select(Attempt).where(Attempt.exam_id == eid))]
    written = [q for q in e.questions if q["kind"] not in AUTO]
    return [{"id": a.id, "name": s.get(User, a.student_id).name, "score": a.score,
             "items": [{"id": q["id"], "text": q["text"], "max": q["marks"], "answer": a.answers.get(str(q["id"]), "")} for q in written]}
            for a in rows if a.submitted_at and written]

@router.put("/attempts/{aid}/marking")
def mark_written(aid: int, d: Marking, u=Depends(ready), s=Depends(db)):
    a = s.get(Attempt, aid)
    if not a or not a.submitted_at: raise HTTPException(404, "Not found")
    e = s.get(Exam, a.exam_id)
    lecturer(s, u, e.offering_id)
    if e.released: raise HTTPException(409, "Results are already released")
    sign = s.get(SignOff, e.id)
    if sign and sign.status != "returned": raise HTTPException(409, "These marks are with the HOD")
    written = {str(q["id"]): q["marks"] for q in e.questions if q["kind"] not in AUTO}
    if set(d.marks) != set(written) or any(not 0 <= v <= written[k] for k, v in d.marks.items()):
        raise HTTPException(422, "Give every written answer a mark within its maximum")
    total = points(e, a.answers) + sum(d.marks.values())
    log(s, u.id, "written_marked", f"attempt:{aid} {a.score}->{total}")
    a.score = total
    s.merge(WrittenMarks(attempt_id=aid, marks=d.marks)); s.commit()
    return {}

def build(s, o, exam):
    limit = ca_limit(s, o)
    items = list(s.scalars(select(Assessment).where(Assessment.offering_id == o.id)))
    if not limit or not items or sum(a.max_marks for a in items) > limit or not all(a.released for a in items):
        raise HTTPException(422, f"Add at least one CA assessment (up to {limit} marks) and release them all")
    given = sum(a.max_marks for a in items)  # fewer than the CA maximum is scaled up to it
    ue_max, total_exam = 100 - limit, sum(q["marks"] for q in exam.questions)
    q = select(User).join(Enrolment, Enrolment.student_id == User.id).where(Enrolment.offering_id == o.id)
    rows, missing = [], []
    for x in s.scalars(q.order_by(User.name)):
        marks = [s.get(Mark, (a.id, x.id)) for a in items]
        attempt = expire(s, s.scalar(select(Attempt).where(Attempt.exam_id == exam.id, Attempt.student_id == x.id)))
        if None in marks or (attempt and attempt.score is None):
            missing.append(x.name); continue
        if not attempt:  # did not sit the final examination: does not hold back the rest of the class
            rows.append({"student_id": x.id, "name": x.name, "ca": round(sum(m.score for m in marks) * limit / given, 1), "ue": "-", "total": "-", "grade": "Incomplete"})
            continue
        ca, ue = round(sum(m.score for m in marks) * limit / given, 1), round(attempt.score / total_exam * ue_max, 1)
        total = round(ca + ue, 1)
        rows.append({"student_id": x.id, "name": x.name, "ca": ca, "ue": ue, "total": total,
                     "grade": next(g for low, g in GRADES if total >= low)})
    if missing or not any(r["grade"] != "Incomplete" for r in rows):
        raise HTTPException(422, "Missing marks for: " + (", ".join(missing) or "no student sat this examination"))
    return rows

@router.post("/offerings/{oid}/results")
def submit(oid: int, d: Submit, u=Depends(ready), s=Depends(db)):
    o = lecturer(s, u, oid)
    e, sheet = s.get(Exam, d.exam_id), s.get(ResultSheet, oid)
    if not e or e.offering_id != oid or not e.released:
        raise HTTPException(422, "Choose a released final examination for this course")
    if sheet and sheet.status != "returned":
        raise HTTPException(409, f"Results are already {sheet.status}")
    s.merge(ResultSheet(offering_id=oid, status="submitted", comment="", rows=build(s, o, e)))
    notify(s, oid, "hod", "results await verification", "results")
    log(s, u.id, "results_submitted", f"offering:{oid} exam:{e.id}"); s.commit()
    return {}

@router.get("/offerings/{oid}/results")
def view(oid: int, u=Depends(ready), s=Depends(db)):
    offering(s, u, oid)
    sheet = s.get(ResultSheet, oid)
    hidden = not sheet or (u.role == "student" and sheet.status != "published") or (u.role == "admin" and sheet.status == "submitted")
    if hidden:
        return {"status": sheet.status if sheet and u.role != "student" else None, "comment": "", "rows": []}
    rows = [r for r in sheet.rows if u.role != "student" or r["student_id"] == u.id]
    return {"status": sheet.status, "comment": "" if u.role == "student" else sheet.comment, "rows": rows}

@router.post("/offerings/{oid}/results/decision")
def decide(oid: int, d: Decision, u=Depends(ready), s=Depends(db)):
    offering(s, u, oid)
    sheet = s.get(ResultSheet, oid)
    step = {"hod": ("submitted", "verified"), "admin": ("verified", "published")}.get(u.role)
    if not step or not sheet or sheet.status != step[0]:
        raise HTTPException(409, "These results are not waiting for your decision")
    if d.action == "return" and not d.comment.strip():
        raise HTTPException(422, "Say what needs correcting")
    sheet.status, sheet.comment = (step[1] if d.action == "approve" else "returned"), d.comment
    for audience in {"verified": ["admins"], "published": ["students", "lecturers"], "returned": ["lecturers"]}[sheet.status]:
        notify(s, oid, audience, f"results {sheet.status}", "results")
    if sheet.status == "published":
        for r in s.scalars(select(Review).where(Review.offering_id == oid, Review.status == "reopened")):
            r.status = "done"
            if r.student_id:
                s.add(Notification(user_id=r.student_id, text="Your result review is complete", link="reviews"))
    log(s, u.id, f"results_{sheet.status}", f"offering:{oid}"); s.commit()
    return {}
