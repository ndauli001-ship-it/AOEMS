from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .db import *
from .deps import db, log, ready
from .exams import AUTO, expire, lecturer, points

router = APIRouter(prefix="/api")

class Rekey(BaseModel):
    question_id: int
    answer: str = Field("", max_length=1000)
    marks: float = Field(gt=0, le=100)
    everyone: str = ""  # "yes" gives every student full marks for a faulty question
    reason: str = Field(min_length=5, max_length=300)

def mine(s, u, eid):
    e = s.get(Exam, eid)
    if not e:
        raise HTTPException(404, "Not found")
    lecturer(s, u, e.offering_id)
    return e

@router.get("/exams/{eid}/key")
def key(eid: int, u=Depends(ready), s=Depends(db)):
    return [{k: q.get(k) for k in ("id", "kind", "text", "options", "answer", "marks")} for q in mine(s, u, eid).questions if q["kind"] in AUTO]

@router.post("/exams/{eid}/rekey")
def rekey(eid: int, d: Rekey, u=Depends(ready), s=Depends(db)):
    e = mine(s, u, eid)
    sign, sheet = s.get(SignOff, eid), s.get(ResultSheet, e.offering_id)
    if e.released or (sign and sign.status != "returned") or (sheet and sheet.status != "returned"):
        raise HTTPException(409, "Unrelease the results, or ask the HOD to return them, before changing the key")
    old = next((q for q in e.questions if q["id"] == d.question_id and q["kind"] in AUTO), None)
    if not old or (not d.everyone and (not d.answer.strip() or (old["options"] and d.answer not in old["options"]))):
        raise HTTPException(422, "Choose an objective question and a valid correct answer")
    new = {**old, "answer": d.answer.strip() or old["answer"], "marks": d.marks, "free": bool(d.everyone)}
    before, after = Exam(questions=[old]), Exam(questions=[new])
    changed = 0
    for a in s.scalars(select(Attempt).where(Attempt.exam_id == eid)).all():
        expire(s, a)
        if a.score is not None:  # papers with unmarked written answers pick the new key up when they are marked
            score = a.score - points(before, a.answers) + points(after, a.answers)
            changed += score != a.score
            a.score = score
    e.questions = [new if q["id"] == d.question_id else q for q in e.questions]
    log(s, u.id, "answer_key_changed", f"e:{eid} q:{d.question_id} papers:{changed}")
    s.add(Audit(user_id=u.id, action="rekey_reason", record=d.reason[:100])); s.commit()
    return {"changed": changed}
