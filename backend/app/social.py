from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, func, or_, select, update
from .academic import scoped
from .db import *
from .deps import db, log, ready

router = APIRouter(prefix="/api")

class Text(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

class Edit(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    body: str = Field(min_length=3, max_length=3000)

def own_notice(s, u, nid):
    a = s.get(Announcement, nid)
    if not a or (u.role != "admin" and a.author_id != u.id):
        raise HTTPException(403, "Only the author or an administrator can change this")
    return a

@router.put("/announcements/{nid}")
def edit_notice(nid: int, d: Edit, u=Depends(ready), s=Depends(db)):
    a = own_notice(s, u, nid)
    a.title, a.body = d.title, d.body
    log(s, u.id, "announcement_edited", f"announcement:{nid}"); s.commit()
    return {}

@router.delete("/announcements/{nid}")
def delete_notice(nid: int, u=Depends(ready), s=Depends(db)):
    a = own_notice(s, u, nid)
    s.execute(delete(AnnouncementRole).where(AnnouncementRole.announcement_id == nid))
    s.delete(a); log(s, u.id, "announcement_deleted", f"announcement:{nid}"); s.commit()
    return {}

def contacts_of(s, u):
    """Admins reach everyone. Others reach admins and staff or students linked through a course. No student-to-student chat."""
    q = select(User).where(User.active, User.id != u.id)
    if u.role != "admin":
        oids = [o.id for o, _ in s.execute(scoped(s, u))]
        linked = select(Allocation.lecturer_id).where(Allocation.offering_id.in_(oids))
        heads = select(Department.hod_id).join(Course, Course.department_id == Department.id).join(Offering, Offering.course_id == Course.id).where(Offering.id.in_(oids))
        ways = [User.role == "admin", User.id.in_(linked)]
        if u.role in ("lecturer", "hod"):
            ways += [User.id.in_(select(Enrolment.student_id).where(Enrolment.offering_id.in_(oids))), User.id.in_(heads)]
        place = s.get(StudentProgramme, u.id) if u.role == "student" else None
        if place:  # classmates of the same programme; chat is still closed during an examination
            ways.append(User.id.in_(select(StudentProgramme.user_id).where(StudentProgramme.programme_id == place.programme_id)))
        q = q.where(or_(*ways))
    return s.scalars(q.order_by(User.name)).all()

def not_in_exam(s, u):
    if u.role == "student" and s.scalar(select(Attempt.id).where(Attempt.student_id == u.id, Attempt.submitted_at.is_(None), Attempt.deadline > now()).limit(1)):
        raise HTTPException(409, "Chat is closed while you are sitting an examination")

@router.get("/chat")
def contacts(u=Depends(ready), s=Depends(db)):
    unread = dict(s.execute(select(Message.sender_id, func.count()).where(Message.recipient_id == u.id, Message.read.is_(False)).group_by(Message.sender_id)).all())
    last = {}
    q = select(Message.sender_id, Message.recipient_id, Message.id).where(or_(Message.sender_id == u.id, Message.recipient_id == u.id))
    for sender, recipient, mid in s.execute(q):
        other = recipient if sender == u.id else sender
        last[other] = max(mid, last.get(other, 0))
    rows = [{"id": x.id, "name": x.name, "role": x.role, "unread": unread.get(x.id, 0)} for x in contacts_of(s, u)]
    return sorted(rows, key=lambda r: (r["unread"] == 0, -last.get(r["id"], 0)))  # new messages first, then latest chats

@router.get("/chat/{other}")
def thread(other: int, u=Depends(ready), s=Depends(db)):
    not_in_exam(s, u)
    if other not in [x.id for x in contacts_of(s, u)]:
        raise HTTPException(403, "You cannot chat with this user")
    s.execute(update(Message).where(Message.sender_id == other, Message.recipient_id == u.id).values(read=True))
    s.execute(update(Notification).where(Notification.user_id == u.id, Notification.text == f"New message from {s.get(User, other).name}"[:300]).values(read=True)); s.commit()
    q = select(Message).where(or_(and_(Message.sender_id == u.id, Message.recipient_id == other), and_(Message.sender_id == other, Message.recipient_id == u.id)))
    return [{"id": m.id, "mine": m.sender_id == u.id, "body": m.body, "at": m.at} for m in reversed(s.scalars(q.order_by(Message.id.desc()).limit(100)).all())]

@router.post("/chat/{other}", status_code=201)
def send(other: int, d: Text, u=Depends(ready), s=Depends(db)):
    not_in_exam(s, u)
    if other not in [x.id for x in contacts_of(s, u)]:
        raise HTTPException(403, "You cannot chat with this user")
    s.add(Message(sender_id=u.id, recipient_id=other, body=d.body))
    text = f"New message from {u.name}"[:300]
    if not s.scalar(select(Notification.id).where(Notification.user_id == other, Notification.text == text, Notification.read.is_(False)).limit(1)):
        s.add(Notification(user_id=other, text=text, link="messages"))
    s.commit()
    return {}

@router.get("/chat-unread")
def unread_total(u=Depends(ready), s=Depends(db)):
    try:
        not_in_exam(s, u)  # no chat pop-ups over a running examination
    except HTTPException:
        return {"count": 0, "from": ""}
    q = select(Message).where(Message.recipient_id == u.id, Message.read.is_(False)).order_by(Message.id.desc())
    rows = s.scalars(q).all()
    return {"count": len(rows), "from": s.get(User, rows[0].sender_id).name if rows else ""}
