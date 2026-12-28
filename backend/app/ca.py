import os
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from .academic import row, scoped
from .db import *
from .deps import admin, db, log, ready

router = APIRouter(prefix="/api")
DEFAULT_CA = {"Certificate": 50, "Diploma": 50, "Bachelor": 40, "Masters": 50}
ALLOWED = {".pdf", ".docx", ".xlsx", ".pptx", ".zip", ".jpg", ".png"}
LIMIT = 10 * 1024 * 1024

class AssessmentIn(BaseModel):
    kind: Literal["Test", "Assignment", "Practical", "Quiz", "Individual Project", "Group Project",
                  "Presentation", "Class Exercise", "Take-home Test", "Other"]
    title: str = Field(min_length=2, max_length=150)
    max_marks: float = Field(gt=0, le=100)
    deadline: datetime  # East Africa Time when no zone is given
    instructions: str = Field("", max_length=4000)
    mode: Literal["", "Type", "Upload"] = ""

class MarkIn(BaseModel):
    score: float = Field(ge=0)
    feedback: str = Field("", max_length=2000)

class PolicyIn(BaseModel):
    level: Literal["Certificate", "Diploma", "Bachelor", "Masters", "PhD"]
    ca_max: int = Field(ge=1, le=100)

def offering(s, u, oid):
    if oid not in [o.id for o, _ in s.execute(scoped(s, u))]:
        raise HTTPException(403, "You do not have access to this course")
    return s.get(Offering, oid)

def assessment(s, u, aid, role):
    a = s.get(Assessment, aid)
    if u.role != role or not a:
        raise HTTPException(403, "Not allowed")
    offering(s, u, a.offering_id)
    return a

def ca_limit(s, o):
    level = s.get(Programme, o.programme_id).level
    p = s.get(Policy, level)
    return p.ca_max if p else DEFAULT_CA.get(level)

@router.put("/policies")
def set_policy(d: PolicyIn, u=Depends(admin), s=Depends(db)):
    old = s.get(Policy, d.level)
    log(s, u.id, "policy", f"{d.level}:{old.ca_max if old else None}->{d.ca_max}")
    s.merge(Policy(**d.model_dump())); s.commit()
    return d

@router.get("/offerings/{oid}/assessments")
def listing(oid: int, u=Depends(ready), s=Depends(db)):
    o = offering(s, u, oid)
    student = u.role == "student"
    items = []
    for a in s.scalars(select(Assessment).where(Assessment.offering_id == oid).order_by(Assessment.id)):
        marks = select(Mark).where(Mark.assessment_id == a.id)
        files = select(Submission).where(Submission.assessment_id == a.id).order_by(Submission.id)
        if student:
            marks, files = marks.where(Mark.student_id == u.id), files.where(Submission.student_id == u.id)
        visible = [] if student and not a.released else [row(m) for m in s.scalars(marks)]
        subs = [{"id": x.id, "student_id": x.student_id, "filename": x.filename, "at": x.at} for x in s.scalars(files)]
        how, typed = s.get(AnswerMode, a.id), select(TypedAnswer).where(TypedAnswer.assessment_id == a.id)
        if student:
            typed = typed.where(TypedAnswer.student_id == u.id)
        items.append({"question_file": getattr(s.get(QuestionFile, a.id), "filename", ""), "mode": how.mode if how else "", "typed": [row(x) for x in s.scalars(typed)], **row(a), "marks": visible, "submissions": subs})
    q = select(User).join(Enrolment, Enrolment.student_id == User.id).where(Enrolment.offering_id == oid)
    people = [] if student else [{"id": x.id, "name": x.name} for x in s.scalars(q.order_by(User.name))]
    from .reviews import correcting
    return {"correcting": correcting(s, oid), "ca_max": ca_limit(s, o), "items": items, "students": people}

