from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .ca import offering
from .db import *
from .deps import db, log, ready
from .flow import status_of

router = APIRouter(prefix="/api")

class Extra(BaseModel):
    student_id: int
    minutes: int = Field(ge=1, le=180)
    reason: str = Field(min_length=5, max_length=300)

@router.post("/exams/{eid}/extra")
def extra_time(eid: int, d: Extra, u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, eid)
    if not e or u.role not in ("lecturer", "admin"):
        raise HTTPException(403, "Not allowed")
    offering(s, u, e.offering_id)
    sign = s.get(SignOff, eid)
    if e.released or (sign and sign.status != "returned") or s.get(ResultSheet, e.offering_id):
        raise HTTPException(409, "Marks are already with the HOD or released")
    if status_of(s, eid) != "published" or now() < e.starts or not s.get(Enrolment, (e.offering_id, d.student_id)):
        raise HTTPException(422, "Choose a registered student of a published examination that has opened")
    a = s.scalar(select(Attempt).where(Attempt.exam_id == eid, Attempt.student_id == d.student_id).with_for_update())
    added = timedelta(minutes=d.minutes)
    if not a:  # could not start at all
        a = Attempt(exam_id=eid, student_id=d.student_id, deadline=now() + added, answers={})
        s.add(a)
    else:  # saved answers are kept; a closed paper is opened again
        a.deadline = max(a.deadline, now()) + added
        a.submitted_at, a.score = None, None
    s.add(Notification(user_id=d.student_id, text=f"You have {d.minutes} extra minutes for {e.title}"[:300], link=f"courses-{e.offering_id}-exams"))
    log(s, u.id, "extra_time", f"e:{eid} s:{d.student_id} +{d.minutes}")
    s.add(Audit(user_id=u.id, action="extra_reason", record=d.reason[:100])); s.commit()
    return {}

@router.get("/attempts/{aid}/time")
def remaining(aid: int, u=Depends(ready), s=Depends(db)):
    a = s.get(Attempt, aid)
    if not a or a.student_id != u.id:
        raise HTTPException(403, "Not allowed")
    note = s.scalar(select(Notification).where(Notification.user_id == u.id, Notification.link == f"warning-{aid}", Notification.read.is_(False)).limit(1))
    text = ""
    if note:
        text, note.read = note.text, True
        s.commit()
    return {"warning": text, "seconds": 0 if a.submitted_at else max(0, int((a.deadline - now()).total_seconds()))}
