import io
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from openpyxl import load_workbook
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from .academic import scoped
from .ca import MarkIn, assessment, mark
from .db import *
from .flow import status_of
from .deps import db, log, ready

router = APIRouter(prefix="/api")
courses = lambda s, u: {o.id: c.code for o, c in s.execute(scoped(s, u))}

class Notice(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    body: str = Field(min_length=3, max_length=3000)
    offering_id: int = 0  # 0 everyone, -1 students, -2 lecturers, -3 HODs (admin only)

@router.get("/announcements")
def notices(u=Depends(ready), s=Depends(db)):
    mine = courses(s, u)
    q = select(Announcement, User.name).join(User, User.id == Announcement.author_id) \
        .where(or_(Announcement.offering_id.is_(None), Announcement.offering_id.in_(mine))).order_by(Announcement.id.desc()).limit(50)
    return [{"can_edit": u.role == "admin" or a.author_id == u.id, "id": a.id, "title": a.title, "body": a.body, "at": a.at, "by": name, "course": mine.get(a.offering_id, "Everyone")}
            for a, name in s.execute(q)
            if u.role == "admin" or not (t := s.get(AnnouncementRole, a.id)) or t.role == u.role]

@router.post("/announcements", status_code=201)
def announce(d: Notice, u=Depends(ready), s=Depends(db)):
    allowed = (u.role == "admin" and d.offering_id in (0, -1, -2, -3)) or (u.role != "student" and d.offering_id in courses(s, u))
    if not allowed:
        raise HTTPException(403, "You cannot post to this audience")
    a = Announcement(offering_id=d.offering_id if d.offering_id > 0 else None, author_id=u.id, title=d.title, body=d.body)
    s.add(a); s.flush()
    if d.offering_id < 0:
        s.add(AnnouncementRole(announcement_id=a.id, role={-1: "student", -2: "lecturer", -3: "hod"}[d.offering_id]))
    log(s, u.id, "announcement", f"offering:{d.offering_id}"); s.commit()
    return {}

@router.get("/upcoming")
def upcoming(u=Depends(ready), s=Depends(db)):
    mine = courses(s, u)
    items = [{"at": a.deadline, "what": f"{a.kind} deadline", "title": a.title, "course": mine[a.offering_id], "offering": a.offering_id, "tab": "ca"}
             for a in s.scalars(select(Assessment).where(Assessment.offering_id.in_(mine), Assessment.deadline > now()))]
    items += [{"at": e.starts, "what": "Examination", "title": e.title, "course": mine[e.offering_id], "offering": e.offering_id, "tab": "exams"}
              for e in s.scalars(select(Exam).where(Exam.offering_id.in_(mine), Exam.ends > now()))
              if u.role != "student" or status_of(s, e.id) == "published"]
    return sorted(items, key=lambda x: x["at"])

@router.get("/performance")
def performance(u=Depends(ready), s=Depends(db)):
    mine, out = courses(s, u), []
    for sheet in s.scalars(select(ResultSheet).where(ResultSheet.offering_id.in_(mine))):
        if u.role in ("student", "admin") and sheet.status not in (("published",) if u.role == "student" else ("verified", "published")):
            continue
        rows = [r for r in sheet.rows if u.role != "student" or r["student_id"] == u.id]
        done = [r for r in rows if r["grade"] != "Incomplete"]
        if not done:
            continue
        grades = {}
        for r in rows:
            grades[r["grade"]] = grades.get(r["grade"], 0) + 1
        out.append({"course": mine[sheet.offering_id], "average": round(sum(r["total"] for r in done) / len(done), 1),
                    "passed": round(100 * sum(r["total"] >= 40 for r in done) / len(done)), "grades": grades})
    return out

@router.post("/assessments/{aid}/import")
def import_marks(aid: int, file: UploadFile, u=Depends(ready), s=Depends(db)):
    a = assessment(s, u, aid, "lecturer")
    data = file.file.read(2 * 1024 * 1024)
    try:
        rows = list(load_workbook(io.BytesIO(data), read_only=True, data_only=True).active.iter_rows(min_row=2, values_only=True))
    except Exception:
        raise HTTPException(422, "Upload an .xlsx file with columns Email and Score")
    good, bad = [], []
    for n, r in enumerate(rows, 2):
        if not r or not r[0]:
            continue
        x = s.scalar(select(User).where(User.email == str(r[0]).strip().lower()))
        score = r[1] if len(r) > 1 else None
        if x and s.get(Enrolment, (a.offering_id, x.id)) and isinstance(score, (int, float)) and 0 <= score <= a.max_marks:
            good.append((x.id, score))
        else:
            bad.append(str(n))
    if a.released or bad or not good:
        raise HTTPException(422, "Marks are locked" if a.released else f"Nothing imported. Check rows: {', '.join(bad[:20]) or 'none found'}")
    for sid, score in good:
        mark(aid, sid, MarkIn(score=score), u, s)
    return {"imported": len(good)}
