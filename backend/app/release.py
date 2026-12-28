from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from .ca import assessment, offering
from .db import *
from .deps import db, log, ready
from .exams import lecturer
from .flow import notify

router = APIRouter(prefix="/api")

class Reason(BaseModel):
    reason: str = Field(min_length=5, max_length=400)

class Typed(BaseModel):
    text: str = Field(min_length=1, max_length=20000)

def guard(s, offering_id):
    sheet = s.get(ResultSheet, offering_id)
    if sheet and sheet.status != "returned":
        raise HTTPException(409, "Course results are already with the HOD or published. Use Result Reviews to reopen them")

@router.post("/exams/{eid}/unrelease")
def unrelease_exam(eid: int, d: Reason, u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, eid)
    if not e or not e.released:
        raise HTTPException(409, "These results are not released")
    lecturer(s, u, e.offering_id); guard(s, e.offering_id)
    from .plan import sync_exam
    e.released = False; sync_exam(s, eid)
    s.merge(SignOff(exam_id=eid, status="returned", comment=f"Unreleased: {d.reason}"[:500]))  # changes need HOD approval again
    notify(s, e.offering_id, "hod", f"results of {e.title} were unreleased", "exams")
    log(s, u.id, "exam_unreleased", f"exam:{eid}"); s.add(Audit(user_id=u.id, action="unrelease_reason", record=d.reason[:100])); s.commit()
    return {}

@router.post("/assessments/{aid}/unrelease")
def unrelease_assessment(aid: int, d: Reason, u=Depends(ready), s=Depends(db)):
    a = assessment(s, u, aid, "lecturer"); guard(s, a.offering_id)
    a.released = False
    log(s, u.id, "marks_unreleased", f"assessment:{aid}"); s.add(Audit(user_id=u.id, action="unrelease_reason", record=d.reason[:100])); s.commit()
    return {}

@router.post("/assessments/{aid}/typed", status_code=201)
def typed(aid: int, d: Typed, u=Depends(ready), s=Depends(db)):
    a = assessment(s, u, aid, "student")
    mode = s.get(AnswerMode, aid)
    if not mode or mode.mode != "Type":
        raise HTTPException(409, "This work is not answered by typing")
    if a.released or now() > a.deadline:
        raise HTTPException(409, "The deadline has passed. Submissions are closed")
    s.merge(TypedAnswer(assessment_id=aid, student_id=u.id, text=d.text, at=now()))
    log(s, u.id, "submitted", f"assessment:{aid}"); s.commit()
    return {}

@router.post("/assessments/{aid}/question-file")
def attach(aid: int, file: UploadFile, u=Depends(ready), s=Depends(db)):
    assessment(s, u, aid, "lecturer")
    data = file.file.read(10 * 1024 * 1024 + 1)
    if not data.startswith(b"%PDF") or len(data) > 10 * 1024 * 1024:
        raise HTTPException(422, "Attach a PDF of up to 10 MB")
    s.merge(QuestionFile(assessment_id=aid, filename=(file.filename or "question.pdf")[-200:], data=data))
    log(s, u.id, "question_attached", f"assessment:{aid}"); s.commit()
    return {}

@router.get("/assessments/{aid}/question-file")
def question_file(aid: int, u=Depends(ready), s=Depends(db)):
    a, f = s.get(Assessment, aid), s.get(QuestionFile, aid)
    if not a or not f:
        raise HTTPException(404, "No file")
    offering(s, u, a.offering_id)
    return Response(f.data, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.filename)}"})
