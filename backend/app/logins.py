"""python -m app.logins                      give every account a number, unlock all, list logins
python -m app.logins reset                  the same, and reset all non-admin passwords
python -m app.logins check LOGIN PASSWORD   say why a sign-in fails"""
import sys
from sqlalchemy import delete, select
from .db import LoginSession, Profile, Session, Setting, User, now
from .ids import temp_password
from .main import ph, verify

def make_number(s, u, used):
    key, default = ("student_format", "AAA/####/####") if u.role == "student" else ("staff_format", "STF/####")
    row = s.get(Setting, key)
    fmt = (row.value if row and row.value else default).upper()
    parts, n = fmt.split("/"), 9000
    last = max(i for i, p in enumerate(parts) if "#" in p)
    while True:
        n += 1
        value = "/".join("X" * len(p) if set(p) == {"A"} else
                         "".join(c for c in p if c != "#") + str(n if i == last else now().year).zfill(p.count("#"))[-p.count("#"):] if "#" in p else p
                         for i, p in enumerate(parts))
        if value not in used:
            return value

def find(s, key):
    uid = s.scalar(select(Profile.user_id).where(Profile.reg_no == key.strip().upper()))
    return s.get(User, uid) if uid else s.scalar(select(User).where(User.email == key.strip().lower()))

def main():
    with Session() as s:
        if sys.argv[1:2] == ["check"]:
            key, password = sys.argv[2], sys.argv[3]
            u = find(s, key)
            if not u:
                print("NO ACCOUNT has that registration number, staff ID or email")
            elif not u.active:
                print("The account is INACTIVE")
            elif u.locked_until and u.locked_until > now():
                print("The account is LOCKED after failed attempts. Run: python -m app.logins")
            else:
                print("Password CORRECT" if verify(u, password) else "Password WRONG", "| must change password:", u.must_change_password)
            return
        reset = sys.argv[1:2] == ["reset"]
        used = set(s.scalars(select(Profile.reg_no)))
        for u in s.scalars(select(User).order_by(User.role, User.name)).all():
            p = s.get(Profile, u.id)
            if not p:
                p = Profile(user_id=u.id, reg_no=make_number(s, u, used))
                used.add(p.reg_no); s.add(p)
            u.failed_logins, u.locked_until = 0, None
            password = ""
            if reset and u.role != "admin":
                password = temp_password()
                u.password_hash, u.must_change_password = ph.hash(password), True
                s.execute(delete(LoginSession).where(LoginSession.user_id == u.id))
            print(f"{u.role:9} {p.reg_no:22} {u.name}" + (f"   temporary password: {password}" if password else "") + ("" if u.active else "   (INACTIVE)"))
        s.commit()

if __name__ == "__main__":
    main()
