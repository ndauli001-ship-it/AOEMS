from datetime import timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .academic import scoped
from .ca import ca_limit
from .db import *
from .deps import admin, db, log, ready
from .flow import notify
from .programmes import place_student
from .results import GRADES

router = APIRouter(prefix="/api")

class Ask(BaseModel):
    offering_id: int
    student_id: int
    reason: str = Field(min_length=10, max_length=500)

class Step(BaseModel):
    action: Literal["forward", "open", "confirm", "reject"]
    days: int = Field(7, ge=1, le=60)
    note: str = Field("", max_length=500)

class Marks(BaseModel):
    ca: float = Field(ge=0, le=100)
    ue: float = Field(ge=0, le=100)

def courses(s, u):
    return {o.id: f"{c.code} {o.academic_year} sem {o.semester}" for o, c in s.execute(scoped(s, u))}

def published(s, oid):
    sheet = s.get(ResultSheet, oid)
    if not sheet or sheet.status != "published":
        raise HTTPException(409, "Late marks apply only to published results. Otherwise enter the marks normally")
    return sheet

@router.get("/late-marks")
def listing(u=Depends(ready), s=Depends(db)):
    if u.role == "student":
        raise HTTPException(403, "Not allowed")
    mine = courses(s, u)
    q = select(LateMark).where(LateMark.offering_id.in_(mine)).order_by(LateMark.id.desc())
    if u.role == "admin":
        q = q.where(LateMark.status != "hod")
    return [{"id": r.id, "course": mine[r.offering_id], "student": s.get(User, r.student_id).name, "reason": r.reason, "note": r.note,
             "status": "closed" if r.status == "open" and now() > r.until else r.status, "until": r.until, "ca": r.ca, "ue": r.ue,
             "ca_max": ca_limit(s, s.get(Offering, r.offering_id))} for r in s.scalars(q)]

@router.post("/late-marks", status_code=201)
def ask(d: Ask, u=Depends(ready), s=Depends(db)):
    if u.role != "lecturer" or d.offering_id not in courses(s, u) or not s.get(Enrolment, (d.offering_id, d.student_id)):
        raise HTTPException(403, "Choose a student of your own course")
    published(s, d.offering_id)
    q = select(LateMark.id).where(LateMark.offering_id == d.offering_id, LateMark.student_id == d.student_id, LateMark.status.in_(["hod", "admin", "open", "entered"]))
    if s.scalar(q.limit(1)):
        raise HTTPException(409, "There is already a request for this student")
    s.add(LateMark(**d.model_dump())); notify(s, d.offering_id, "hod", "a lecturer asks to enter late marks", "results")
    log(s, u.id, "late_marks_requested", f"o:{d.offering_id} s:{d.student_id}"); s.commit()
    return {}

@router.post("/late-marks/{rid}/decision")
def decide(rid: int, d: Step, u=Depends(ready), s=Depends(db)):
    r = s.get(LateMark, rid)
    role, before = {"forward": ("hod", ["hod"]), "open": ("admin", ["admin"]), "confirm": ("hod", ["entered"]),
                    "reject": (u.role, {"hod": ["hod", "entered"], "admin": ["admin"]}.get(u.role, []))}[d.action]
    if not r or u.role != role or r.offering_id not in courses(s, u) or r.status not in before:
        raise HTTPException(409, "This request is not waiting for your decision")
    if d.action == "forward":
        r.status = "admin"; notify(s, r.offering_id, "admins", "open a window for late marks", "results")
    elif d.action == "open":
        r.status, r.until = "open", now() + timedelta(days=d.days); notify(s, r.offering_id, "lecturers", f"late marks window open for {d.days} days", "results")
    elif d.action == "reject":
        if not d.note.strip():
            raise HTTPException(422, "Say why")
        r.status, r.note = "rejected", d.note; notify(s, r.offering_id, "lecturers", "late marks request rejected", "results")
    else:
        sheet = published(s, r.offering_id)
        total = round(r.ca + r.ue, 1)
        row = {"student_id": r.student_id, "name": s.get(User, r.student_id).name, "ca": r.ca, "ue": r.ue, "total": total,
               "grade": next(g for low, g in GRADES if total >= low)}
        old = next((x for x in sheet.rows if x["student_id"] == r.student_id), None)
        sheet.rows = [x for x in sheet.rows if x["student_id"] != r.student_id] + [row]
        r.status = "done"
        s.add(Notification(user_id=r.student_id, text="Your result was updated", link=f"courses-{r.offering_id}-results"))
        log(s, u.id, "late_marks_applied", f"o:{r.offering_id} s:{r.student_id} {old['total'] if old else None}->{total}")
    log(s, u.id, f"late_marks_{d.action}", f"request:{rid}"); s.commit()
    return {}

@router.put("/late-marks/{rid}/marks")
def enter(rid: int, d: Marks, u=Depends(ready), s=Depends(db)):
    r = s.get(LateMark, rid)
    if not r or u.role != "lecturer" or r.offering_id not in courses(s, u) or r.status != "open" or now() > r.until:
        raise HTTPException(409, "The window is not open")
    limit = ca_limit(s, s.get(Offering, r.offering_id))
    if d.ca > limit or d.ue > 100 - limit:
        raise HTTPException(422, f"CA is out of {limit} and UE out of {100 - limit}")
    r.ca, r.ue, r.status = d.ca, d.ue, "entered"
    notify(s, r.offering_id, "hod", "late marks await your confirmation", "results")
    log(s, u.id, "late_marks_entered", f"request:{rid}"); s.commit()
    return {}

@router.post("/programmes/{pid}/promote/{year}")
def promote(pid: int, year: int, a=Depends(admin), s=Depends(db)):
    if not 1 <= year < 7:
        raise HTTPException(422, "Choose a year from 1 to 6")
    q = select(StudentProgramme.user_id).join(User, User.id == StudentProgramme.user_id).where(
        User.active, StudentProgramme.programme_id == pid, StudentProgramme.year_of_study == year)
    ids = s.scalars(q).all()
    for uid in ids:
        place_student(s, uid, pid, year + 1)
    log(s, a.id, "class_promoted", f"p:{pid} y:{year} n:{len(ids)}"); s.commit()
    return {"promoted": len(ids)}
