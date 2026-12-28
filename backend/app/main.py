import os, re, secrets
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Literal
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from .academic import router
from .plan import router as plan_router
from .late import router as late_router
from .camera import router as camera_router
from .tasks import router as task_router
from .live import router as live_router
from .rekey import router as rekey_router
from .extra import router as time_router
from .release import router as release_router
from .signoff import router as signoff_router
from .photos import router as photo_router
from .reviews import router as review_router
from .programmes import place_student
from .social import router as social_router
from .programmes import router as programme_router
from .bulk import router as bulk_router
from .flow import router as flow_router
from .institution import router as inst_router
from .extras import router as extra_router
from .ca import router as ca_router
from .exams import router as exam_router
from .results import router as result_router
from .reports import router as report_router
from .deps import admin, db, digest, log, ready, signed_in
from .ids import first_password, number, temp_password
from .db import Profile, Announcement, Audit, LoginSession, Session, User, now

ph = PasswordHasher()  # Argon2id

def check_strength(p: str):
    if len(p) < 12 or not all(re.search(r, p) for r in ("[A-Z]", "[a-z]", r"\d", r"[^A-Za-z0-9]")):
        raise HTTPException(422, "Use 12+ characters with upper case, lower case, a digit and a symbol")

@asynccontextmanager
async def lifespan(_):
    email, pw = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if email and pw:
        with Session() as s:
            if not s.scalar(select(User).where(User.role == "admin")):
                check_strength(pw)
                s.add(User(email=email.lower(), name="System Admin", role="admin", password_hash=ph.hash(pw)))
                s.commit()
    yield

app = FastAPI(title="AOEMS", lifespan=lifespan)
app.include_router(router)
app.include_router(late_router)
app.include_router(camera_router)
app.include_router(task_router)
app.include_router(live_router)
app.include_router(rekey_router)
app.include_router(time_router)
app.include_router(release_router)
app.include_router(signoff_router)
app.include_router(photo_router)
app.include_router(review_router)
app.include_router(social_router)
app.include_router(programme_router)
app.include_router(bulk_router)
app.include_router(flow_router)
app.include_router(inst_router)
app.include_router(extra_router)
app.include_router(ca_router)
app.include_router(exam_router)
app.include_router(result_router)
app.include_router(report_router)
app.include_router(plan_router)

public = lambda u: {k: getattr(u, k) for k in ("id", "email", "name", "role", "active", "must_change_password")}

class Login(BaseModel):
    email: str
    password: str = Field(max_length=128)
    remember: str = ""

class Change(BaseModel):
    current: str = Field(max_length=128)
    new: str = Field(max_length=128)
    confirm: str

class NewUser(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=2, max_length=150)
    role: Literal["admin", "hod", "lecturer", "student"]
    reg_no: str = Field("", max_length=20)
    programme_id: int = 0
    year_of_study: int = 1

def verify(u, pw):
    try:
        return ph.verify(u.password_hash, pw)
    except VerifyMismatchError:
        # a temporary password copied with a space before or after it still counts
        return bool(u.must_change_password and pw != pw.strip() and verify(u, pw.strip()))

def start_session(s, u, res, remember=False):
    hours = 24 * 14 if remember else 8
    token = secrets.token_urlsafe(32)
    s.add(LoginSession(token_hash=digest(token), user_id=u.id, expires_at=now() + timedelta(hours=hours)))
    res.set_cookie("aoems", token, httponly=True, samesite="strict", max_age=hours * 3600 if remember else None,
                   secure=os.getenv("COOKIE_SECURE") == "true")

