from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from .academic import scoped
from .ca import offering
from .db import *
from .deps import db, log, ready
from .exams import expire

router = APIRouter(prefix="/api")

@router.get("/exams/{eid}/monitor")
def monitor(eid: int, u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, eid)
    if not e or u.role == "student":
        raise HTTPException(403, "Not allowed")
    offering(s, u, e.offering_id)
    q = select(User).join(Enrolment, Enrolment.student_id == User.id).where(Enrolment.offering_id == e.offering_id).order_by(User.name)
    rows = []
    for x in s.scalars(q):
        a = expire(s, s.scalar(select(Attempt).where(Attempt.exam_id == eid, Attempt.student_id == x.id)))
        rows.append({"name": x.name, "reg_no": getattr(s.get(Profile, x.id), "reg_no", ""),
                     "state": "Not started" if not a else "Submitted" if a.submitted_at else "Writing",
                     "answered": sum(1 for v in a.answers.values() if v.strip()) if a else 0,
                     "seconds": max(0, int((a.deadline - now()).total_seconds())) if a and not a.submitted_at else 0,
                     "incidents": a.incidents if a else 0})
    return {"questions": len(e.questions), "rows": rows}

@router.delete("/allocations/{oid}/{lecturer_id}")
def unassign(oid: int, lecturer_id: int, u=Depends(ready), s=Depends(db)):
    if u.role not in ("admin", "hod") or oid not in [o.id for o, _ in s.execute(scoped(s, u))]:
        raise HTTPException(403, "Not allowed")
    # only the link is removed: assessments, marks, examinations and questions stay with the course
    if not s.execute(delete(Allocation).where(Allocation.offering_id == oid, Allocation.lecturer_id == lecturer_id)).rowcount:
        raise HTTPException(404, "That lecturer is not allocated to this course")
    c = s.get(Course, s.get(Offering, oid).course_id)
    s.add(Notification(user_id=lecturer_id, text=f"{c.code}: you are no longer allocated to this course", link="courses"))
    log(s, u.id, "lecturer_unassigned", f"offering:{oid} lecturer:{lecturer_id}"); s.commit()
    return {}
