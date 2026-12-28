import hashlib
from fastapi import Cookie, Depends, HTTPException
from .db import Audit, LoginSession, Session, User, now

digest = lambda t: hashlib.sha256(t.encode()).hexdigest()

def db():
    with Session() as s:
        yield s

def log(s, uid, action, record):
    s.add(Audit(user_id=uid, action=action, record=record))

def signed_in(aoems: str | None = Cookie(None), s=Depends(db)) -> User:
    row = s.get(LoginSession, digest(aoems)) if aoems else None
    user = s.get(User, row.user_id) if row and row.expires_at > now() else None
    if not user or not user.active:
        raise HTTPException(401, "Please sign in")
    return user

def ready(u: User = Depends(signed_in)):
    if u.must_change_password:
        raise HTTPException(403, "Change your temporary password first")
    return u

def admin(u: User = Depends(ready)):
    if u.role != "admin":
        raise HTTPException(403, "Admin only")
    return u

