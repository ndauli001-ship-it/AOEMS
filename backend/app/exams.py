import random
from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .ca import offering
from .db import *
from .flow import status_of
from .deps import db, log, ready

router = APIRouter(prefix="/api")
AUTO = {"Multiple choice", "True or false", "Fill in the blank", "Numerical"}

class QuestionIn(BaseModel):
    kind: Literal["Multiple choice", "True or false", "Fill in the blank", "Numerical", "Short answer", "Essay"]
    text: str = Field(min_length=3, max_length=4000)
    options: str = Field("", max_length=2000)  # separated by ;
    answer: str = Field("", max_length=1000)
    marks: float = Field(gt=0, le=100)

class ExamIn(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    instructions: str = Field("", max_length=4000)
    starts: datetime
    ends: datetime
    minutes: int = Field(ge=1, le=360)
    question_ids: list[int] = Field(min_length=1)
    total_marks: float = Field(0, ge=0, le=1000)
    sections: dict[int, Literal["A", "B", "C", "D", "E"]] = {}
    marks: dict[int, float] = {}
    kind: Literal["Test", "Midterm", "End Semester", "Supplementary", "Special", "Mock", "Practice"] = "Test"

class Answers(BaseModel):
    answers: dict[str, str] = Field(max_length=500)

def utc(t):  # input without a zone is East Africa Time
    return t - timedelta(hours=3) if t.tzinfo is None else t.astimezone(timezone.utc).replace(tzinfo=None)

def lecturer(s, u, oid):
    if u.role != "lecturer":
        raise HTTPException(403, "Only the allocated lecturer can do this")
    return offering(s, u, oid)

def points(exam, answers):  # objective questions only
    total = 0.0
    for q in exam.questions:
        if q["kind"] not in AUTO:
            continue
        got, want = answers.get(str(q["id"]), "").strip(), q["answer"].strip()
        if q.get("free"):
            ok = True
        elif q["kind"] == "Numerical":
            try: ok = abs(float(got) - float(want)) < 1e-6
            except ValueError: ok = False
        else:
            ok = got.casefold() == want.casefold()
        total += q["marks"] if ok else 0
    return total

def finish(s, a, at):
    exam = s.get(Exam, a.exam_id)
    if all(q["kind"] in AUTO for q in exam.questions):
        a.score = points(exam, a.answers)
    a.submitted_at = at
    log(s, a.student_id, "exam_submitted", f"attempt:{a.id}")

def expire(s, a):
    if a and not a.submitted_at and now() > a.deadline + timedelta(seconds=10):
        finish(s, a, a.deadline)
        s.commit()
    return a

@router.get("/offerings/{oid}/questions")
def bank(oid: int, u=Depends(ready), s=Depends(db)):
    o = lecturer(s, u, oid)
    return [{"id": q.id, "kind": q.kind, "text": q.text, "marks": q.marks, "options": ";".join(q.options), "answer": q.answer}
            for q in s.scalars(select(Question).where(Question.course_id == o.course_id))]

@router.post("/offerings/{oid}/questions", status_code=201)
def add_question(oid: int, d: QuestionIn, u=Depends(ready), s=Depends(db)):
    o = lecturer(s, u, oid)
    opts = ["True", "False"] if d.kind == "True or false" else [x.strip() for x in d.options.split(";") if x.strip()]
    if d.kind != "Multiple choice" and d.kind != "True or false":
        opts = []
    if (d.kind in AUTO and not d.answer.strip()) or (d.kind == "Multiple choice" and (len(opts) < 2 or d.answer.strip() not in opts)) \
       or (d.kind == "True or false" and d.answer.strip() not in opts):
        raise HTTPException(422, "Give a correct answer that matches the question type and options")
    q = Question(course_id=o.course_id, kind=d.kind, text=d.text, options=opts, answer=d.answer.strip(), marks=d.marks)
    s.add(q); s.flush(); log(s, u.id, "question_created", f"question:{q.id}"); s.commit()
    return {"id": q.id}

@router.post("/offerings/{oid}/exams", status_code=201)
def add_exam(oid: int, d: ExamIn, u=Depends(ready), s=Depends(db)):
    o = lecturer(s, u, oid)
    found = list(s.scalars(select(Question).where(Question.id.in_(d.question_ids), Question.course_id == o.course_id)))
    starts, ends = utc(d.starts), utc(d.ends)
    if len(found) != len(set(d.question_ids)) or ends <= starts or ends <= now():
        raise HTTPException(422, "Check the questions and the start and end times")
    snap = [{k: getattr(q, k) for k in ("id", "kind", "text", "options", "answer", "marks")} for q in found]
    for x in snap:
        x["section"] = d.sections.get(x["id"], "A")
        x["marks"] = d.marks.get(x["id"], x["marks"])
        if not 0 < x["marks"] <= 100:
            raise HTTPException(422, "Each question needs between 0 and 100 marks")
    chosen = sum(x["marks"] for x in snap)
    if d.total_marks and chosen > d.total_marks:
        raise HTTPException(422, f"The questions carry {chosen:g} marks, more than the examination total of {d.total_marks:g}")
    e = Exam(offering_id=oid, title=d.title, instructions=d.instructions, starts=starts, ends=ends, minutes=d.minutes, questions=snap)
    s.add(e); s.flush(); s.add(ExamState(exam_id=e.id, kind=d.kind)); log(s, u.id, "exam_created", f"exam:{e.id}"); s.commit()
    return {"id": e.id}

@router.get("/offerings/{oid}/exams")
def exams(oid: int, u=Depends(ready), s=Depends(db)):
    offering(s, u, oid)
    out = []
    for e in s.scalars(select(Exam).where(Exam.offering_id == oid).order_by(Exam.starts)):
        state = s.get(ExamState, e.id)
        if u.role == "student" and status_of(s, e.id) != "published":
            continue
        q = select(Attempt).where(Attempt.exam_id == e.id)
        if u.role == "student":
            q = q.where(Attempt.student_id == u.id)
        rows = [expire(s, a) for a in s.scalars(q)]
        show = u.role != "student" or e.released
        sign = s.get(SignOff, e.id)
        out.append({"in_plan": bool(s.scalar(select(PlanItem.id).where(PlanItem.exam_id == e.id))), "signoff": sign.status if sign else "", "signoff_comment": sign.comment if sign else "", "submitted_at": rows[0].submitted_at if rows and u.role == "student" else None, "status": state.status if state else "published", "kind": state.kind if state else "", "comment": state.comment if state else "", "id": e.id, "title": e.title, "instructions": e.instructions, "starts": e.starts, "ends": e.ends,
                    "minutes": e.minutes, "released": e.released, "total": sum(x["marks"] for x in e.questions),
                    "offering_id": oid, "attempts": [{"open": not a.submitted_at and now() <= a.deadline, "reg_no": getattr(s.get(Profile, a.student_id), "reg_no", ""), "name": s.get(User, a.student_id).name, "submitted": bool(a.submitted_at),
                                  "score": a.score if show else None, "incidents": a.incidents} for a in rows]})
    return out

def arrange(questions, seed):  # the order one student sees; the marked paper uses it too, so letters match
    rnd, out = random.Random(seed), [dict(q) for q in questions]
    rnd.shuffle(out)
    for q in out:
        if q["kind"] == "Multiple choice":
            q["options"] = rnd.sample(q["options"], len(q["options"]))
    return sorted(out, key=lambda q: q.get("section", "A"))  # shuffled within each section

@router.post("/exams/{eid}/start")
def start(eid: int, u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, eid)
    if u.role != "student" or not e:
        raise HTTPException(403, "Not allowed")
    offering(s, u, e.offering_id)
    if status_of(s, eid) != "published":
        raise HTTPException(409, "This examination is not published")
    from .camera import camera_on
    if camera_on(s) and not s.get(CameraPass, (eid, u.id)):
        raise HTTPException(409, "Agree to the camera and turn it on first")
    q = select(Attempt).where(Attempt.exam_id == eid, Attempt.student_id == u.id)
    a = expire(s, s.scalar(q))
    if not a:
        if not e.starts <= now() < e.ends:
            raise HTTPException(409, "This examination is not open")
        a = Attempt(exam_id=eid, student_id=u.id, answers={}, deadline=min(e.ends, now() + timedelta(minutes=e.minutes)))
        try:
            s.add(a); s.flush()
        except IntegrityError:
            s.rollback(); a = s.scalar(q)
        else:
            log(s, u.id, "exam_started", f"attempt:{a.id}"); s.commit()
    if a.submitted_at:
        raise HTTPException(409, "You have already submitted this examination")
    qs = [{"section": x.get("section", "A"), **{k: x[k] for k in ("id", "kind", "text", "options", "marks")}} for x in arrange(e.questions, a.id)]
    began = s.scalar(select(Audit.at).where(Audit.action == "exam_started", Audit.record == f"attempt:{a.id}").limit(1))
    allowed = int((a.deadline - began).total_seconds()) if began else e.minutes * 60
    return {"allowed": allowed, "id": a.id, "title": e.title, "questions": qs, "answers": a.answers,
            "seconds": max(0, int((a.deadline - now()).total_seconds()))}

def open_attempt(s, u, aid):
    a = expire(s, s.scalar(select(Attempt).where(Attempt.id == aid).with_for_update()))
    if not a or a.student_id != u.id:
        raise HTTPException(403, "Not allowed")
    if a.submitted_at:
        raise HTTPException(409, "This attempt is closed")
    return a

@router.put("/attempts/{aid}/answers")
def save_answers(aid: int, d: Answers, u=Depends(ready), s=Depends(db)):
    if any(len(v) > 20000 for v in d.answers.values()):
        raise HTTPException(422, "An answer is too long")
    open_attempt(s, u, aid).answers = d.answers
    s.commit()
    return {}

@router.post("/attempts/{aid}/incident")
def incident(aid: int, u=Depends(ready), s=Depends(db)):
    a = open_attempt(s, u, aid)
    a.incidents += 1
    log(s, u.id, "left_exam_window", f"attempt:{aid}"); s.commit()
    return {}

@router.post("/attempts/{aid}/submit")
def submit(aid: int, u=Depends(ready), s=Depends(db)):
    finish(s, open_attempt(s, u, aid), now()); s.commit()
    return {}

@router.post("/exams/{eid}/release")
def release(eid: int, u=Depends(ready), s=Depends(db)):
    e = s.get(Exam, eid)
    if not e:
        raise HTTPException(404, "Not found")
    lecturer(s, u, e.offering_id)
    rows = [expire(s, a) for a in s.scalars(select(Attempt).where(Attempt.exam_id == eid))]
    if now() < e.ends or any(a.score is None for a in rows):
        raise HTTPException(409, "Release after the exam ends. Exams with written answers still need marking")
    if any(q["kind"] not in AUTO for q in e.questions) and any(not s.get(WrittenMarks, a.id) for a in rows):
        raise HTTPException(409, "Save the marks for every written answer first")
    sign = s.get(SignOff, eid)
    if not sign or sign.status != "approved":
        raise HTTPException(409, "The HOD must approve these marks before release")
    from .plan import sync_exam
    e.released = True; s.flush(); sync_exam(s, eid); log(s, u.id, "exam_released", f"exam:{eid}"); s.commit()
    return {}

def own_question(s, u, qid):
    q = s.get(Question, qid)
    mine = select(Offering.course_id).join(Allocation, Allocation.offering_id == Offering.id).where(Allocation.lecturer_id == u.id)
    if u.role != "lecturer" or not q or q.course_id not in s.scalars(mine).all():
        raise HTTPException(403, "Not allowed")
    return q

@router.put("/questions/{qid}")
def edit_question(qid: int, d: QuestionIn, u=Depends(ready), s=Depends(db)):
    q = own_question(s, u, qid)  # exams keep their own snapshot, so they do not change
    opts = ["True", "False"] if d.kind == "True or false" else [x.strip() for x in d.options.split(";") if x.strip()] if d.kind == "Multiple choice" else []
    if (d.kind in AUTO and not d.answer.strip()) or (opts and (len(opts) < 2 or d.answer.strip() not in opts)) or (d.kind == "Multiple choice" and not opts):
        raise HTTPException(422, "Give a correct answer that matches the question type and options")
    q.kind, q.text, q.options, q.answer, q.marks = d.kind, d.text, opts, d.answer.strip(), d.marks
    log(s, u.id, "question_edited", f"question:{qid}"); s.commit()
    return {}

@router.delete("/questions/{qid}")
def delete_question(qid: int, u=Depends(ready), s=Depends(db)):
    s.delete(own_question(s, u, qid)); log(s, u.id, "question_deleted", f"question:{qid}"); s.commit()
    return {}
