from datetime import datetime, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .academic import scoped
from .ca import ca_limit, offering
from .db import *
from .deps import db, log, ready
from .exams import utc
from .flow import notify

router = APIRouter(prefix="/api")

class Item(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    weight: float = Field(gt=0, le=100)

class Step(BaseModel):
    action: Literal["submit", "approve", "return"]
    comment: str = Field("", max_length=500)

class Link(BaseModel):
    exam_id: int = 0
    assessment_id: int = 0

class Change(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    starts: datetime | None = None
    ends: datetime | None = None

def approval_needed(s):
    row = s.get(Setting, "ca_plan_approval")
    return not (row and row.value.strip().lower() == "no")

def in_force(s, oid):
    state = s.get(PlanState, oid)
    return not approval_needed(s) or bool(state and state.status == "approved")

def items(s, oid):
    return s.scalars(select(PlanItem).where(PlanItem.offering_id == oid).order_by(PlanItem.id)).all()

def teacher(s, u, oid):
    if u.role != "lecturer":
        raise HTTPException(403, "Only the course lecturer can do this")
    offering(s, u, oid)

def editable(s, oid):
    if approval_needed(s) and (st := s.get(PlanState, oid)) and st.status != "returned":
        raise HTTPException(409, "The plan is with the HOD or approved. Ask the HOD to return it before changing it")

def sync_exam(s, exam_id):
    """Copies released examination marks into CA, scaled to the plan weight. Students who did not sit get 0."""
    item = s.scalar(select(PlanItem).where(PlanItem.exam_id == exam_id))
    e = s.get(Exam, exam_id)
    if not item or not in_force(s, item.offering_id):
        return
    a = s.get(Assessment, item.assessment_id) if item.assessment_id else None
    if not e.released:
        if a:
            a.released = False
        return
    total = sum(q["marks"] for q in e.questions)
    if not a:
        used = sum(x.max_marks for x in s.scalars(select(Assessment).where(Assessment.offering_id == e.offering_id)))
        limit = ca_limit(s, s.get(Offering, e.offering_id))
        if limit is None or used + item.weight > limit:
            raise HTTPException(422, f"CA would exceed {limit}. Remove other work from CA first")
        a = Assessment(offering_id=e.offering_id, kind="Test", title=item.name, max_marks=item.weight, deadline=e.ends)
        s.add(a); s.flush(); item.assessment_id = a.id
    for sid in s.scalars(select(Enrolment.student_id).where(Enrolment.offering_id == e.offering_id)).all():
        t = s.scalar(select(Attempt).where(Attempt.exam_id == e.id, Attempt.student_id == sid))
        score = round((t.score or 0) / total * item.weight, 1) if t else 0
        s.merge(Mark(assessment_id=a.id, student_id=sid, score=score, feedback="" if t else "Did not sit"))
    a.released = True

@router.get("/offerings/{oid}/plan")
def plan(oid: int, u=Depends(ready), s=Depends(db)):
    o = offering(s, u, oid)
    st = s.get(PlanState, oid)
    exams = [{"id": e.id, "title": e.title} for e in s.scalars(select(Exam).where(Exam.offering_id == oid))] if u.role != "student" else []
    work = [{"id": a.id, "title": a.title, "max": a.max_marks} for a in s.scalars(select(Assessment).where(Assessment.offering_id == oid))] if u.role != "student" else []
    return {"ca_max": ca_limit(s, o), "approval": approval_needed(s), "status": st.status if st else "", "comment": st.comment if st else "",
            "in_force": in_force(s, oid), "exams": exams, "work": work,
            "items": [{"id": i.id, "name": i.name, "weight": i.weight, "exam_id": i.exam_id, "assessment_id": i.assessment_id} for i in items(s, oid)]}

@router.post("/offerings/{oid}/plan", status_code=201)
def add_item(oid: int, d: Item, u=Depends(ready), s=Depends(db)):
    teacher(s, u, oid); editable(s, oid)
    limit = ca_limit(s, s.get(Offering, oid))
    if limit is None or sum(i.weight for i in items(s, oid)) + d.weight > limit:
        raise HTTPException(422, f"The plan cannot exceed {limit} marks")
    s.add(PlanItem(offering_id=oid, name=d.name, weight=d.weight)); log(s, u.id, "plan_item_added", f"o:{oid} {d.weight:g}"); s.commit()
    return {}

@router.delete("/plan-items/{iid}")
def remove_item(iid: int, u=Depends(ready), s=Depends(db)):
    i = s.get(PlanItem, iid)
    if not i:
        raise HTTPException(404, "Not found")
    teacher(s, u, i.offering_id); editable(s, i.offering_id)
    s.delete(i); log(s, u.id, "plan_item_removed", f"o:{i.offering_id}"); s.commit()
    return {}

@router.put("/plan-items/{iid}/link")
def link(iid: int, d: Link, u=Depends(ready), s=Depends(db)):
    i = s.get(PlanItem, iid)
    if not i:
        raise HTTPException(404, "Not found")
    teacher(s, u, i.offering_id)
    if d.exam_id:
        e = s.get(Exam, d.exam_id)
        if not e or e.offering_id != i.offering_id or i.assessment_id or s.scalar(select(PlanItem.id).where(PlanItem.exam_id == e.id)):
            raise HTTPException(422, "Choose an examination of this course that is not linked yet")
        i.exam_id = e.id; s.flush(); sync_exam(s, e.id)
    else:
        a = s.get(Assessment, d.assessment_id)
        if not a or a.offering_id != i.offering_id or i.exam_id or a.max_marks != i.weight or s.scalar(select(PlanItem.id).where(PlanItem.assessment_id == a.id)):
            raise HTTPException(422, f"Choose unlinked work of this course that is marked out of {i.weight:g}")
        i.assessment_id = a.id
    log(s, u.id, "plan_linked", f"item:{iid}"); s.commit()
    return {}

@router.post("/offerings/{oid}/plan/decision")
def decide(oid: int, d: Step, u=Depends(ready), s=Depends(db)):
    offering(s, u, oid)
    st = s.get(PlanState, oid)
    if d.action == "submit":
        teacher(s, u, oid); editable(s, oid)
        if not items(s, oid):
            raise HTTPException(422, "Add the plan items first")
        s.merge(PlanState(offering_id=oid, status="submitted", comment="")); notify(s, oid, "hod", "a CA plan awaits approval", "plan")
    else:
        if u.role != "hod" or not st or st.status not in ("submitted", "approved") or (d.action == "approve" and st.status != "submitted"):
            raise HTTPException(409, "This plan is not waiting for your decision")
        if d.action == "return" and not d.comment.strip():
            raise HTTPException(422, "Say what needs changing")
        st.status, st.comment = "approved" if d.action == "approve" else "returned", d.comment
        notify(s, oid, "lecturers", f"your CA plan was {st.status}", "plan")
        if st.status == "approved":
            s.flush()
            for i in items(s, oid):
                if i.exam_id:
                    sync_exam(s, i.exam_id)
    log(s, u.id, f"plan_{d.action}", f"offering:{oid}"); s.commit()
    return {}

@router.post("/exams/{eid}/{what}")
def postpone_or_cancel(eid: int, what: Literal["postpone", "cancel"], d: Change, u=Depends(ready), s=Depends(db)):
    e, st = s.get(Exam, eid), s.get(ExamState, eid)
    if not e or u.role not in ("lecturer", "admin"):
        raise HTTPException(403, "Not allowed")
    offering(s, u, e.offering_id)
    if e.released or (st and st.status == "cancelled"):
        raise HTTPException(409, "This examination is already released or cancelled")
    if s.scalar(select(Attempt.id).where(Attempt.exam_id == eid).limit(1)):
        raise HTTPException(409, "Students have already started it. Give extra time instead")
    was_published = not st or st.status == "published"
    old = e.starts
    if what == "postpone":
        if not d.starts or not d.ends or utc(d.ends) <= utc(d.starts) or utc(d.starts) <= now():
            raise HTTPException(422, "Choose a new opening time in the future and a later closing time")
        e.starts, e.ends = utc(d.starts), utc(d.ends)
    else:
        if st:
            st.status = "cancelled"
        else:
            s.add(ExamState(exam_id=eid, status="cancelled"))
        for i in s.scalars(select(PlanItem).where(PlanItem.exam_id == eid)):
            i.exam_id = None  # the weight is free for a replacement test
    word = "postponed" if what == "postpone" else "cancelled"
    if was_published:  # students only hear about examinations they could see
        s.add(ExamNotice(exam_id=eid, offering_id=e.offering_id, kind=word, title=e.title, reason=d.reason, old_start=old, new_start=e.starts if what == "postpone" else None))
        notify(s, e.offering_id, "students", f"{e.title} has been {word}", "exams")
    log(s, u.id, f"exam_{word}", f"exam:{eid}"); s.commit()
    return {}

@router.get("/exam-notices")
def notices(u=Depends(ready), s=Depends(db)):
    mine = {o.id: c.code for o, c in s.execute(scoped(s, u))}
    q = select(ExamNotice).where(ExamNotice.offering_id.in_(mine), ExamNotice.at > now() - timedelta(days=7)).order_by(ExamNotice.id.desc())
    return [{"id": n.id, "course": mine[n.offering_id], "kind": n.kind, "title": n.title, "reason": n.reason, "old_start": n.old_start, "new_start": n.new_start} for n in s.scalars(q)]
