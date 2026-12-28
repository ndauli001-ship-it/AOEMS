import os
from datetime import timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .academic import scoped
from .db import *
from .deps import db, log, ready
from .flow import notify

router = APIRouter(prefix="/api")

class Ask(BaseModel):
    reason: str = Field(min_length=10, max_length=1000)

class Answer(BaseModel):
    action: Literal["reject", "escalate", "reopen"]
    response: str = Field("", max_length=1000)

class Fix(BaseModel):
    student_id: int
    exam_id: int
    score: float = Field(ge=0)
    reason: str = Field(min_length=5, max_length=300)

def correcting(s, oid):  # results were sent back, so the lecturer may correct locked marks
    sheet = s.get(ResultSheet, oid)
    return bool(sheet and sheet.status == "returned")

def mine(s, u):
    return {o.id: f"{c.code} {c.name}" for o, c in s.execute(scoped(s, u))}

@router.get("/reviews")
def reviews(u=Depends(ready), s=Depends(db)):
    courses = mine(s, u)
    q = select(Review).where(Review.offering_id.in_(courses)).order_by(Review.id.desc())
    if u.role == "student":
        q = q.where(Review.student_id == u.id)
    return [{"id": r.id, "course": courses[r.offering_id], "student": s.get(User, r.student_id).name if r.student_id else "Raised by lecturer",
             "reason": r.reason, "response": r.response, "status": r.status, "at": r.at} for r in s.scalars(q)]

@router.post("/offerings/{oid}/reviews", status_code=201)
def ask(oid: int, d: Ask, u=Depends(ready), s=Depends(db)):
    sheet = s.get(ResultSheet, oid)
    if u.role not in ("student", "lecturer") or oid not in mine(s, u) or not sheet or sheet.status != "published":
        raise HTTPException(409, "A review can be requested only for your published results")
    student = u.id if u.role == "student" else None
    if student:
        published = s.scalar(select(Audit.at).where(Audit.action == "results_published", Audit.record == f"offering:{oid}").order_by(Audit.id.desc()).limit(1))
        days = int(os.getenv("REVIEW_DAYS") or 14)
        if published and now() > published + timedelta(days=days):
            raise HTTPException(409, f"The {days}-day review period has ended")
    if s.scalar(select(Review.id).where(Review.offering_id == oid, Review.student_id == student, Review.status.in_(["open", "escalated", "reopened"])).limit(1)):
        raise HTTPException(409, "A request for this course is already being handled")
    s.add(Review(offering_id=oid, student_id=student, reason=d.reason, status="open" if student else "escalated"))
    notify(s, oid, "lecturers" if student else "admins", "a result review was requested", "results")
    log(s, u.id, "review_requested", f"offering:{oid}"); s.commit()
    return {}

@router.post("/reviews/{rid}/decision")
def decide(rid: int, d: Answer, u=Depends(ready), s=Depends(db)):
    r = s.get(Review, rid)
    role, before = {"reopen": ("admin", "escalated")}.get(d.action, ("lecturer", "open"))
    if not r or u.role != role or r.offering_id not in mine(s, u) or r.status != before:
        raise HTTPException(409, "This request is not waiting for your decision")
    if d.action != "reopen" and not d.response.strip():
        raise HTTPException(422, "Explain your decision")
    r.response = d.response or r.response
    if d.action == "reject":
        r.status = "rejected"
        s.add(Notification(user_id=r.student_id, text="Your result review was answered", link="reviews"))
    elif d.action == "escalate":
        r.status = "escalated"
        notify(s, r.offering_id, "admins", "a result correction needs to be opened", "results")
    else:
        sheet = s.get(ResultSheet, r.offering_id)
        if sheet.status == "published":
            sheet.status, sheet.comment = "returned", f"Reopened for correction: {r.reason}"[:1000]
        elif sheet.status != "returned":
            raise HTTPException(409, "These results are already being corrected")
        r.status = "reopened"
        notify(s, r.offering_id, "lecturers", "results were reopened for correction", "results")
    log(s, u.id, f"review_{r.status}", f"review:{rid} offering:{r.offering_id}"); s.commit()
    return {}

@router.put("/offerings/{oid}/corrections/exam")
def correct_exam(oid: int, d: Fix, u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, d.exam_id)
    if u.role != "lecturer" or oid not in mine(s, u) or not correcting(s, oid):
        raise HTTPException(409, "Marks can be corrected only when results are returned to you")
    total = sum(q["marks"] for q in e.questions) if e and e.offering_id == oid and e.released else 0
    if not total or d.score > total or not s.get(Enrolment, (oid, d.student_id)):
        raise HTTPException(422, f"Choose a released examination, a registered student and a score up to {total:g}")
    a = s.scalar(select(Attempt).where(Attempt.exam_id == e.id, Attempt.student_id == d.student_id))
    old = a.score if a else None
    if not a:  # the student did not sit online; record the authorised mark
        a = Attempt(exam_id=e.id, student_id=d.student_id, deadline=now(), answers={}, submitted_at=now())
        s.add(a)
    a.score = d.score
    log(s, u.id, "exam_corrected", f"e:{e.id} s:{d.student_id} {old}->{d.score}")
    s.add(Audit(user_id=u.id, action="correction_reason", record=d.reason[:100])); s.commit()
    return {}
