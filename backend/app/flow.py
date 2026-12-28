from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from .db import *
from .deps import db, log, ready

router = APIRouter(prefix="/api")

def status_of(s, exam_id):
    x = s.get(ExamState, exam_id)
    return x.status if x else "published"

def notify(s, offering_id, audience, text, tab):
    c = s.get(Course, s.get(Offering, offering_id).course_id)
    if audience == "students":
        ids = s.scalars(select(Enrolment.student_id).where(Enrolment.offering_id == offering_id))
    elif audience == "lecturers":
        ids = s.scalars(select(Allocation.lecturer_id).where(Allocation.offering_id == offering_id))
    elif audience == "hod":
        ids = [s.get(Department, c.department_id).hod_id]
    else:
        ids = s.scalars(select(User.id).where(User.role == "admin", User.active))
    for uid in ids:
        s.add(Notification(user_id=uid, text=f"{c.code}: {text}"[:300], link=f"courses-{offering_id}-{tab}"))

class Step(BaseModel):
    action: Literal["submit", "approve", "return", "publish"]
    comment: str = Field("", max_length=500)

RULES = {"submit": ("lecturer", ("draft", "returned"), "submitted", "hod", "an examination awaits your approval"),
         "approve": ("hod", ("submitted",), "approved", "lecturers", "your examination was approved"),
         "return": ("hod", ("submitted",), "returned", "lecturers", "your examination was returned"),
         "publish": ("lecturer", ("approved",), "published", "students", "a new examination was published")}

@router.post("/exams/{eid}/workflow")
def workflow(eid: int, d: Step, u=Depends(ready), s=Depends(db)):
    from .ca import offering
    exam, state = s.get(Exam, eid), s.get(ExamState, eid)
    role, before, after, audience, text = RULES[d.action]
    if not exam or u.role != role:
        raise HTTPException(403, "Not allowed")
    offering(s, u, exam.offering_id)
    if not state or state.status not in before:
        raise HTTPException(409, "The examination is not ready for this step")
    if d.action == "return" and not d.comment.strip():
        raise HTTPException(422, "Say what needs correcting")
    state.status, state.comment = after, d.comment
    notify(s, exam.offering_id, audience, f"{text} ({exam.title})", "exams")
    log(s, u.id, f"exam_{after}", f"exam:{eid}"); s.commit()
    return {}

@router.get("/notifications")
def notifications(u=Depends(ready), s=Depends(db)):
    q = select(Notification).where(Notification.user_id == u.id).order_by(Notification.id.desc()).limit(50)
    return [{"id": n.id, "text": n.text, "link": n.link, "read": n.read, "at": n.at} for n in s.scalars(q)]

@router.post("/notifications/read")
def mark_read(u=Depends(ready), s=Depends(db)):
    s.execute(update(Notification).where(Notification.user_id == u.id).values(read=True)); s.commit()
    return {}
