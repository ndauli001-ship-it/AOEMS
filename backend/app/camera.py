from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from .ca import offering
from .db import *
from .deps import db, log, ready

router = APIRouter(prefix="/api")
KEEP_DAYS = 30

class Exempt(BaseModel):
    student_id: int
    reason: str = Field(min_length=5, max_length=200)

class Warn(BaseModel):
    student_id: int
    text: str = Field(min_length=3, max_length=200)

def camera_on(s):
    row = s.get(Setting, "camera_monitoring")
    return bool(row and row.value.strip().lower() == "yes")

def student_exam(s, u, eid):
    e = s.get(Exam, eid)
    if u.role != "student" or not e:
        raise HTTPException(403, "Not allowed")
    offering(s, u, e.offering_id)
    return e

def staff_exam(s, u, eid):
    e = s.get(Exam, eid)
    if u.role == "student" or not e:
        raise HTTPException(403, "Not allowed")
    offering(s, u, e.offering_id)
    return e

def mine(s, u, aid):
    a = s.get(Attempt, aid)
    if not a or a.student_id != u.id or a.submitted_at or now() > a.deadline:
        raise HTTPException(409, "This attempt is closed")
    return a

@router.get("/exams/{eid}/camera-need")
def need(eid: int, u=Depends(ready), s=Depends(db)):
    student_exam(s, u, eid)
    p = s.get(CameraPass, (eid, u.id))
    return {"required": camera_on(s) and not (p and p.exempt)}

@router.post("/exams/{eid}/camera-consent")
def consent(eid: int, u=Depends(ready), s=Depends(db)):
    student_exam(s, u, eid)
    if not s.get(CameraPass, (eid, u.id)):
        s.add(CameraPass(exam_id=eid, student_id=u.id))
        log(s, u.id, "camera_consent", f"exam:{eid}"); s.commit()
    return {}

@router.post("/attempts/{aid}/snapshot")
def snapshot(aid: int, file: UploadFile, u=Depends(ready), s=Depends(db)):
    a = mine(s, u, aid)
    data = file.file.read(120_001)
    if not data.startswith(b"\xff\xd8\xff") or len(data) > 120_000:
        raise HTTPException(422, "Not a small JPEG picture")
    last = s.scalar(select(Snapshot.at).where(Snapshot.exam_id == a.exam_id, Snapshot.student_id == u.id).order_by(Snapshot.id.desc()).limit(1))
    if not last or now() - last >= timedelta(seconds=10):
        s.execute(delete(Snapshot).where(Snapshot.at < now() - timedelta(days=KEEP_DAYS)))
        s.add(Snapshot(exam_id=a.exam_id, student_id=u.id, data=data)); s.commit()
    return {}

@router.post("/attempts/{aid}/camera-off")
def camera_off(aid: int, u=Depends(ready), s=Depends(db)):
    a = mine(s, u, aid)
    a.incidents += 1
    log(s, u.id, "camera_off", f"attempt:{aid}"); s.commit()
    return {}

@router.get("/exams/{eid}/camera")
def wall(eid: int, u=Depends(ready), s=Depends(db)):
    e = staff_exam(s, u, eid)
    q = select(User).join(Enrolment, Enrolment.student_id == User.id).where(Enrolment.offering_id == e.offering_id).order_by(User.name)
    rows = []
    for x in s.scalars(q):
        a = s.scalar(select(Attempt).where(Attempt.exam_id == eid, Attempt.student_id == x.id))
        last = s.execute(select(Snapshot.id, Snapshot.at).where(Snapshot.exam_id == eid, Snapshot.student_id == x.id).order_by(Snapshot.id.desc()).limit(1)).first()
        p = s.get(CameraPass, (eid, x.id))
        rows.append({"student_id": x.id, "name": x.name, "reg_no": getattr(s.get(Profile, x.id), "reg_no", ""),
                     "writing": bool(a and not a.submitted_at and now() <= a.deadline), "submitted": bool(a and a.submitted_at),
                     "incidents": a.incidents if a else 0, "exempt": bool(p and p.exempt),
                     "picture": last.id if last else None, "age": int((now() - last.at).total_seconds()) if last else None})
    return {"required": camera_on(s), "rows": rows}

@router.get("/exams/{eid}/camera/{sid}")
def history(eid: int, sid: int, u=Depends(ready), s=Depends(db)):
    staff_exam(s, u, eid)
    q = select(Snapshot.id, Snapshot.at).where(Snapshot.exam_id == eid, Snapshot.student_id == sid).order_by(Snapshot.id.desc()).limit(200)
    log(s, u.id, "camera_viewed", f"e:{eid} s:{sid}"); s.commit()
    return [{"id": r.id, "at": r.at} for r in s.execute(q)]

@router.get("/snapshots/{pid}")
def picture(pid: int, u=Depends(ready), s=Depends(db)):
    p = s.get(Snapshot, pid)
    if not p:
        raise HTTPException(404, "Not found")
    staff_exam(s, u, p.exam_id)
    return Response(p.data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})

@router.post("/exams/{eid}/camera-exempt")
def exempt(eid: int, d: Exempt, u=Depends(ready), s=Depends(db)):
    e = staff_exam(s, u, eid)
    if u.role not in ("lecturer", "admin") or not s.get(Enrolment, (e.offering_id, d.student_id)):
        raise HTTPException(403, "Not allowed")
    s.merge(CameraPass(exam_id=eid, student_id=d.student_id, exempt=True))
    log(s, u.id, "camera_exempt", f"e:{eid} s:{d.student_id}"); s.add(Audit(user_id=u.id, action="exempt_reason", record=d.reason[:100])); s.commit()
    return {}

@router.post("/exams/{eid}/warn")
def warn(eid: int, d: Warn, u=Depends(ready), s=Depends(db)):
    staff_exam(s, u, eid)
    a = s.scalar(select(Attempt).where(Attempt.exam_id == eid, Attempt.student_id == d.student_id))
    if not a or a.submitted_at:
        raise HTTPException(409, "The student is not writing this examination")
    s.add(Notification(user_id=d.student_id, text=d.text, link=f"warning-{a.id}"))
    log(s, u.id, "warning_sent", f"e:{eid} s:{d.student_id}"); s.commit()
    return {}
