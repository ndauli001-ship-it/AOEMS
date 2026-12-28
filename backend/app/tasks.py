from fastapi import APIRouter, Depends
from sqlalchemy import select
from .academic import scoped
from .db import *
from .deps import db, ready

router = APIRouter(prefix="/api")

@router.get("/tasks")
def tasks(u=Depends(ready), s=Depends(db)):
    """Where every approval stands now, for both the sender and the approver. Students get work still to be done."""
    out = []
    def add(o, c, what, title, state, note, step, who, tab):
        mine = u.role == who
        # approvers see only what waits for them; the lecturer (the sender) also follows what is still in progress
        if mine or u.role == "lecturer":
            out.append({"course": c.code, "what": what, "title": title, "state": state, "note": note,
                        "action": mine, "step": step if mine else "", "link": f"courses-{o.id}-{tab}"})
    for o, c in s.execute(scoped(s, u)):
        if u.role == "student":
            q = select(Assessment).where(Assessment.offering_id == o.id, Assessment.deadline > now(), Assessment.released.is_(False))
            for a in s.scalars(q):
                if not s.get(AnswerMode, a.id) or s.get(TypedAnswer, (a.id, u.id)) or \
                   s.scalar(select(Submission.id).where(Submission.assessment_id == a.id, Submission.student_id == u.id).limit(1)):
                    continue
                out.append({"id": a.id, "course": c.code, "what": a.kind, "title": a.title, "deadline": a.deadline, "link": f"courses-{o.id}-ca"})
            continue
        # an item leaves the dashboard as soon as its last step is done (published or released)
        steps = {"submitted": ("waiting", "Approve", "hod"), "approved": ("approved", "Publish", "lecturer"), "returned": ("returned", "Fix and resend", "lecturer")}
        for e in s.scalars(select(Exam).where(Exam.offering_id == o.id)):
            st, sign = s.get(ExamState, e.id), s.get(SignOff, e.id)
            if st and st.status in steps:
                state, step, who = steps[st.status]
                add(o, c, "Examination paper", e.title, state, st.comment, step, who, "exams")
            if sign and sign.status in steps and not e.released:
                state, step, who = steps[sign.status]
                add(o, c, "Examination marks", e.title, state, sign.comment, "Release results" if step == "Publish" else step, who, "exams")
        plan = s.get(PlanState, o.id)
        if plan and plan.status in steps:
            state, step, who = steps[plan.status]
            if plan.status != "approved":
                add(o, c, "CA plan", "CA plan", state, plan.comment, step, who, "plan")
        sheet = s.get(ResultSheet, o.id)
        if sheet and sheet.status != "published":
            state, step, who = {"submitted": ("waiting", "Verify", "hod"), "verified": ("waiting", "Publish results", "admin"),
                                "returned": ("returned", "Fix and resend", "lecturer")}[sheet.status]
            add(o, c, "Course results", f"Results {sheet.status}", state, sheet.comment, step, who, "results")
    if u.role == "student":
        return sorted(out, key=lambda x: x["deadline"])
    return sorted(out, key=lambda x: (not x["action"], {"returned": 0, "waiting": 1, "approved": 2}[x["state"]]))
