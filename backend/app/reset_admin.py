import os
from sqlalchemy import delete, select
from .db import LoginSession, Session, User
from .main import check_strength, ph

email, pw = os.environ["ADMIN_EMAIL"].strip().lower(), os.environ["ADMIN_PASSWORD"]
check_strength(pw)
with Session() as s:
    u = s.scalar(select(User).where(User.email == email)) or s.scalar(select(User).where(User.role == "admin"))
    if not u:
        u = User(name="System Admin", role="admin"); s.add(u)
    u.email, u.role, u.password_hash = email, "admin", ph.hash(pw)
    u.active, u.must_change_password, u.failed_logins, u.locked_until = True, True, 0, None
    s.flush(); s.execute(delete(LoginSession).where(LoginSession.user_id == u.id)); s.commit()
print("Admin account reset. Sign in as", email, "with ADMIN_PASSWORD from .env")