@app.post("/api/login")
def login(d: Login, res: Response, s=Depends(db)):
    key = d.email.strip()
    uid = s.scalar(select(Profile.user_id).where(Profile.reg_no == key.upper()))
    u = s.get(User, uid) if uid else s.scalar(select(User).where(User.email == key.lower()))
    # once an account has a registration number or staff ID, only administrators may still sign in by email
    if u and not uid and u.role != "admin" and s.get(Profile, u.id) and not os.getenv("ALLOW_EMAIL_LOGIN"):
        u = None
    if u and u.locked_until and u.locked_until > now():
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes")
    if not u or not u.active or not verify(u, d.password):
        if u:
            u.failed_logins += 1
            if u.failed_logins >= 5:
                u.locked_until, u.failed_logins = now() + timedelta(minutes=15), 0
        log(s, u.id if u else None, "login_failed", d.email[:100]); s.commit()
        raise HTTPException(401, "Wrong username or password")
    u.failed_logins, u.locked_until = 0, None
    start_session(s, u, res, bool(d.remember)); log(s, u.id, "login", f"user:{u.id}"); s.commit()
    return public(u)

@app.get("/api/me")
def me(u=Depends(signed_in)):
    return public(u)

@app.post("/api/logout")
def logout(res: Response, aoems: str | None = Cookie(None), s=Depends(db)):
    if aoems:
        row = s.get(LoginSession, digest(aoems))
        if row:
            log(s, row.user_id, "logout", f"user:{row.user_id}")
        s.execute(delete(LoginSession).where(LoginSession.token_hash == digest(aoems))); s.commit()
    res.delete_cookie("aoems")
    return {}

@app.post("/api/password")
def change(d: Change, res: Response, u=Depends(signed_in), s=Depends(db)):
    u = s.get(User, u.id)
    if not verify(u, d.current):
        raise HTTPException(400, "Current password is wrong")
    if d.new != d.confirm or d.new == d.current:
        raise HTTPException(422, "New passwords must match and differ from the current one")
    check_strength(d.new)
    u.password_hash, u.must_change_password = ph.hash(d.new), False
    s.execute(delete(LoginSession).where(LoginSession.user_id == u.id))
    start_session(s, u, res); log(s, u.id, "password_changed", f"user:{u.id}"); s.commit()
    return public(u)

@app.get("/api/users")
def users(_=Depends(admin), s=Depends(db)):
    return [public(u) for u in s.scalars(select(User).order_by(User.name))]

@app.post("/api/users", status_code=201)
def create_user(d: NewUser, a=Depends(admin), s=Depends(db)):
    email = d.email.lower()
    if s.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "That email already has an account")
    num, password = number(s, d.role, d.reg_no), first_password(d.name)
    u = User(email=email, name=d.name, role=d.role, password_hash=ph.hash(password))
    s.add(u); s.flush()
    if num:
        s.add(Profile(user_id=u.id, reg_no=num))
    if d.role == "student" and d.programme_id:
        s.flush(); place_student(s, u.id, d.programme_id, d.year_of_study)
    log(s, a.id, "user_created", f"user:{u.id} role:{u.role}"); s.commit()
    return {**public(u), "temporary_password": password}

class Active(BaseModel):
    active: bool

def other_user(s, a, uid):
    u = s.get(User, uid)
    if not u or u.id == a.id:
        raise HTTPException(422, "Choose another user's account")
    s.execute(delete(LoginSession).where(LoginSession.user_id == uid))  # sign them out everywhere
    return u

@app.post("/api/users/{uid}/reset")
def reset(uid: int, a=Depends(admin), s=Depends(db)):
    password = temp_password()
    u = other_user(s, a, uid)
    u.password_hash, u.must_change_password = ph.hash(password), True
    u.failed_logins, u.locked_until = 0, None
    log(s, a.id, "password_reset", f"user:{uid}"); s.commit()
    return {"temporary_password": password}

@app.post("/api/users/{uid}/active")
def set_active(uid: int, d: Active, a=Depends(admin), s=Depends(db)):
    other_user(s, a, uid).active = d.active
    log(s, a.id, "user_activated" if d.active else "user_deactivated", f"user:{uid}"); s.commit()
    return {}


@app.middleware("http")
async def view_in_browser(request, call_next):  # ?view=1 opens a PDF instead of downloading it
    response = await call_next(request)
    if request.query_params.get("view") and response.headers.get("content-type") == "application/pdf":
        response.headers["content-disposition"] = response.headers.get("content-disposition", "").replace("attachment", "inline")
    return response