@router.post("/offerings/{oid}/assessments", status_code=201)
def create(oid: int, d: AssessmentIn, u=Depends(ready), s=Depends(db)):
    if u.role != "lecturer":
        raise HTTPException(403, "Only the allocated lecturer can do this")
    o = offering(s, u, oid)
    s.execute(select(Offering).where(Offering.id == oid).with_for_update())  # one CA change at a time
    limit = ca_limit(s, o)
    used = s.scalar(select(func.coalesce(func.sum(Assessment.max_marks), 0)).where(Assessment.offering_id == oid))
    if limit is None:
        raise HTTPException(422, "Admin must set the PhD grading policy first")
    if used + d.max_marks > limit:
        raise HTTPException(422, f"CA cannot exceed {limit}. Remaining: {limit - used:g}")
    data = d.model_dump()
    mode = data.pop("mode")
    if d.deadline.tzinfo is None:
        data["deadline"] = d.deadline - timedelta(hours=3)
    else:
        data["deadline"] = d.deadline.astimezone(timezone.utc).replace(tzinfo=None)
    a = Assessment(offering_id=oid, **data)
    s.add(a); s.flush()
    if mode:
        from .flow import notify
        s.add(AnswerMode(assessment_id=a.id, mode=mode)); notify(s, oid, "students", f"new {d.kind.lower()}: {d.title}", "ca")
    log(s, u.id, "assessment_created", f"assessment:{a.id}"); s.commit()
    return row(a)

@router.delete("/assessments/{aid}")
def remove(aid: int, u=Depends(ready), s=Depends(db)):
    a = assessment(s, u, aid, "lecturer")
    if a.released or s.scalar(select(Mark).where(Mark.assessment_id == aid)) or \
       s.scalar(select(Submission.id).where(Submission.assessment_id == aid)) or \
       s.scalar(select(TypedAnswer.student_id).where(TypedAnswer.assessment_id == aid)):
        raise HTTPException(409, "This assessment already has marks or submissions")
    for extra in (s.get(AnswerMode, aid), s.get(QuestionFile, aid)):
        if extra:
            s.delete(extra); s.flush()
    s.delete(a); log(s, u.id, "assessment_deleted", f"assessment:{aid}"); s.commit()
    return {}

@router.put("/assessments/{aid}/marks/{sid}")
def mark(aid: int, sid: int, d: MarkIn, u=Depends(ready), s=Depends(db)):
    a = assessment(s, u, aid, "lecturer")
    from .reviews import correcting
    if a.released and not correcting(s, a.offering_id):
        raise HTTPException(409, "Marks are locked after release")
    if not s.get(Enrolment, (a.offering_id, sid)) or d.score > a.max_marks:
        raise HTTPException(422, f"Choose a registered student and a score from 0 to {a.max_marks:g}")
    old = s.get(Mark, (aid, sid))
    log(s, u.id, "mark", f"a:{aid} s:{sid} {old.score if old else None}->{d.score}")
    s.merge(Mark(assessment_id=aid, student_id=sid, **d.model_dump())); s.commit()
    return {}

@router.post("/assessments/{aid}/release")
def release(aid: int, u=Depends(ready), s=Depends(db)):
    a = assessment(s, u, aid, "lecturer")
    a.released = True
    log(s, u.id, "marks_released", f"assessment:{aid}"); s.commit()
    return {}

@router.post("/assessments/{aid}/submission", status_code=201)
def submit(aid: int, file: UploadFile, u=Depends(ready), s=Depends(db)):
    a = assessment(s, u, aid, "student")
    name = os.path.basename(file.filename or "")[-200:]
    data = file.file.read(LIMIT + 1)
    if a.released or now() > a.deadline:
        raise HTTPException(409, "Submissions are closed")
    how = s.get(AnswerMode, aid)
    if how and (how.mode != "Upload" or not data.startswith(b"%PDF") or not name.lower().endswith(".pdf")):
        raise HTTPException(422, "Only a PDF file is accepted for this work" if how.mode == "Upload" else "This work is answered by typing")
    if os.path.splitext(name)[1].lower() not in ALLOWED or not data or len(data) > LIMIT:
        raise HTTPException(422, "Upload a PDF, Office, ZIP, JPG or PNG file of up to 10 MB")
    s.add(Submission(assessment_id=aid, student_id=u.id, filename=name, data=data))
    log(s, u.id, "submitted", f"assessment:{aid}"); s.commit()
    return {}

@router.get("/submissions/{sid}/file")
def download(sid: int, u=Depends(ready), s=Depends(db)):
    x = s.get(Submission, sid)
    if not x or (u.role == "student" and x.student_id != u.id):
        raise HTTPException(403, "Not allowed")
    offering(s, u, s.get(Assessment, x.assessment_id).offering_id)
    is_pdf = x.filename.lower().endswith(".pdf") and x.data.startswith(b"%PDF")
    return Response(x.data, media_type="application/pdf" if is_pdf else "application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(x.filename)}"})
